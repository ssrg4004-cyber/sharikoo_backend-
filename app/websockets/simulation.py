"""
Route Simulator
===============
Given an encoded Google polyline for a ride, this background task:

1. Decodes the polyline into (lat, lon) waypoints.
2. Walks each segment at `speed_kmh`, publishing a location update
   every `interval_s` seconds to the Redis pub/sub channel.
3. Stops when the route is complete or the task is cancelled.

Usage (from an endpoint or startup hook):
    asyncio.create_task(simulate_ride(ride_id=7, encoded_polyline="abc...", speed_kmh=40))
"""

import asyncio
import json
import math
import time

import polyline as polyline_lib
import redis.asyncio as aioredis

from app.db.redis_client import get_redis
from app.websockets.location_hub import _channel_name, _store_location


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlon = math.radians(lon2 - lon1)
    x = math.sin(dlon) * math.cos(math.radians(lat2))
    y = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _interpolate(lat1: float, lon1: float, lat2: float, lon2: float, fraction: float):
    return (
        lat1 + (lat2 - lat1) * fraction,
        lon1 + (lon2 - lon1) * fraction,
    )


async def simulate_ride(
    ride_id: int,
    encoded_polyline: str,
    speed_kmh: float = 40.0,
    interval_s: float = 2.0,
    driver_id: int = 0,
) -> None:
    """Coroutine – run as asyncio.create_task(simulate_ride(...))"""

    # decode: polyline lib returns [(lat, lon), ...]
    waypoints: list[tuple[float, float]] = polyline_lib.decode(encoded_polyline)
    if len(waypoints) < 2:
        return

    redis: aioredis.Redis = await get_redis()
    channel = _channel_name(ride_id)

    speed_ms = speed_kmh * 1000 / 3600  # m/s

    seg_idx = 0
    seg_progress_m = 0.0  # metres travelled into current segment

    while seg_idx < len(waypoints) - 1:
        p1 = waypoints[seg_idx]
        p2 = waypoints[seg_idx + 1]
        seg_len_m = _haversine_km(p1[0], p1[1], p2[0], p2[1]) * 1000

        if seg_len_m == 0:
            seg_idx += 1
            seg_progress_m = 0.0
            continue

        # advance position by distance covered in interval_s seconds
        travel_m = speed_ms * interval_s

        while seg_progress_m + travel_m < seg_len_m:
            seg_progress_m += travel_m
            fraction = seg_progress_m / seg_len_m
            lat, lon = _interpolate(p1[0], p1[1], p2[0], p2[1], fraction)
            bearing = _bearing(p1[0], p1[1], p2[0], p2[1])

            payload = {
                "ride_id": ride_id,
                "driver_id": driver_id,
                "lat": round(lat, 7),
                "lon": round(lon, 7),
                "bearing": round(bearing, 1),
                "speed": speed_kmh,
                "ts": int(time.time()),
            }
            await _store_location(redis, ride_id, payload)
            await redis.publish(channel, json.dumps(payload))
            await asyncio.sleep(interval_s)
            travel_m = speed_ms * interval_s  # reset for next tick

        # overshoot – carry remainder into next segment
        remainder = (seg_progress_m + travel_m) - seg_len_m
        seg_idx += 1
        seg_progress_m = remainder

    # publish final destination point
    last = waypoints[-1]
    final_payload = {
        "ride_id": ride_id,
        "driver_id": driver_id,
        "lat": last[0],
        "lon": last[1],
        "bearing": 0.0,
        "speed": 0.0,
        "ts": int(time.time()),
        "status": "arrived",
    }
    await _store_location(redis, ride_id, final_payload)
    await redis.publish(channel, json.dumps(final_payload))
