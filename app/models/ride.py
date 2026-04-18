import enum
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RideStatus(str, enum.Enum):
    scheduled = "scheduled"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class Ride(Base):
    __tablename__ = "rides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    driver_id: Mapped[int] = mapped_column(Integer, ForeignKey("drivers.id", ondelete="CASCADE"))
    vehicle_id: Mapped[int] = mapped_column(Integer, ForeignKey("vehicles.id"))

    origin_label: Mapped[str] = mapped_column(String(255))
    destination_label: Mapped[str] = mapped_column(String(255))

    origin_point = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    destination_point = mapped_column(Geometry("POINT", srid=4326), nullable=False)

    route_polyline: Mapped[str | None] = mapped_column(Text)
    route_geometry = mapped_column(Geometry("LINESTRING", srid=4326), nullable=True)

    departure_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    estimated_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    total_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    available_seats: Mapped[int] = mapped_column(Integer, nullable=False)
    price_per_seat: Mapped[float] = mapped_column(Float, nullable=False)

    status: Mapped[RideStatus] = mapped_column(
        Enum(RideStatus, name="ridestatus"), default=RideStatus.scheduled, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    driver = relationship("Driver", back_populates="rides")
    vehicle = relationship("Vehicle", back_populates="rides")
    bookings = relationship("Booking", back_populates="ride")
