from fastapi import HTTPException
from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import polyline as polyline_lib

from app.models.driver import Driver, Vehicle
from app.models.ride import Ride, RideStatus
from app.models.user import User
from app.schemas.ride import RideCreate, RideOut
from app.services.booking_service import (
    _apply_cancellation_penalty,
    _apply_completed_ride_credit,
    cancel_ride_bookings,
    mark_ride_bookings_completed,
)

MAX_DRIVER_PASSENGERS = 3
VALID_TRANSITIONS = {
    RideStatus.scheduled: {RideStatus.active, RideStatus.cancelled},
    RideStatus.active: {RideStatus.completed, RideStatus.cancelled},
    RideStatus.completed: set(),
    RideStatus.cancelled: set(),
}


def _wkb_point(lon: float, lat: float):
    return from_shape(Point(lon, lat), srid=4326)


def _wkb_linestring(encoded_polyline: str):
    coords = polyline_lib.decode(encoded_polyline, geojson=True)
    if len(coords) < 2:
        return None
    return from_shape(LineString(coords), srid=4326)


def _validate_transition(current: RideStatus, new: RideStatus) -> None:
    if new not in VALID_TRANSITIONS[current]:
        raise HTTPException(status_code=400, detail=f"Invalid ride status transition: {current} -> {new}")


async def _get_driver_for_user(current_user: User, db: AsyncSession, *, lock: bool = False) -> Driver | None:
    stmt = select(Driver).where(Driver.user_id == current_user.id)
    if lock:
        stmt = stmt.with_for_update()
    driver_q = await db.execute(stmt)
    return driver_q.scalars().first()


async def create_ride(data: RideCreate, current_user: User, db: AsyncSession) -> RideOut:
    driver = await _get_driver_for_user(current_user, db)
    if not driver:
        raise HTTPException(status_code=403, detail="User is not a registered driver")
    if not current_user.is_verified:
        raise HTTPException(status_code=403, detail="Verified user account required before posting rides")
    if not driver.is_verified:
        raise HTTPException(status_code=403, detail="Driver verification required before posting rides")

    vehicle_q = await db.execute(select(Vehicle).where(Vehicle.id == data.vehicle_id, Vehicle.driver_id == driver.id))
    vehicle: Vehicle | None = vehicle_q.scalars().first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found or does not belong to you")
    if not vehicle.is_active:
        raise HTTPException(status_code=400, detail="Vehicle is not active")

    if data.total_seats > MAX_DRIVER_PASSENGERS:
        raise HTTPException(status_code=400, detail="Driver protection policy allows at most 3 passenger seats")
    if not data.route_polyline:
        raise HTTPException(status_code=400, detail="Route polyline is required for route-based commuter matching")

    route_geom = None
    try:
        route_geom = _wkb_linestring(data.route_polyline)
    except Exception:
        route_geom = None
    if route_geom is None:
        raise HTTPException(status_code=400, detail="Invalid route polyline")

    ride = Ride(
        driver_id=driver.id,
        vehicle_id=data.vehicle_id,
        origin_label=data.origin_label,
        destination_label=data.destination_label,
        origin_point=_wkb_point(data.origin_lon, data.origin_lat),
        destination_point=_wkb_point(data.destination_lon, data.destination_lat),
        route_polyline=data.route_polyline,
        route_geometry=route_geom,
        departure_time=data.departure_time,
        estimated_arrival=data.estimated_arrival,
        total_seats=data.total_seats,
        available_seats=data.total_seats,
        price_per_seat=data.price_per_seat,
        status=RideStatus.scheduled,
    )
    db.add(ride)
    await db.commit()
    await db.refresh(ride)
    return RideOut.model_validate(ride)


async def get_ride(ride_id: int, db: AsyncSession) -> RideOut:
    result = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = result.scalars().first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    return RideOut.model_validate(ride)


async def transition_ride_status(ride_id: int, new_status: RideStatus, current_user: User, db: AsyncSession) -> RideOut:
    async with db.begin():
        driver = await _get_driver_for_user(current_user, db, lock=True)
        result = await db.execute(select(Ride).where(Ride.id == ride_id).with_for_update())
        ride = result.scalars().first()

        if not ride:
            raise HTTPException(status_code=404, detail="Ride not found")
        if not driver or ride.driver_id != driver.id:
            raise HTTPException(status_code=403, detail="Not your ride")

        _validate_transition(ride.status, new_status)
        previous_status = ride.status
        ride.status = new_status

        if new_status == RideStatus.cancelled:
            cancelled_bookings = await cancel_ride_bookings(ride.id, db)
            ride.available_seats = ride.total_seats
            if previous_status in {RideStatus.scheduled, RideStatus.active}:
                _apply_cancellation_penalty(current_user, late=previous_status == RideStatus.active)
        elif new_status == RideStatus.completed:
            _apply_completed_ride_credit(current_user)
            driver.total_rides += 1
            await mark_ride_bookings_completed(ride.id, db)

    refreshed = await db.execute(select(Ride).where(Ride.id == ride_id))
    ride = refreshed.scalars().first()
    return RideOut.model_validate(ride)


async def cancel_ride(ride_id: int, current_user: User, db: AsyncSession) -> dict:
    await transition_ride_status(ride_id, RideStatus.cancelled, current_user, db)
    return {"detail": "Ride cancelled"}


async def start_ride(ride_id: int, current_user: User, db: AsyncSession) -> RideOut:
    return await transition_ride_status(ride_id, RideStatus.active, current_user, db)


async def complete_ride(ride_id: int, current_user: User, db: AsyncSession) -> RideOut:
    return await transition_ride_status(ride_id, RideStatus.completed, current_user, db)
