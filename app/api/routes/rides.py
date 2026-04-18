import asyncio
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.ride import RideCreate, RideMatch, RideOut, RideSearchParams
from app.services.matching_service import search_rides
from app.services.ride_service import cancel_ride, complete_ride, create_ride, get_ride, start_ride
from app.websockets.simulation import simulate_ride

router = APIRouter(prefix="/rides", tags=["rides"])


@router.post("", response_model=RideOut, status_code=201)
async def create_ride_route(
    data: RideCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await create_ride(data, current_user, db)


@router.get("/search", response_model=list[RideMatch])
async def search_rides_route(
    pickup_lat: float = Query(...),
    pickup_lon: float = Query(...),
    dropoff_lat: float = Query(...),
    dropoff_lon: float = Query(...),
    departure_after: str = Query(..., description="ISO-8601 datetime"),
    departure_before: str = Query(..., description="ISO-8601 datetime"),
    seats_needed: int = Query(1, ge=1, le=3),
    max_pickup_km: float = Query(1.5, ge=0.1, le=1.5),
    max_dropoff_km: float = Query(1.5, ge=0.1, le=1.5),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    params = RideSearchParams(
        pickup_lat=pickup_lat,
        pickup_lon=pickup_lon,
        dropoff_lat=dropoff_lat,
        dropoff_lon=dropoff_lon,
        departure_after=datetime.fromisoformat(departure_after),
        departure_before=datetime.fromisoformat(departure_before),
        seats_needed=seats_needed,
        max_pickup_distance_km=max_pickup_km,
        max_dropoff_distance_km=max_dropoff_km,
    )
    return await search_rides(params, db)


@router.get("/{ride_id}", response_model=RideOut)
async def get_ride_route(
    ride_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await get_ride(ride_id, db)


@router.post("/{ride_id}/start", response_model=RideOut, status_code=200)
async def start_ride_route(
    ride_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await start_ride(ride_id, current_user, db)


@router.post("/{ride_id}/complete", response_model=RideOut, status_code=200)
async def complete_ride_route(
    ride_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await complete_ride(ride_id, current_user, db)


@router.delete("/{ride_id}", status_code=200)
async def cancel_ride_route(
    ride_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await cancel_ride(ride_id, current_user, db)


@router.post("/{ride_id}/simulate", status_code=202)
async def start_simulation_route(
    ride_id: int,
    speed_kmh: float = Query(40.0, ge=10.0, le=120.0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ride = await get_ride(ride_id, db)
    if not ride.route_polyline:
        return {"detail": "No polyline attached to this ride. Cannot simulate."}

    asyncio.create_task(
        simulate_ride(
            ride_id=ride_id,
            encoded_polyline=ride.route_polyline,
            speed_kmh=speed_kmh,
            driver_id=ride.driver_id,
        )
    )
    return {"detail": f"Simulation started for ride {ride_id}"}
