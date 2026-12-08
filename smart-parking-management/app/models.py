from typing import Optional
from pydantic import BaseModel, Field


class VehicleEntryRequest(BaseModel):
    registration_number: str = Field(..., min_length=3, max_length=20)
    vehicle_type: str = Field(..., description="Car, Bike, or Electric Vehicle")
    owner_name: Optional[str] = Field(default="Guest Driver", max_length=60)
    category: Optional[str] = Field(default="Standard")
    entry_time: Optional[str] = Field(default=None, description="Optional ISO timestamp or HH:MM")


class VehicleExitRequest(BaseModel):
    registration_number: str = Field(..., min_length=3, max_length=20)
    simulated_hours: Optional[float] = Field(
        default=None,
        ge=0.1,
        le=720.0,
        description="Optional simulated parking duration in hours for college demo testing",
    )
    payment_method: Optional[str] = Field(default="Simulated UPI")


class ReserveSlotRequest(BaseModel):
    slot_no: int = Field(..., ge=1, le=120)
    registration_number: str = Field(..., min_length=3, max_length=20)
    vehicle_type: Optional[str] = Field(default="Car")
    owner_name: Optional[str] = Field(default="Reserved Guest", max_length=60)


class CancelReservationRequest(BaseModel):
    slot_no: int = Field(..., ge=1, le=120)


class MaintenanceToggleRequest(BaseModel):
    slot_no: int = Field(..., ge=1, le=120)
    maintenance: bool


class FeeConfigRequest(BaseModel):
    bike_first_hour: float = Field(..., ge=0, le=10000)
    bike_additional_hour: float = Field(..., ge=0, le=10000)
    car_first_hour: float = Field(..., ge=0, le=10000)
    car_additional_hour: float = Field(..., ge=0, le=10000)
    ev_first_hour: float = Field(..., ge=0, le=10000)
    ev_additional_hour: float = Field(..., ge=0, le=10000)


class FeeCalculatorRequest(BaseModel):
    vehicle_type: str
    duration_hours: float = Field(..., gt=0, le=720)


class CapacityUpdateRequest(BaseModel):
    capacity: int = Field(..., ge=30, le=120)


class AdminLoginRequest(BaseModel):
    username: str
    password: str
