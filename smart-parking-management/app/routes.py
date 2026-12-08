import json
import os
import time
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from app.models import (
    AdminLoginRequest,
    CancelReservationRequest,
    CapacityUpdateRequest,
    FeeCalculatorRequest,
    FeeConfigRequest,
    MaintenanceToggleRequest,
    ReserveSlotRequest,
    VehicleEntryRequest,
    VehicleExitRequest,
)

router = APIRouter(prefix="/api", tags=["Smart Parking API"])

DEMO_ADMIN_USER = os.environ.get("ADMIN_DEMO_USER", "admin")
DEMO_ADMIN_PASS = os.environ.get("ADMIN_DEMO_PASS", "smartpark2026")


def _parse_entry_time(entry_time: Optional[str]) -> int:
    now = int(time.time())
    if not entry_time:
        return now
    val = entry_time.strip()
    if not val:
        return now
    if val.isdigit():
        return int(val)
    try:
        dt = datetime.fromisoformat(val)
        return int(dt.timestamp())
    except ValueError:
        pass
    try:
        parts = val.split(":")
        if len(parts) >= 2:
            today = datetime.now().replace(
                hour=int(parts[0]), minute=int(parts[1]), second=0, microsecond=0
            )
            return int(today.timestamp())
    except Exception:
        pass
    return now


def _enrich_slot(slot: dict) -> dict:
    now = int(time.time())
    entry_ts = slot.get("entry_timestamp") or 0
    if slot["status"] == "Occupied" and entry_ts > 0:
        elapsed_sec = max(0, now - entry_ts)
        slot["elapsed_hours"] = round(elapsed_sec / 3600.0, 2)
        slot["entry_time_formatted"] = datetime.fromtimestamp(entry_ts).strftime("%Y-%m-%d %H:%M")
    else:
        slot["elapsed_hours"] = 0.0
        slot["entry_time_formatted"] = "-"
    return slot


@router.get("/health")
def health_check(request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    stats = engine.get_statistics()
    return {
        "status": "healthy",
        "c_engine_loaded": True,
        "c_library_path": str(engine.lib_path),
        "database_path": str(db.db_path),
        "total_slots": stats["total_slots"],
        "timestamp": int(time.time()),
    }


@router.get("/dashboard")
def get_dashboard(request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    stats = engine.get_statistics()
    fee_config = engine.get_fee_rates()
    summary = db.get_transaction_summary()
    recent_transactions = db.list_transactions()[:6]
    active_vehicles = db.list_vehicles(status="Parked")[:8]
    now = int(time.time())
    for v in active_vehicles:
        v["duration_hours"] = round(max(0, now - v["entry_timestamp"]) / 3600.0, 2)
        v["entry_time_formatted"] = datetime.fromtimestamp(v["entry_timestamp"]).strftime("%Y-%m-%d %H:%M")
    for tx in recent_transactions:
        tx["entry_time_formatted"] = datetime.fromtimestamp(tx["entry_timestamp"]).strftime("%Y-%m-%d %H:%M")
        tx["exit_time_formatted"] = datetime.fromtimestamp(tx["exit_timestamp"]).strftime("%Y-%m-%d %H:%M")

    return {
        "statistics": stats,
        "fee_config": fee_config,
        "summary": summary,
        "recent_transactions": recent_transactions,
        "active_vehicles": active_vehicles,
    }


@router.get("/parking-slots")
def get_parking_slots(
    request: Request,
    status: Optional[str] = Query(default=None),
    zone: Optional[str] = Query(default=None),
):
    engine = request.app.state.engine
    slots = [_enrich_slot(s) for s in engine.get_all_slots()]
    if status and status.lower() != "all":
        slots = [s for s in slots if s["status"].lower() == status.lower()]
    if zone and zone.lower() != "all":
        slots = [s for s in slots if s["zone_label"].lower() == zone.lower()]
    return {
        "slots": slots,
        "statistics": engine.get_statistics(),
    }


@router.get("/vehicles")
def get_vehicles(
    request: Request,
    search: str = Query(default=""),
    vehicle_type: str = Query(default="all"),
    status: str = Query(default="all"),
):
    db = request.app.state.db
    vehicles = db.list_vehicles(search=search, vehicle_type=vehicle_type, status=status)
    now = int(time.time())
    for v in vehicles:
        end_ts = v["exit_timestamp"] if v["exit_timestamp"] else now
        v["duration_hours"] = round(max(0, end_ts - v["entry_timestamp"]) / 3600.0, 2)
        v["entry_time_formatted"] = datetime.fromtimestamp(v["entry_timestamp"]).strftime("%Y-%m-%d %H:%M")
        v["exit_time_formatted"] = (
            datetime.fromtimestamp(v["exit_timestamp"]).strftime("%Y-%m-%d %H:%M")
            if v["exit_timestamp"]
            else "-"
        )
    return {"vehicles": vehicles, "count": len(vehicles)}


@router.post("/vehicle-entry")
def vehicle_entry(payload: VehicleEntryRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    entry_ts = _parse_entry_time(payload.entry_time)

    try:
        slot_data = engine.vehicle_entry(
            reg_no=payload.registration_number,
            vehicle_type_str=payload.vehicle_type,
            owner_name=payload.owner_name or "Guest Driver",
            category_str=payload.category or "Standard",
            entry_timestamp=entry_ts,
        )
    except ValueError as exc:
        msg = str(exc)
        status_code = 409 if "already parked" in msg.lower() else 400
        if "full" in msg.lower():
            status_code = 409
        raise HTTPException(status_code=status_code, detail=msg)

    vehicle_id = db.record_vehicle_entry(slot_data)
    enriched = _enrich_slot(slot_data)
    return {
        "message": f"Vehicle {slot_data['vehicle_reg']} successfully parked at Slot #{slot_data['slot_no']}.",
        "vehicle_id": vehicle_id,
        "slot": enriched,
        "statistics": engine.get_statistics(),
    }


@router.post("/vehicle-exit")
def vehicle_exit(payload: VehicleExitRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db

    try:
        reg_norm = engine.normalize_reg(payload.registration_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    slot_no = engine.check_vehicle_exists(reg_norm)
    if slot_no <= 0:
        raise HTTPException(
            status_code=404,
            detail=f"Vehicle {reg_norm} is not currently parked in the facility.",
        )

    slot_before = engine.get_slot(slot_no)
    if payload.simulated_hours is not None:
        exit_ts = int(slot_before["entry_timestamp"] + round(payload.simulated_hours * 3600))
    else:
        exit_ts = int(time.time())

    try:
        exit_res = engine.vehicle_exit(reg_norm, exit_timestamp=exit_ts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    released_slot = engine.get_slot(exit_res["slot_no"])
    tx_record = db.record_vehicle_exit(
        reg_norm, exit_res, released_slot, payload.payment_method or "Simulated UPI"
    )
    tx_record["entry_time_formatted"] = datetime.fromtimestamp(tx_record["entry_timestamp"]).strftime(
        "%Y-%m-%d %H:%M"
    )
    tx_record["exit_time_formatted"] = datetime.fromtimestamp(tx_record["exit_timestamp"]).strftime(
        "%Y-%m-%d %H:%M"
    )

    return {
        "message": f"Vehicle {reg_norm} exited from Slot #{exit_res['slot_no']}. Simulated payment confirmed.",
        "transaction": tx_record,
        "statistics": engine.get_statistics(),
    }


@router.get("/parking-history")
def get_parking_history(
    request: Request,
    search: str = Query(default=""),
    vehicle_type: str = Query(default="all"),
    status: str = Query(default="all"),
    sort_by: str = Query(default="newest"),
):
    db = request.app.state.db
    records = db.list_transactions(
        search=search, vehicle_type=vehicle_type, status=status, sort_by=sort_by
    )
    for r in records:
        r["entry_time_formatted"] = datetime.fromtimestamp(r["entry_timestamp"]).strftime("%Y-%m-%d %H:%M")
        r["exit_time_formatted"] = datetime.fromtimestamp(r["exit_timestamp"]).strftime("%Y-%m-%d %H:%M")
    return {
        "transactions": records,
        "count": len(records),
        "summary": db.get_transaction_summary(),
    }


@router.get("/parking-statistics")
def get_parking_statistics(request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    stats = engine.get_statistics()
    slots = engine.get_all_slots()

    zones = {}
    for s in slots:
        z = s["zone_label"]
        if z not in zones:
            zones[z] = {"zone": z, "total": 0, "available": 0, "occupied": 0, "reserved": 0, "maintenance": 0}
        zones[z]["total"] += 1
        zones[z][s["status"].lower()] += 1

    return {
        "statistics": stats,
        "zones": list(zones.values()),
        "summary": db.get_transaction_summary(),
        "fee_config": engine.get_fee_rates(),
    }


@router.post("/reserve-slot")
def reserve_slot(payload: ReserveSlotRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db

    try:
        slot_data = engine.reserve_slot(payload.slot_no, payload.registration_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    res_id = db.record_reservation(
        slot_data, payload.vehicle_type or "Car", payload.owner_name or "Reserved Guest"
    )
    return {
        "message": f"Slot #{slot_data['slot_no']} reserved for {slot_data['reserved_reg']}.",
        "reservation_id": res_id,
        "slot": _enrich_slot(slot_data),
        "statistics": engine.get_statistics(),
    }


@router.post("/cancel-reservation")
def cancel_reservation(payload: CancelReservationRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db

    try:
        slot_data = engine.cancel_reservation(payload.slot_no)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.cancel_reservation(slot_data)
    return {
        "message": f"Reservation for Slot #{slot_data['slot_no']} cancelled.",
        "slot": _enrich_slot(slot_data),
        "statistics": engine.get_statistics(),
    }


@router.post("/slot-maintenance")
def toggle_slot_maintenance(payload: MaintenanceToggleRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db

    try:
        slot_data = engine.set_maintenance(payload.slot_no, payload.maintenance)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.upsert_slot(slot_data)
    state_str = "Maintenance" if payload.maintenance else "Available"
    return {
        "message": f"Slot #{slot_data['slot_no']} marked as {state_str}.",
        "slot": _enrich_slot(slot_data),
        "statistics": engine.get_statistics(),
    }


@router.post("/calculate-fee")
def calculate_fee(payload: FeeCalculatorRequest, request: Request):
    engine = request.app.state.engine
    try:
        breakdown = engine.calculate_fee(payload.vehicle_type, payload.duration_hours)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"breakdown": breakdown, "fee_config": engine.get_fee_rates()}


@router.get("/fee-config")
def get_fee_config(request: Request):
    return {"fee_config": request.app.state.engine.get_fee_rates()}


@router.post("/fee-config")
def update_fee_config(payload: FeeConfigRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    try:
        updated = engine.set_fee_rates(
            payload.bike_first_hour,
            payload.bike_additional_hour,
            payload.car_first_hour,
            payload.car_additional_hour,
            payload.ev_first_hour,
            payload.ev_additional_hour,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.set_config("fee_config", json.dumps(updated))
    return {"message": "Parking fee rates updated in C engine.", "fee_config": updated}


@router.post("/admin/login")
def admin_login(payload: AdminLoginRequest):
    if payload.username == DEMO_ADMIN_USER and payload.password == DEMO_ADMIN_PASS:
        return {
            "authenticated": True,
            "username": payload.username,
            "notice": "Demonstration authentication succeeded. Note: This uses demo credentials for academic showcase, not production-grade security.",
        }
    raise HTTPException(status_code=401, detail="Invalid demo admin credentials.")


@router.post("/admin/capacity")
def update_capacity(payload: CapacityUpdateRequest, request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    try:
        engine.set_capacity(payload.capacity)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.set_config("capacity", str(payload.capacity))
    db.save_all_slots_from_engine(engine.get_all_slots())
    return {
        "message": f"Parking capacity updated to {payload.capacity} slots.",
        "statistics": engine.get_statistics(),
    }


@router.get("/admin/reservations")
def get_reservations(request: Request):
    return {"reservations": request.app.state.db.list_reservations()}


@router.post("/admin/reset-demo")
def reset_demo(request: Request):
    engine = request.app.state.engine
    db = request.app.state.db
    db.reset_demo_state(engine, seed_demo=True)
    return {
        "message": "Demo dataset reset successfully.",
        "statistics": engine.get_statistics(),
    }
