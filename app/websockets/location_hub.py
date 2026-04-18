"""
Location Hub
============
Driver  → WS /ws/driver/{ride_id}  → publishes JSON to Redis channel
Passenger → WS /ws/passenger/{ride_id} → subscribes to Redis channel, receives updates

Redis keys
----------
loc:ride:{ride_id}          HASH  {lat, lon, bearing, speed, updated_at}
loc:channel:{ride_id}       Pub/Sub channel name
"""

import asyncio
import json
import logging
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket, WebSocketDisconnect

from app.db.redis_client import get_redis

logger = logging.getLogger(__name__)

_LOCATION_TTL = 3600  # 1 hour – auto-expire stale location data


# ── helpers ──────────────────────────────────────────────────────────────────

def _location_hash_key(ride_id: int) -> str:
    return f"loc:ride:{ride_id}"


def _channel_name(ride_id: int) -> str:
    return f"loc:channel:{ride_id}"


async def _store_location(redis: aioredis.Redis, ride_id: int, payload: dict) -> None:
    key = _location_hash_key(ride_id)
    await redis.hset(key, mapping={k: str(v) for k, v in payload.items()})
    await redis.expire(key, _LOCATION_TTL)


async def get_last_location(ride_id: int) -> dict | None:
    redis = await get_redis()
    data = await redis.hgetall(_location_hash_key(ride_id))
    return data or None


# ── Driver WebSocket handler ──────────────────────────────────────────────────

async def driver_location_handler(websocket: WebSocket, ride_id: int, driver_user_id: int) -> None:
    """
    Accepts location updates from the driver and fans them out via Redis pub/sub.

    Expected JSON from driver:
        {"lat": 33.72, "lon": 73.04, "bearing": 180.0, "speed": 40.0}
    """
    await websocket.accept()
    redis: aioredis.Redis = await get_redis()
    channel = _channel_name(ride_id)
    logger.info("Driver %s connected for ride %s", driver_user_id, ride_id)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                payload: dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"error": "invalid JSON"}))
                continue

            required = {"lat", "lon"}
            if not required.issubset(payload):
                await websocket.send_text(json.dumps({"error": "lat and lon required"}))
                continue

            payload["ride_id"] = ride_id
            payload["driver_id"] = driver_user_id

            # persist latest location
            await _store_location(redis, ride_id, payload)

            # broadcast to all passenger subscribers
            await redis.publish(channel, json.dumps(payload))

            await websocket.send_text(json.dumps({"status": "ok"}))

    except WebSocketDisconnect:
        logger.info("Driver %s disconnected from ride %s", driver_user_id, ride_id)


# ── Passenger WebSocket handler ───────────────────────────────────────────────

async def passenger_location_handler(websocket: WebSocket, ride_id: int, user_id: int) -> None:
    """
    Subscribes to Redis channel and streams driver location updates to the passenger.
    On connect, immediately sends the last known location (if any).
    """
    await websocket.accept()
    redis: aioredis.Redis = await get_redis()
    channel = _channel_name(ride_id)
    logger.info("Passenger %s subscribed to ride %s", user_id, ride_id)

    # send last known position immediately
    last = await get_last_location(ride_id)
    if last:
        await websocket.send_text(json.dumps(last))

    pubsub = redis.pubsub()
    await pubsub.subscribe(channel)

    recv_task = asyncio.create_task(_listen_for_client_disconnect(websocket))

    try:
        async for message in pubsub.listen():
            if recv_task.done():
                break
            if message["type"] != "message":
                continue
            await websocket.send_text(message["data"])
    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
        logger.info("Passenger %s disconnected from ride %s", user_id, ride_id)


async def _listen_for_client_disconnect(websocket: WebSocket) -> None:
    """Drain client messages so disconnect is detected promptly."""
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
