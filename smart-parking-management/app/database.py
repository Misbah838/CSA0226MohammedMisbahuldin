import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, List, Optional

from app.c_bridge import (
    CParkingEngineBridge,
    DEFAULT_PARKING_SLOTS,
    SLOT_AVAILABLE,
    SLOT_MAINTENANCE,
    SLOT_OCCUPIED,
    SLOT_RESERVED,
)

STATUS_STR_TO_CODE = {
    "Available": SLOT_AVAILABLE,
    "Occupied": SLOT_OCCUPIED,
    "Reserved": SLOT_RESERVED,
    "Maintenance": SLOT_MAINTENANCE,
}


class ParkingDatabase:
    def __init__(self, db_path: Optional[str] = None):
        base_dir = Path(__file__).resolve().parent.parent
        default_path = base_dir / "data" / "smart_parking.db"
        self.db_path = Path(db_path or os.environ.get("PARKING_DB_PATH", str(default_path)))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS parking_slots (
                    slot_no INTEGER PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'Available',
                    zone_type TEXT NOT NULL DEFAULT 'Standard',
                    zone_label TEXT NOT NULL DEFAULT 'Zone A',
                    vehicle_reg TEXT DEFAULT '',
                    vehicle_type TEXT DEFAULT 'None',
                    owner_name TEXT DEFAULT '',
                    category TEXT DEFAULT 'Standard',
                    entry_timestamp INTEGER DEFAULT 0,
                    reserved_reg TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS vehicles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    owner_name TEXT DEFAULT 'Guest Driver',
                    slot_number INTEGER NOT NULL,
                    category TEXT DEFAULT 'Standard',
                    entry_timestamp INTEGER NOT NULL,
                    exit_timestamp INTEGER DEFAULT NULL,
                    status TEXT NOT NULL DEFAULT 'Parked'
                );

                CREATE TABLE IF NOT EXISTS parking_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vehicle_id INTEGER,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    owner_name TEXT DEFAULT 'Guest Driver',
                    slot_number INTEGER NOT NULL,
                    entry_timestamp INTEGER NOT NULL,
                    exit_timestamp INTEGER NOT NULL,
                    duration_hours REAL NOT NULL,
                    base_fee REAL NOT NULL,
                    extra_fee REAL NOT NULL,
                    parking_fee REAL NOT NULL,
                    transaction_status TEXT NOT NULL DEFAULT 'Paid (Simulated)',
                    payment_method TEXT DEFAULT 'Simulated UPI',
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slot_number INTEGER NOT NULL,
                    registration_number TEXT NOT NULL,
                    vehicle_type TEXT DEFAULT 'Car',
                    owner_name TEXT DEFAULT 'Reserved Guest',
                    reservation_status TEXT NOT NULL DEFAULT 'Active',
                    reserved_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS system_config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def get_config(self, key: str, default: Optional[str] = None) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM system_config WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_config(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_config (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def is_seeded(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM parking_slots").fetchone()
            return bool(row and row["cnt"] > 0)

    def save_all_slots_from_engine(self, slots: List[Dict]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM parking_slots")
            conn.executemany(
                """
                INSERT INTO parking_slots (
                    slot_no, status, zone_type, zone_label, vehicle_reg,
                    vehicle_type, owner_name, category, entry_timestamp, reserved_reg
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        s["slot_no"],
                        s["status"],
                        s["zone_type"],
                        s["zone_label"],
                        s["vehicle_reg"],
                        s["vehicle_type"],
                        s["owner_name"],
                        s["category"],
                        s["entry_timestamp"],
                        s["reserved_reg"],
                    )
                    for s in slots
                ],
            )

    def upsert_slot(self, s: Dict) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO parking_slots (
                    slot_no, status, zone_type, zone_label, vehicle_reg,
                    vehicle_type, owner_name, category, entry_timestamp, reserved_reg
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_no) DO UPDATE SET
                    status = excluded.status,
                    zone_type = excluded.zone_type,
                    zone_label = excluded.zone_label,
                    vehicle_reg = excluded.vehicle_reg,
                    vehicle_type = excluded.vehicle_type,
                    owner_name = excluded.owner_name,
                    category = excluded.category,
                    entry_timestamp = excluded.entry_timestamp,
                    reserved_reg = excluded.reserved_reg
                """,
                (
                    s["slot_no"],
                    s["status"],
                    s["zone_type"],
                    s["zone_label"],
                    s["vehicle_reg"],
                    s["vehicle_type"],
                    s["owner_name"],
                    s["category"],
                    s["entry_timestamp"],
                    s["reserved_reg"],
                ),
            )

    def record_vehicle_entry(self, slot_data: Dict) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO vehicles (
                    registration_number, vehicle_type, owner_name, slot_number,
                    category, entry_timestamp, status
                ) VALUES (?, ?, ?, ?, ?, ?, 'Parked')
                """,
                (
                    slot_data["vehicle_reg"],
                    slot_data["vehicle_type"],
                    slot_data["owner_name"],
                    slot_data["slot_no"],
                    slot_data["category"],
                    slot_data["entry_timestamp"],
                ),
            )
            # Mark any matching active reservation as Fulfilled
            conn.execute(
                """
                UPDATE reservations
                SET reservation_status = 'Fulfilled'
                WHERE slot_number = ? AND registration_number = ? AND reservation_status = 'Active'
                """,
                (slot_data["slot_no"], slot_data["vehicle_reg"]),
            )
            vehicle_id = cur.lastrowid
        self.upsert_slot(slot_data)
        return int(vehicle_id)

    def record_vehicle_exit(self, reg_no: str, exit_result: Dict, released_slot: Dict, payment_method: str) -> Dict:
        now_ts = int(time.time())
        with self._connect() as conn:
            vrow = conn.execute(
                """
                SELECT id, owner_name FROM vehicles
                WHERE registration_number = ? AND status = 'Parked'
                ORDER BY id DESC LIMIT 1
                """,
                (reg_no,),
            ).fetchone()

            vehicle_id = vrow["id"] if vrow else None
            owner_name = vrow["owner_name"] if vrow else "Guest Driver"

            if vehicle_id is not None:
                conn.execute(
                    """
                    UPDATE vehicles
                    SET exit_timestamp = ?, status = 'Exited'
                    WHERE id = ?
                    """,
                    (exit_result["exit_timestamp"], vehicle_id),
                )

            cur = conn.execute(
                """
                INSERT INTO parking_transactions (
                    vehicle_id, registration_number, vehicle_type, owner_name,
                    slot_number, entry_timestamp, exit_timestamp, duration_hours,
                    base_fee, extra_fee, parking_fee, transaction_status,
                    payment_method, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Paid (Simulated)', ?, ?)
                """,
                (
                    vehicle_id,
                    reg_no,
                    exit_result["vehicle_type"],
                    owner_name,
                    exit_result["slot_no"],
                    exit_result["entry_timestamp"],
                    exit_result["exit_timestamp"],
                    exit_result["duration_hours"],
                    exit_result["base_fee"],
                    exit_result["extra_fee"],
                    exit_result["total_fee"],
                    payment_method or "Simulated UPI",
                    now_ts,
                ),
            )
            tx_id = cur.lastrowid
        self.upsert_slot(released_slot)
        return {
            "transaction_id": tx_id,
            "registration_number": reg_no,
            "owner_name": owner_name,
            **exit_result,
            "transaction_status": "Paid (Simulated)",
            "payment_method": payment_method or "Simulated UPI",
        }

    def record_reservation(self, slot_data: Dict, vehicle_type: str, owner_name: str) -> int:
        now_ts = int(time.time())
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reservations (
                    slot_number, registration_number, vehicle_type, owner_name,
                    reservation_status, reserved_at
                ) VALUES (?, ?, ?, ?, 'Active', ?)
                """,
                (
                    slot_data["slot_no"],
                    slot_data["reserved_reg"],
                    vehicle_type or "Car",
                    owner_name or "Reserved Guest",
                    now_ts,
                ),
            )
            res_id = cur.lastrowid
        self.upsert_slot(slot_data)
        return int(res_id)

    def cancel_reservation(self, slot_data: Dict) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE reservations
                SET reservation_status = 'Cancelled'
                WHERE slot_number = ? AND reservation_status = 'Active'
                """,
                (slot_data["slot_no"],),
            )
        self.upsert_slot(slot_data)

    def list_vehicles(self, search: str = "", vehicle_type: str = "", status: str = "") -> List[Dict]:
        query = "SELECT * FROM vehicles WHERE 1=1"
        params: List = []
        if search:
            query += " AND (registration_number LIKE ? OR owner_name LIKE ?)"
            like = f"%{search.strip()}%"
            params.extend([like, like])
        if vehicle_type and vehicle_type.lower() != "all":
            query += " AND LOWER(vehicle_type) = LOWER(?)"
            params.append(vehicle_type)
        if status and status.lower() != "all":
            query += " AND LOWER(status) = LOWER(?)"
            params.append(status)
        query += " ORDER BY CASE WHEN status = 'Parked' THEN 0 ELSE 1 END, entry_timestamp DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def list_transactions(
        self,
        search: str = "",
        vehicle_type: str = "",
        status: str = "",
        sort_by: str = "newest",
    ) -> List[Dict]:
        query = "SELECT * FROM parking_transactions WHERE 1=1"
        params: List = []
        if search:
            query += " AND (registration_number LIKE ? OR owner_name LIKE ?)"
            like = f"%{search.strip()}%"
            params.extend([like, like])
        if vehicle_type and vehicle_type.lower() != "all":
            query += " AND LOWER(vehicle_type) = LOWER(?)"
            params.append(vehicle_type)
        if status and status.lower() != "all":
            query += " AND LOWER(transaction_status) LIKE LOWER(?)"
            params.append(f"%{status}%")

        order_map = {
            "newest": "exit_timestamp DESC, id DESC",
            "oldest": "exit_timestamp ASC, id ASC",
            "fee_high": "parking_fee DESC",
            "fee_low": "parking_fee ASC",
            "duration_high": "duration_hours DESC",
        }
        query += f" ORDER BY {order_map.get(sort_by, 'exit_timestamp DESC, id DESC')}"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def list_reservations(self) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reservations ORDER BY reserved_at DESC LIMIT 50"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_transaction_summary(self) -> Dict:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_exits,
                    COALESCE(SUM(parking_fee), 0.0) AS total_revenue,
                    COALESCE(AVG(duration_hours), 0.0) AS avg_duration
                FROM parking_transactions
                """
            ).fetchone()
            entries_row = conn.execute("SELECT COUNT(*) AS total_entries FROM vehicles").fetchone()
            return {
                "total_entries": int(entries_row["total_entries"]) if entries_row else 0,
                "total_exits": int(row["total_exits"]) if row else 0,
                "total_revenue": round(float(row["total_revenue"]), 2) if row else 0.0,
                "avg_duration": round(float(row["avg_duration"]), 2) if row else 0.0,
            }

    def bootstrap_and_sync_engine(self, engine: CParkingEngineBridge, seed_demo: bool = True) -> None:
        if not self.is_seeded():
            engine.initialize(DEFAULT_PARKING_SLOTS)
            self.set_config("capacity", str(DEFAULT_PARKING_SLOTS))
            self.set_config("fee_config", json.dumps(engine.get_fee_rates()))
            if seed_demo:
                self._seed_demo_data(engine)
            else:
                self.save_all_slots_from_engine(engine.get_all_slots())
            return

        # Hydrate C engine from persisted SQLite database
        cap_str = self.get_config("capacity", str(DEFAULT_PARKING_SLOTS))
        capacity = int(cap_str) if cap_str else DEFAULT_PARKING_SLOTS
        engine.initialize(capacity)

        fee_json = self.get_config("fee_config")
        if fee_json:
            cfg = json.loads(fee_json)
            engine.set_fee_rates(
                cfg["bike_first_hour"],
                cfg["bike_additional_hour"],
                cfg["car_first_hour"],
                cfg["car_additional_hour"],
                cfg["ev_first_hour"],
                cfg["ev_additional_hour"],
            )

        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM parking_slots ORDER BY slot_no ASC").fetchall()
            for r in rows:
                if r["slot_no"] <= capacity:
                    engine.sync_slot_state(
                        slot_no=r["slot_no"],
                        status_code=STATUS_STR_TO_CODE.get(r["status"], SLOT_AVAILABLE),
                        vehicle_reg=r["vehicle_reg"] or "",
                        vehicle_type_str=r["vehicle_type"] or "None",
                        owner_name=r["owner_name"] or "",
                        category_str=r["category"] or "Standard",
                        entry_timestamp=r["entry_timestamp"] or 0,
                        reserved_reg=r["reserved_reg"] or "",
                    )

        summary = self.get_transaction_summary()
        engine.sync_totals(
            summary["total_entries"],
            summary["total_exits"],
            summary["total_revenue"],
        )

    def reset_demo_state(self, engine: CParkingEngineBridge, seed_demo: bool = True) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                DELETE FROM parking_slots;
                DELETE FROM vehicles;
                DELETE FROM parking_transactions;
                DELETE FROM reservations;
                DELETE FROM system_config;
                """
            )
        self.bootstrap_and_sync_engine(engine, seed_demo=seed_demo)

    def _seed_demo_data(self, engine: CParkingEngineBridge) -> None:
        now = int(time.time())
        self.save_all_slots_from_engine(engine.get_all_slots())

        # Seed realistic sample completed transactions first
        sample_exits = [
            ("MH14CD4512", "Car", "Ananya Deshmukh", "Standard", now - 14400, now - 7000),
            ("KA05EV1024", "Electric Vehicle", "Vikram Nair", "EV Charging", now - 12000, now - 4500),
            ("DL03BK8821", "Bike", "Kabir Mehta", "Two-Wheeler", now - 9800, now - 6000),
            ("TN10XY3390", "Car", "Priya Iyer", "VIP", now - 18000, now - 6500),
            ("GJ01AB5509", "Bike", "Siddharth Joshi", "Two-Wheeler", now - 7200, now - 3500),
        ]
        for reg, vtype, owner, cat, entry_ts, exit_ts in sample_exits:
            slot_data = engine.vehicle_entry(reg, vtype, owner, cat, entry_ts)
            self.record_vehicle_entry(slot_data)
            exit_res = engine.vehicle_exit(reg, exit_ts)
            released = engine.get_slot(exit_res["slot_no"])
            self.record_vehicle_exit(reg, exit_res, released, "Simulated UPI")

        # Seed currently parked vehicles across Car, Bike, and EV zones
        sample_parked = [
            ("MH12SP2026", "Car", "Aarav Sharma", "Standard", now - 5400),
            ("KA01EV7788", "Electric Vehicle", "Diya Patel", "EV Charging", now - 3900),
            ("DL08BK3104", "Bike", "Rohan Verma", "Two-Wheeler", now - 2600),
            ("MH02VIP007", "Car", "Neha Kulkarni", "VIP", now - 7200),
            ("UP32EV4040", "Electric Vehicle", "Arjun Rao", "EV Charging", now - 1800),
            ("KA03MC9012", "Car", "Sneha Reddy", "Standard", now - 4200),
            ("PB10BK6721", "Bike", "Manpreet Singh", "Two-Wheeler", now - 1400),
        ]
        for reg, vtype, owner, cat, entry_ts in sample_parked:
            slot_data = engine.vehicle_entry(reg, vtype, owner, cat, entry_ts)
            self.record_vehicle_entry(slot_data)

        # Seed 2 reserved slots and 1 maintenance slot
        res1 = engine.reserve_slot(16, "TN09VIP999")
        self.record_reservation(res1, "Car", "VIP Guest Reservation")

        res2 = engine.reserve_slot(32, "KL07EV1122")
        self.record_reservation(res2, "Electric Vehicle", "EV Pre-Booking")

        maint = engine.set_maintenance(14, True)
        self.upsert_slot(maint)
