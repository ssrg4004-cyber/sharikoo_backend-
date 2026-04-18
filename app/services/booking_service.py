"""Booking and trust handling for commute rides."""

from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.redis_client import get_redis
from app.models.booking import Booking, BookingStatus
from app.models.ride import Ride, RideStatus
from app.models.user import User
from app.schemas.ride import BookingCreate, BookingOut

_LOCK_TTL = settings.SEAT_LOCK_TTL_SECONDS
BOOKING_CONFIRMATION_LEAD_MINUTES = 60
LATE_CANCELLATION_CUTOFF_MINUTES = 120
MAX_DRIVER_PASSENGERS = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _recalculate_reliability(user: User) -> None:
    score = 100.0
    score -= user.cancellation_count * 10.0
    score -= user.no_show_count * 25.0
    score += min(user.completed_rides, 20) * 1.5
    user.reliability_score = round(max(0.0, min(100.0, score)), 2)


def _apply_cancellation_penalty(user: User, *, late: bool) -> None:
    user.cancellation_count += 2 if late else 1
    _recalculate_reliability(user)


def _apply_no_show_penalty(user: User) -> None:
    user.no_show_count += 1
    _recalculate_reliability(user)


def _apply_completed_ride_credit(user: User) -> None:
    user.completed_rides += 1
    _recalculate_reliability(user)


def _driver_id_for_user(user: User) -> int | None:
    if user.driver_profile:
        return user.driver_profile.id
    return None


def _build_confirmation_deadline(ride: Ride) -> datetime:
    deadline = ride.departure_time - timedelta(minutes=BOOKING_CONFIRMATION_LEAD_MINUTES)
    return max(deadline, _now())


def _is_late_cancellation(ride: Ride) -> bool:
    return (ride.departure_time - _now()) <= timedelta(minutes=LATE_CANCELLATION_CUTOFF_MINUTES)


def _require_verified_passenger(current_user: User) -> None:
    if not current_user.is_verified:
        raise HTTPException(status_code=403, detail="Passenger verification required before booking rides")


async def book_seat(data: BookingCreate, current_user: User, db: AsyncSession) -> BookingOut:
    _require_verified_passenger(current_user)

    redis: aioredis.Redis = await get_redis()
    lock_key = f"seat_lock:ride:{data.ride_id}"

    acquired = await redis.set(lock_key, current_user.id, nx=True, ex=_LOCK_TTL)
    if not acquired:
        raise HTTPException(status_code=409, detail="Ride is being booked by another user. Try again in a moment.")

    try:
        async with db.begin():
            ride = (
                (
                    await db.execute(
                        select(Ride).where(Ride.id == data.ride_id).with_for_update()
                    )
                )
                .scalars()
                .first()
            )

            if not ride:
                raise HTTPException(status_code=404, detail="Ride not found")
            if ride.status != RideStatus.scheduled:
                raise HTTPException(status_code=400, detail="Ride is not available for booking")
            if ride.total_seats > MAX_DRIVER_PASSENGERS:
                raise HTTPException(status_code=400, detail="Ride exceeds driver protection seat policy")
            if ride.driver_id == _driver_id_for_user(current_user):
                raise HTTPException(status_code=400, detail="Driver cannot book their own ride")
            if data.seats_booked > MAX_DRIVER_PASSENGERS:
                raise HTTPException(status_code=400, detail="Maximum 3 seats may be booked")
            if ride.available_seats < data.seats_booked:
                raise HTTPException(status_code=400, detail=f"Only {ride.available_seats} seat(s) available")

            dup = (
                (
                    await db.execute(
                        select(Booking).where(
                            Booking.ride_id == data.ride_id,
                            Booking.passenger_id == current_user.id,
                            Booking.status.in_([BookingStatus.pending, BookingStatus.confirmed]),
                        )
                    )
                )
                .scalars()
                .first()
            )
            if dup:
                raise HTTPException(status_code=400, detail="You already have an active booking for this ride")

            total_price = ride.price_per_seat * data.seats_booked
            booking = Booking(
                ride_id=data.ride_id,
                passenger_id=current_user.id,
                seats_booked=data.seats_booked,
                total_price=total_price,
                pickup_label=data.pickup_label,
                dropoff_label=data.dropoff_label,
                status=BookingStatus.confirmed,
                confirmation_deadline_at=_build_confirmation_deadline(ride),
            )
            ride.available_seats -= data.seats_booked
            db.add(booking)

        await db.refresh(booking)
        return BookingOut.model_validate(booking)
    finally:
        await redis.delete(lock_key)


async def confirm_booking(booking_id: int, current_user: User, db: AsyncSession) -> BookingOut:
    async with db.begin():
        booking = (
            (
                await db.execute(
                    select(Booking).where(Booking.id == booking_id).with_for_update()
                )
            )
            .scalars()
            .first()
        )
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if booking.passenger_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not your booking")
        if booking.status != BookingStatus.confirmed:
            raise HTTPException(status_code=400, detail="Only confirmed bookings can be acknowledged")
        if booking.passenger_confirmed_at is not None:
            return BookingOut.model_validate(booking)
        if booking.confirmation_deadline_at and _now() > booking.confirmation_deadline_at:
            raise HTTPException(status_code=400, detail="Confirmation window already passed")

        booking.passenger_confirmed_at = _now()

    await db.refresh(booking)
    return BookingOut.model_validate(booking)


async def cancel_booking(booking_id: int, current_user: User, db: AsyncSession) -> dict:
    async with db.begin():
        booking = (
            (
                await db.execute(
                    select(Booking).where(Booking.id == booking_id).with_for_update()
                )
            )
            .scalars()
            .first()
        )

        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        if booking.passenger_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not your booking")
        if booking.status not in (BookingStatus.pending, BookingStatus.confirmed):
            raise HTTPException(status_code=400, detail="Booking cannot be cancelled")

        ride = (
            (
                await db.execute(
                    select(Ride).where(Ride.id == booking.ride_id).with_for_update()
                )
            )
            .scalars()
            .first()
        )
        passenger = (
            (await db.execute(select(User).where(User.id == booking.passenger_id).with_for_update()))
            .scalars()
            .first()
        )

        booking.status = BookingStatus.cancelled
        booking.cancelled_at = _now()
        if ride and ride.status == RideStatus.scheduled:
            ride.available_seats = min(ride.total_seats, ride.available_seats + booking.seats_booked)
            if passenger:
                _apply_cancellation_penalty(passenger, late=_is_late_cancellation(ride))

    return {"detail": "Booking cancelled"}


async def expire_unconfirmed_bookings(db: AsyncSession) -> dict:
    now = _now()
    async with db.begin():
        result = await db.execute(
            select(Booking)
            .where(
                Booking.status == BookingStatus.confirmed,
                Booking.passenger_confirmed_at.is_(None),
                Booking.confirmation_deadline_at.is_not(None),
                Booking.confirmation_deadline_at < now,
            )
            .with_for_update()
        )
        expired = result.scalars().all()

        count = 0
        for booking in expired:
            ride = (
                (await db.execute(select(Ride).where(Ride.id == booking.ride_id).with_for_update()))
                .scalars()
                .first()
            )
            passenger = (
                (await db.execute(select(User).where(User.id == booking.passenger_id).with_for_update()))
                .scalars()
                .first()
            )

            booking.status = BookingStatus.cancelled
            booking.cancelled_at = now
            if ride and ride.status == RideStatus.scheduled:
                ride.available_seats = min(ride.total_seats, ride.available_seats + booking.seats_booked)
            if passenger:
                _apply_no_show_penalty(passenger)
            count += 1

    return {"expired_bookings": count}


async def cancel_ride_bookings(ride_id: int, db: AsyncSession) -> int:
    result = await db.execute(
        select(Booking)
        .where(
            Booking.ride_id == ride_id,
            Booking.status.in_([BookingStatus.pending, BookingStatus.confirmed]),
        )
        .with_for_update()
    )
    bookings = result.scalars().all()

    count = 0
    for booking in bookings:
        booking.status = BookingStatus.cancelled
        booking.cancelled_at = _now()
        count += 1
    return count


async def mark_ride_bookings_completed(ride_id: int, db: AsyncSession) -> None:
    bookings = (
        (
            await db.execute(
                select(Booking).where(
                    Booking.ride_id == ride_id,
                    Booking.status == BookingStatus.confirmed,
                ).with_for_update()
            )
        )
        .scalars()
        .all()
    )
    for booking in bookings:
        booking.status = BookingStatus.completed
        passenger = (
            (await db.execute(select(User).where(User.id == booking.passenger_id).with_for_update()))
            .scalars()
            .first()
        )
        if passenger:
            _apply_completed_ride_credit(passenger)


async def get_my_bookings(current_user: User, db: AsyncSession) -> list[BookingOut]:
    result = await db.execute(
        select(Booking).where(Booking.passenger_id == current_user.id).order_by(Booking.booked_at.desc())
    )
    return [BookingOut.model_validate(b) for b in result.scalars().all()]
