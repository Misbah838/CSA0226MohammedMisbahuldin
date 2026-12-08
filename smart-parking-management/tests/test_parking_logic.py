import tempfile
import time
from pathlib import Path

import pytest

from app.c_bridge import (
    CParkingEngineBridge,
    DEFAULT_PARKING_SLOTS,
    SLOT_AVAILABLE,
    SLOT_MAINTENANCE,
    SLOT_OCCUPIED,
    SLOT_RESERVED,
)
from app.database import ParkingDatabase


@pytest.fixture()
def engine():
    eng = CParkingEngineBridge()
    eng.initialize(DEFAULT_PARKING_SLOTS)
    return eng


def test_c_engine_initialization_and_capacity(engine):
    assert engine.get_capacity() == 36
    stats = engine.get_statistics()
    assert stats["total_slots"] == 36
    assert stats["available_slots"] == 36
    assert stats["occupied_slots"] == 0

    with pytest.raises(ValueError):
        engine.set_capacity(10)  # Below MIN_PARKING_SLOTS (30)


def test_c_vehicle_entry_duplicate_and_zone_allocation(engine):
    now = int(time.time())
    car_slot = engine.vehicle_entry("MH12AB1234", "Car", "Aarav", "Standard", now - 3600)
    assert car_slot["status"] == "Occupied"
    assert car_slot["vehicle_reg"] == "MH12AB1234"
    assert 1 <= car_slot["slot_no"] <= 14

    ev_slot = engine.vehicle_entry("KA01EV9001", "Electric Vehicle", "Diya", "EV Charging", now - 1800)
    assert 29 <= ev_slot["slot_no"] <= 36

    bike_slot = engine.vehicle_entry("DL05BK4422", "Bike", "Rohan", "Two-Wheeler", now - 900)
    assert 21 <= bike_slot["slot_no"] <= 28

    # Duplicate check (even with lowercase / spaces)
    with pytest.raises(ValueError, match="already parked"):
        engine.vehicle_entry("mh12 ab 1234", "Car", "Duplicate", "Standard", now)


def test_c_full_parking_scenario(engine):
    engine.initialize(30)
    now = int(time.time())
    # Fill all 30 slots
    for i in range(1, 31):
        vtype = "Bike" if i > 20 else "Car"
        cat = "Two-Wheeler" if i > 20 else "Standard"
        engine.vehicle_entry(f"MH12TST{i:03d}", vtype, "Tester", cat, now)

    stats = engine.get_statistics()
    assert stats["available_slots"] == 0
    assert stats["occupied_slots"] == 30

    with pytest.raises(ValueError, match="full"):
        engine.vehicle_entry("MH12FULL99", "Car", "Overflow", "Standard", now)


def test_c_fee_calculation_and_vehicle_exit(engine):
    # Default rates: Bike 20+10/hr, Car 40+20/hr, EV 30+15/hr
    bike_1h = engine.calculate_fee("Bike", 0.5)
    assert bike_1h["total_fee"] == 20.0

    car_3h = engine.calculate_fee("Car", 2.5)
    assert car_3h["base_fee"] == 40.0
    assert car_3h["extra_fee"] == 40.0
    assert car_3h["total_fee"] == 80.0

    ev_2h = engine.calculate_fee("Electric Vehicle", 2.0)
    assert ev_2h["total_fee"] == 45.0

    # Custom rates
    engine.set_fee_rates(25, 15, 50, 25, 35, 20)
    updated_car = engine.calculate_fee("Car", 2.0)
    assert updated_car["total_fee"] == 75.0

    now = int(time.time())
    slot = engine.vehicle_entry("MH14EX1111", "Car", "Priya", "Standard", now - 7200)
    exit_res = engine.vehicle_exit("MH14EX1111", exit_timestamp=now)
    assert exit_res["slot_no"] == slot["slot_no"]
    assert exit_res["total_fee"] == 75.0

    released = engine.get_slot(slot["slot_no"])
    assert released["status"] == "Available"


def test_c_reservation_and_maintenance(engine):
    res = engine.reserve_slot(15, "TN09VIP777")
    assert res["status"] == "Reserved"
    assert res["reserved_reg"] == "TN09VIP777"

    # Reserved vehicle gets its reserved slot upon entry
    parked = engine.vehicle_entry("TN09VIP777", "Car", "VIP", "Standard")
    assert parked["slot_no"] == 15
    assert parked["status"] == "Occupied"

    # Maintenance slot blocks parking
    maint = engine.set_maintenance(10, True)
    assert maint["status"] == "Maintenance"
    with pytest.raises(ValueError):
        engine.reserve_slot(10, "MH01AA0001")


def test_sqlite_persistence_and_rehydration():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = str(Path(tmpdir) / "test_parking.db")

        eng1 = CParkingEngineBridge()
        db1 = ParkingDatabase(db_path=db_file)
        db1.bootstrap_and_sync_engine(eng1, seed_demo=False)

        slot_data = eng1.vehicle_entry("KA02PER555", "Electric Vehicle", "Persisted User", "EV Charging", 1700000000)
        db1.record_vehicle_entry(slot_data)
        res_data = eng1.reserve_slot(17, "KA02RES888")
        db1.record_reservation(res_data, "Car", "Reserved Owner")

        # Simulate app restart with fresh C engine & DB instance
        eng2 = CParkingEngineBridge()
        db2 = ParkingDatabase(db_path=db_file)
        db2.bootstrap_and_sync_engine(eng2, seed_demo=False)

        assert eng2.check_vehicle_exists("KA02PER555") == slot_data["slot_no"]
        rehydrated_slot = eng2.get_slot(17)
        assert rehydrated_slot["status"] == "Reserved"
        assert rehydrated_slot["reserved_reg"] == "KA02RES888"
