import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class BookingStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    cancelled = "cancelled"
    completed = "completed"


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ride_id: Mapped[int] = mapped_column(Integer, ForeignKey("rides.id", ondelete="CASCADE"), index=True)
    passenger_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)

    seats_booked: Mapped[int] = mapped_column(Integer, default=1)
    total_price: Mapped[float] = mapped_column(Float, nullable=False)

    # Optional per-booking pickup / drop coords (passenger may differ slightly from ride origin)
    pickup_label: Mapped[str | None] = mapped_column(String(255))
    dropoff_label: Mapped[str | None] = mapped_column(String(255))

    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, name="bookingstatus"), default=BookingStatus.pending, index=True
    )
    booked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Pre-ride confirmation state
    confirmation_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    passenger_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    ride = relationship("Ride", back_populates="bookings")
    passenger = relationship("User", back_populates="bookings")
