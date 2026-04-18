"""Commute-focused matching rules with route-based marketplace constraints."""

from typing import List

from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ride import Ride, RideStatus
from app.schemas.ride import RideMatch, RideOut, RideSearchParams

MAX_PICKUP_DISTANCE_KM = 1.5
MAX_DROPOFF_DISTANCE_KM = 1.5
MAX_TIME_WINDOW_MINUTES = 45
MAX_DETOUR_RATIO = 1.25
MAX_PASSENGERS = 3


async def search_rides(params: RideSearchParams, db: AsyncSession) -> List[RideMatch]:
    pickup_km = min(params.max_pickup_distance_km, MAX_PICKUP_DISTANCE_KM)
    dropoff_km = min(params.max_dropoff_distance_km, MAX_DROPOFF_DISTANCE_KM)
    max_detour_ratio = min(params.max_detour_ratio, MAX_DETOUR_RATIO)

    pickup_geog = func.ST_SetSRID(func.ST_MakePoint(params.pickup_lon, params.pickup_lat), 4326).cast(text("geography"))
    dropoff_geog = func.ST_SetSRID(func.ST_MakePoint(params.dropoff_lon, params.dropoff_lat), 4326).cast(text("geography"))

    route_geog = func.cast(Ride.route_geometry, text("geography"))
    route_geom = Ride.route_geometry

    pickup_dist_m = func.ST_Distance(route_geog, pickup_geog)
    dropoff_dist_m = func.ST_Distance(route_geog, dropoff_geog)
    pickup_loc = func.ST_LineLocatePoint(route_geom, func.ST_SetSRID(func.ST_MakePoint(params.pickup_lon, params.pickup_lat), 4326))
    dropoff_loc = func.ST_LineLocatePoint(route_geom, func.ST_SetSRID(func.ST_MakePoint(params.dropoff_lon, params.dropoff_lat), 4326))

    stmt = (
        select(
            Ride,
            pickup_dist_m.label("pickup_dist"),
            dropoff_dist_m.label("dropoff_dist"),
            pickup_loc.label("pickup_loc"),
            dropoff_loc.label("dropoff_loc"),
        )
        .where(
            and_(
                Ride.status == RideStatus.scheduled,
                Ride.route_geometry.is_not(None),
                Ride.total_seats <= MAX_PASSENGERS,
                Ride.available_seats >= params.seats_needed,
                Ride.available_seats > 0,
                Ride.departure_time >= params.departure_after,
                Ride.departure_time <= params.departure_before,
                func.ST_DWithin(route_geog, pickup_geog, pickup_km * 1000),
                func.ST_DWithin(route_geog, dropoff_geog, dropoff_km * 1000),
                pickup_loc < dropoff_loc,
            )
        )
        .order_by((pickup_dist_m + dropoff_dist_m).asc(), Ride.departure_time.asc())
        .limit(50)
    )

    rows = (await db.execute(stmt)).all()

    matches: List[RideMatch] = []
    for ride, p_dist, d_dist, p_loc, d_loc in rows:
        detour = await _compute_passenger_detour_ratio(
            ride=ride,
            pickup_lat=params.pickup_lat,
            pickup_lon=params.pickup_lon,
            dropoff_lat=params.dropoff_lat,
            dropoff_lon=params.dropoff_lon,
            db=db,
        )
        if detour is None or detour > max_detour_ratio:
            continue
        matches.append(
            RideMatch(
                ride=RideOut.model_validate(ride),
                pickup_distance_m=round(float(p_dist), 1),
                dropoff_distance_m=round(float(d_dist), 1),
                detour_ratio=round(detour, 3),
            )
        )

    return matches


async def _compute_passenger_detour_ratio(
    *,
    ride: Ride,
    pickup_lat: float,
    pickup_lon: float,
    dropoff_lat: float,
    dropoff_lon: float,
    db: AsyncSession,
) -> float | None:
    if ride.route_geometry is None:
        return None

    pickup_geom = func.ST_SetSRID(func.ST_MakePoint(pickup_lon, pickup_lat), 4326)
    dropoff_geom = func.ST_SetSRID(func.ST_MakePoint(dropoff_lon, dropoff_lat), 4326)
    pickup_geog = pickup_geom.cast(text("geography"))
    dropoff_geog = dropoff_geom.cast(text("geography"))

    pickup_loc = func.ST_LineLocatePoint(ride.route_geometry, pickup_geom)
    dropoff_loc = func.ST_LineLocatePoint(ride.route_geometry, dropoff_geom)
    route_segment = func.ST_LineSubstring(ride.route_geometry, pickup_loc, dropoff_loc)
    segment_geog = func.cast(route_segment, text("geography"))

    stmt = select(
        pickup_loc.label("pickup_loc"),
        dropoff_loc.label("dropoff_loc"),
        func.ST_Length(segment_geog).label("segment_len"),
        func.ST_Distance(pickup_geog, dropoff_geog).label("direct_len"),
    )
    row = (await db.execute(stmt)).first()
    if not row or row.pickup_loc is None or row.dropoff_loc is None:
        return None
    if row.pickup_loc >= row.dropoff_loc:
        return None
    if not row.direct_len or float(row.direct_len) <= 0:
        return 1.0
    if not row.segment_len:
        return None
    return float(row.segment_len) / float(row.direct_len)
