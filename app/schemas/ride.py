from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.booking import BookingStatus
from app.models.ride import RideStatus


class RideCreate(BaseModel):
    vehicle_id: int
    origin_label: str
    destination_label: str
    origin_lat: float
    origin_lon: float
    destination_lat: float
    destination_lon: float
    route_polyline: Optional[str] = None
    departure_time: datetime
    estimated_arrival: Optional[datetime] = None
    total_seats: int = Field(..., ge=1, le=3)
    price_per_seat: float = Field(..., gt=0)


class RideOut(BaseModel):
    id: int
    driver_id: int
    vehicle_id: int
    origin_label: str
    destination_label: str
    departure_time: datetime
    estimated_arrival: Optional[datetime]
    total_seats: int
    available_seats: int
    price_per_seat: float
    status: RideStatus
    route_polyline: Optional[str] = None

    model_config = {"from_attributes": True}


class RideSearchParams(BaseModel):
    pickup_lat: float
    pickup_lon: float
    dropoff_lat: float
    dropoff_lon: float
    departure_after: datetime
    departure_before: datetime
    seats_needed: int = Field(1, ge=1, le=3)
    max_pickup_distance_km: float = Field(1.5, ge=0.1, le=1.5)
    max_dropoff_distance_km: float = Field(1.5, ge=0.1, le=1.5)
    max_time_window_minutes: int = Field(45, ge=1, le=45)
    max_detour_ratio: float = Field(1.25, ge=1.0, le=1.25)

    @model_validator(mode="after")
    def validate_window(self):
        if self.departure_before <= self.departure_after:
            raise ValueError("departure_before must be after departure_after")
        if (self.departure_before - self.departure_after).total_seconds() / 60 > self.max_time_window_minutes:
            raise ValueError("time window cannot exceed 45 minutes")
        return self


class RideMatch(BaseModel):
    ride: RideOut
    pickup_distance_m: float
    dropoff_distance_m: float
    detour_ratio: float


class BookingCreate(BaseModel):
    ride_id: int
    seats_booked: int = Field(1, ge=1, le=3)
    pickup_label: Optional[str] = None
    dropoff_label: Optional[str] = None


class BookingOut(BaseModel):
    id: int
    ride_id: int
    passenger_id: int
    seats_booked: int
    total_price: float
    status: BookingStatus
    booked_at: datetime
    pickup_label: Optional[str]
    dropoff_label: Optional[str]
    confirmation_deadline_at: Optional[datetime] = None
    passenger_confirmed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class RatingCreate(BaseModel):
    booking_id: int
    ratee_id: int
    score: float
    comment: Optional[str] = None

    @field_validator("score")
    @classmethod
    def validate_score(cls, v: float) -> float:
        if not (1.0 <= v <= 5.0):
            raise ValueError("score must be between 1 and 5")
        return round(v * 2) / 2


class RatingOut(BaseModel):
    id: int
    booking_id: int
    rater_id: int
    ratee_id: int
    score: float
    comment: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class DriverCreate(BaseModel):
    license_number: str


class VehicleCreate(BaseModel):
    make: str
    model: str
    year: int
    color: str
    plate_number: str
    is_electric: bool = False


class VehicleOut(BaseModel):
    id: int
    make: str
    model: str
    year: int
    color: str
    plate_number: str
    is_electric: bool

    model_config = {"from_attributes": True}
