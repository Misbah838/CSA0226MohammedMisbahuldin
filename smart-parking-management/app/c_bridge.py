import ctypes
import os
import platform
import subprocess
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

# Constants mirroring c_engine/parking.h
MAX_PARKING_SLOTS = 120
DEFAULT_PARKING_SLOTS = 36
REG_NO_LEN = 24
OWNER_NAME_LEN = 64
ZONE_NAME_LEN = 16

VEHICLE_NONE = 0
VEHICLE_CAR = 1
VEHICLE_BIKE = 2
VEHICLE_EV = 3

CATEGORY_STANDARD = 1
CATEGORY_EV_CHARGING = 2
CATEGORY_TWO_WHEELER = 3
CATEGORY_VIP = 4

SLOT_AVAILABLE = 0
SLOT_OCCUPIED = 1
SLOT_RESERVED = 2
SLOT_MAINTENANCE = 3

ERR_OK = 0
ERR_INVALID_INPUT = -1
ERR_DUPLICATE_VEHICLE = -2
ERR_PARKING_FULL = -3
ERR_VEHICLE_NOT_FOUND = -4
ERR_INVALID_SLOT = -5
ERR_SLOT_UNAVAILABLE = -6
ERR_INVALID_CAPACITY = -7
ERR_FILE_IO = -8

VEHICLE_TYPE_TO_INT = {
    "car": VEHICLE_CAR,
    "bike": VEHICLE_BIKE,
    "ev": VEHICLE_EV,
    "electric vehicle": VEHICLE_EV,
    "electric": VEHICLE_EV,
}

INT_TO_VEHICLE_TYPE = {
    VEHICLE_NONE: "None",
    VEHICLE_CAR: "Car",
    VEHICLE_BIKE: "Bike",
    VEHICLE_EV: "Electric Vehicle",
}

CATEGORY_TO_INT = {
    "standard": CATEGORY_STANDARD,
    "ev": CATEGORY_EV_CHARGING,
    "ev charging": CATEGORY_EV_CHARGING,
    "two-wheeler": CATEGORY_TWO_WHEELER,
    "two wheeler": CATEGORY_TWO_WHEELER,
    "bike": CATEGORY_TWO_WHEELER,
    "vip": CATEGORY_VIP,
}

INT_TO_CATEGORY = {
    CATEGORY_STANDARD: "Standard",
    CATEGORY_EV_CHARGING: "EV Charging",
    CATEGORY_TWO_WHEELER: "Two-Wheeler",
    CATEGORY_VIP: "VIP",
}

INT_TO_STATUS = {
    SLOT_AVAILABLE: "Available",
    SLOT_OCCUPIED: "Occupied",
    SLOT_RESERVED: "Reserved",
    SLOT_MAINTENANCE: "Maintenance",
}


class ParkingSlotStruct(ctypes.Structure):
    _fields_ = [
        ("slot_no", ctypes.c_int32),
        ("status", ctypes.c_int32),
        ("zone_type", ctypes.c_int32),
        ("zone_label", ctypes.c_char * ZONE_NAME_LEN),
        ("vehicle_reg", ctypes.c_char * REG_NO_LEN),
        ("vehicle_type", ctypes.c_int32),
        ("owner_name", ctypes.c_char * OWNER_NAME_LEN),
        ("category", ctypes.c_int32),
        ("entry_timestamp", ctypes.c_int64),
        ("reserved_reg", ctypes.c_char * REG_NO_LEN),
    ]


class FeeConfigStruct(ctypes.Structure):
    _fields_ = [
        ("bike_first_hour", ctypes.c_double),
        ("bike_additional_hour", ctypes.c_double),
        ("car_first_hour", ctypes.c_double),
        ("car_additional_hour", ctypes.c_double),
        ("ev_first_hour", ctypes.c_double),
        ("ev_additional_hour", ctypes.c_double),
    ]


class ParkingStatsStruct(ctypes.Structure):
    _fields_ = [
        ("total_slots", ctypes.c_int32),
        ("available_slots", ctypes.c_int32),
        ("occupied_slots", ctypes.c_int32),
        ("reserved_slots", ctypes.c_int32),
        ("maintenance_slots", ctypes.c_int32),
        ("total_cars", ctypes.c_int32),
        ("total_bikes", ctypes.c_int32),
        ("total_evs", ctypes.c_int32),
        ("total_entries_count", ctypes.c_int32),
        ("total_exits_count", ctypes.c_int32),
        ("occupancy_percentage", ctypes.c_double),
        ("total_revenue", ctypes.c_double),
    ]


def decode_c_str(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")


def error_code_to_message(code: int) -> str:
    mapping = {
        ERR_INVALID_INPUT: "Invalid vehicle registration or input parameters.",
        ERR_DUPLICATE_VEHICLE: "Vehicle with this registration number is already parked.",
        ERR_PARKING_FULL: "Parking facility is full for this vehicle category.",
        ERR_VEHICLE_NOT_FOUND: "Vehicle registration number was not found in active parking slots.",
        ERR_INVALID_SLOT: "Invalid parking slot number.",
        ERR_SLOT_UNAVAILABLE: "The selected parking slot is not available for this operation.",
        ERR_INVALID_CAPACITY: "Capacity must be between 30 and 120 slots.",
        ERR_FILE_IO: "C engine snapshot file I/O error.",
    }
    return mapping.get(code, f"C engine returned error code {code}.")


class CParkingEngineBridge:
    """Thread-safe ctypes bridge to the compiled C Smart Parking Engine shared library."""

    def __init__(self, c_dir: Optional[Path] = None):
        base_dir = Path(__file__).resolve().parent.parent
        self.c_dir = c_dir or (base_dir / "c_engine")
        self.lock = threading.RLock()
        self.lib_path = self._resolve_or_compile_library()
        self.lib = ctypes.CDLL(str(self.lib_path))
        self._bind_signatures()
        self.initialize(DEFAULT_PARKING_SLOTS)

    def _resolve_or_compile_library(self) -> Path:
        is_windows = platform.system().lower() == "windows"
        lib_name = "parking_engine.dll" if is_windows else "libparking_engine.so"
        lib_path = self.c_dir / lib_name

        if lib_path.exists():
            return lib_path

        # Attempt automatic compilation with gcc if present
        src_files = [
            str(self.c_dir / "parking.c"),
            str(self.c_dir / "parking_engine.c"),
        ]
        cmd = ["gcc", "-O2", "-shared"]
        if not is_windows:
            cmd.append("-fPIC")
        else:
            cmd.append("-DPARKING_EXPORTS")
        cmd.extend(src_files)
        cmd.extend(["-o", str(lib_path), "-lm"])

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except Exception as exc:
            raise RuntimeError(
                f"Compiled C library not found at {lib_path} and automatic GCC compilation failed: {exc}"
            ) from exc
        return lib_path

    def _bind_signatures(self) -> None:
        L = self.lib

        L.initialize_parking.argtypes = [ctypes.c_int]
        L.initialize_parking.restype = ctypes.c_int

        L.set_parking_capacity.argtypes = [ctypes.c_int]
        L.set_parking_capacity.restype = ctypes.c_int

        L.get_parking_capacity.argtypes = []
        L.get_parking_capacity.restype = ctypes.c_int

        L.get_available_slots.argtypes = [ctypes.c_int]
        L.get_available_slots.restype = ctypes.c_int

        L.allocate_slot.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p]
        L.allocate_slot.restype = ctypes.c_int

        L.release_slot.argtypes = [ctypes.c_int]
        L.release_slot.restype = ctypes.c_int

        L.check_vehicle_exists.argtypes = [ctypes.c_char_p]
        L.check_vehicle_exists.restype = ctypes.c_int

        L.vehicle_entry.argtypes = [
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int64,
            ctypes.POINTER(ctypes.c_int),
        ]
        L.vehicle_entry.restype = ctypes.c_int

        L.vehicle_exit.argtypes = [
            ctypes.c_char_p,
            ctypes.c_int64,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int64),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        L.vehicle_exit.restype = ctypes.c_int

        L.calculate_parking_fee.argtypes = [
            ctypes.c_int,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
        ]
        L.calculate_parking_fee.restype = ctypes.c_double

        L.set_fee_rates.argtypes = [
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
        ]
        L.set_fee_rates.restype = ctypes.c_int

        L.get_fee_rates.argtypes = [ctypes.POINTER(FeeConfigStruct)]
        L.get_fee_rates.restype = ctypes.c_int

        L.reserve_slot.argtypes = [ctypes.c_int, ctypes.c_char_p]
        L.reserve_slot.restype = ctypes.c_int

        L.cancel_slot_reservation.argtypes = [ctypes.c_int]
        L.cancel_slot_reservation.restype = ctypes.c_int

        L.set_slot_maintenance.argtypes = [ctypes.c_int, ctypes.c_int]
        L.set_slot_maintenance.restype = ctypes.c_int

        L.get_parking_statistics.argtypes = [ctypes.POINTER(ParkingStatsStruct)]
        L.get_parking_statistics.restype = ctypes.c_int

        L.get_slot_info.argtypes = [ctypes.c_int, ctypes.POINTER(ParkingSlotStruct)]
        L.get_slot_info.restype = ctypes.c_int

        L.get_all_slots.argtypes = [ctypes.POINTER(ParkingSlotStruct), ctypes.c_int]
        L.get_all_slots.restype = ctypes.c_int

        L.sync_slot_state.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int64,
            ctypes.c_char_p,
        ]
        L.sync_slot_state.restype = ctypes.c_int

        L.sync_engine_totals.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_double]
        L.sync_engine_totals.restype = ctypes.c_int

        L.normalize_registration.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        L.normalize_registration.restype = ctypes.c_int

    def normalize_reg(self, reg_no: str) -> str:
        with self.lock:
            buf = ctypes.create_string_buffer(REG_NO_LEN)
            rc = self.lib.normalize_registration(reg_no.encode("utf-8"), buf, REG_NO_LEN)
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return decode_c_str(buf.value)

    def initialize(self, capacity: int = DEFAULT_PARKING_SLOTS) -> None:
        with self.lock:
            rc = self.lib.initialize_parking(int(capacity))
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))

    def set_capacity(self, capacity: int) -> None:
        with self.lock:
            rc = self.lib.set_parking_capacity(int(capacity))
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))

    def get_capacity(self) -> int:
        with self.lock:
            return int(self.lib.get_parking_capacity())

    def get_available_slots_count(self, vehicle_type_str: Optional[str] = None) -> int:
        with self.lock:
            vtype = VEHICLE_NONE
            if vehicle_type_str:
                vtype = VEHICLE_TYPE_TO_INT.get(vehicle_type_str.strip().lower(), VEHICLE_NONE)
            return int(self.lib.get_available_slots(vtype))

    def check_vehicle_exists(self, reg_no: str) -> int:
        with self.lock:
            return int(self.lib.check_vehicle_exists(reg_no.encode("utf-8")))

    def vehicle_entry(
        self,
        reg_no: str,
        vehicle_type_str: str,
        owner_name: str = "Guest Driver",
        category_str: str = "Standard",
        entry_timestamp: Optional[int] = None,
    ) -> Dict:
        vtype = VEHICLE_TYPE_TO_INT.get(vehicle_type_str.strip().lower())
        if not vtype:
            raise ValueError("Unsupported vehicle type. Choose Car, Bike, or Electric Vehicle.")

        cat = CATEGORY_TO_INT.get((category_str or "standard").strip().lower(), CATEGORY_STANDARD)
        ts = int(entry_timestamp if entry_timestamp is not None else time.time())
        owner = (owner_name or "Guest Driver").strip() or "Guest Driver"

        with self.lock:
            out_slot = ctypes.c_int(0)
            rc = self.lib.vehicle_entry(
                reg_no.encode("utf-8"),
                vtype,
                owner.encode("utf-8"),
                cat,
                ts,
                ctypes.byref(out_slot),
            )
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))

            slot_info = self.get_slot(out_slot.value)
            return slot_info

    def vehicle_exit(self, reg_no: str, exit_timestamp: Optional[int] = None) -> Dict:
        ts = int(exit_timestamp if exit_timestamp is not None else time.time())
        with self.lock:
            out_slot = ctypes.c_int(0)
            out_vtype = ctypes.c_int(0)
            out_entry_ts = ctypes.c_int64(0)
            out_duration = ctypes.c_double(0.0)
            out_fee = ctypes.c_double(0.0)
            out_base = ctypes.c_double(0.0)
            out_extra = ctypes.c_double(0.0)

            rc = self.lib.vehicle_exit(
                reg_no.encode("utf-8"),
                ts,
                ctypes.byref(out_slot),
                ctypes.byref(out_vtype),
                ctypes.byref(out_entry_ts),
                ctypes.byref(out_duration),
                ctypes.byref(out_fee),
                ctypes.byref(out_base),
                ctypes.byref(out_extra),
            )
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))

            return {
                "slot_no": out_slot.value,
                "vehicle_type": INT_TO_VEHICLE_TYPE.get(out_vtype.value, "Car"),
                "entry_timestamp": out_entry_ts.value,
                "exit_timestamp": ts,
                "duration_hours": round(out_duration.value, 2),
                "base_fee": round(out_base.value, 2),
                "extra_fee": round(out_extra.value, 2),
                "total_fee": round(out_fee.value, 2),
            }

    def calculate_fee(self, vehicle_type_str: str, duration_hours: float) -> Dict:
        vtype = VEHICLE_TYPE_TO_INT.get(vehicle_type_str.strip().lower())
        if not vtype:
            raise ValueError("Unsupported vehicle type.")
        with self.lock:
            base = ctypes.c_double(0.0)
            extra = ctypes.c_double(0.0)
            total = self.lib.calculate_parking_fee(
                vtype, float(duration_hours), ctypes.byref(base), ctypes.byref(extra)
            )
            return {
                "vehicle_type": INT_TO_VEHICLE_TYPE[vtype],
                "duration_hours": round(float(duration_hours), 2),
                "billable_hours": max(1, int(-(-duration_hours // 1))),
                "base_fee": round(base.value, 2),
                "extra_fee": round(extra.value, 2),
                "total_fee": round(total, 2),
            }

    def set_fee_rates(
        self,
        bike_first: float,
        bike_extra: float,
        car_first: float,
        car_extra: float,
        ev_first: float,
        ev_extra: float,
    ) -> Dict:
        with self.lock:
            rc = self.lib.set_fee_rates(
                float(bike_first),
                float(bike_extra),
                float(car_first),
                float(car_extra),
                float(ev_first),
                float(ev_extra),
            )
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return self.get_fee_rates()

    def get_fee_rates(self) -> Dict:
        with self.lock:
            cfg = FeeConfigStruct()
            self.lib.get_fee_rates(ctypes.byref(cfg))
            return {
                "bike_first_hour": round(cfg.bike_first_hour, 2),
                "bike_additional_hour": round(cfg.bike_additional_hour, 2),
                "car_first_hour": round(cfg.car_first_hour, 2),
                "car_additional_hour": round(cfg.car_additional_hour, 2),
                "ev_first_hour": round(cfg.ev_first_hour, 2),
                "ev_additional_hour": round(cfg.ev_additional_hour, 2),
            }

    def reserve_slot(self, slot_no: int, reg_no: str) -> Dict:
        with self.lock:
            rc = self.lib.reserve_slot(int(slot_no), reg_no.encode("utf-8"))
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return self.get_slot(slot_no)

    def cancel_reservation(self, slot_no: int) -> Dict:
        with self.lock:
            rc = self.lib.cancel_slot_reservation(int(slot_no))
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return self.get_slot(slot_no)

    def set_maintenance(self, slot_no: int, enabled: bool) -> Dict:
        with self.lock:
            rc = self.lib.set_slot_maintenance(int(slot_no), 1 if enabled else 0)
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return self.get_slot(slot_no)

    def _slot_to_dict(self, s: ParkingSlotStruct) -> Dict:
        return {
            "slot_no": int(s.slot_no),
            "status": INT_TO_STATUS.get(s.status, "Available"),
            "status_code": int(s.status),
            "zone_type": INT_TO_CATEGORY.get(s.zone_type, "Standard"),
            "zone_label": decode_c_str(s.zone_label),
            "vehicle_reg": decode_c_str(s.vehicle_reg),
            "vehicle_type": INT_TO_VEHICLE_TYPE.get(s.vehicle_type, "None"),
            "owner_name": decode_c_str(s.owner_name),
            "category": INT_TO_CATEGORY.get(s.category, "Standard"),
            "entry_timestamp": int(s.entry_timestamp),
            "reserved_reg": decode_c_str(s.reserved_reg),
        }

    def get_slot(self, slot_no: int) -> Dict:
        with self.lock:
            s = ParkingSlotStruct()
            rc = self.lib.get_slot_info(int(slot_no), ctypes.byref(s))
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))
            return self._slot_to_dict(s)

    def get_all_slots(self) -> List[Dict]:
        with self.lock:
            arr = (ParkingSlotStruct * MAX_PARKING_SLOTS)()
            count = self.lib.get_all_slots(arr, MAX_PARKING_SLOTS)
            return [self._slot_to_dict(arr[i]) for i in range(count)]

    def get_statistics(self) -> Dict:
        with self.lock:
            st = ParkingStatsStruct()
            self.lib.get_parking_statistics(ctypes.byref(st))
            return {
                "total_slots": int(st.total_slots),
                "available_slots": int(st.available_slots),
                "occupied_slots": int(st.occupied_slots),
                "reserved_slots": int(st.reserved_slots),
                "maintenance_slots": int(st.maintenance_slots),
                "total_cars": int(st.total_cars),
                "total_bikes": int(st.total_bikes),
                "total_evs": int(st.total_evs),
                "total_entries_count": int(st.total_entries_count),
                "total_exits_count": int(st.total_exits_count),
                "occupancy_percentage": round(float(st.occupancy_percentage), 1),
                "total_revenue": round(float(st.total_revenue), 2),
            }

    def sync_slot_state(
        self,
        slot_no: int,
        status_code: int,
        vehicle_reg: str,
        vehicle_type_str: str,
        owner_name: str,
        category_str: str,
        entry_timestamp: int,
        reserved_reg: str,
    ) -> None:
        vtype = VEHICLE_TYPE_TO_INT.get((vehicle_type_str or "").lower(), VEHICLE_NONE)
        cat = CATEGORY_TO_INT.get((category_str or "standard").lower(), CATEGORY_STANDARD)
        with self.lock:
            rc = self.lib.sync_slot_state(
                int(slot_no),
                int(status_code),
                (vehicle_reg or "").encode("utf-8"),
                vtype,
                (owner_name or "").encode("utf-8"),
                cat,
                int(entry_timestamp or 0),
                (reserved_reg or "").encode("utf-8"),
            )
            if rc != ERR_OK:
                raise ValueError(error_code_to_message(rc))

    def sync_totals(self, total_entries: int, total_exits: int, total_revenue: float) -> None:
        with self.lock:
            self.lib.sync_engine_totals(int(total_entries), int(total_exits), float(total_revenue))
