"""
WebSocket endpoints
-------------------
ws://host/ws/driver/{ride_id}?token=<jwt>
    Driver connects here and sends JSON location frames.

ws://host/ws/passenger/{ride_id}?token=<jwt>
    Passenger connects here and receives driver location frames.

Authentication is done via query-param token (browsers can't send
Authorization headers in WebSocket handshakes).
"""

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.security import decode_token
from app.websockets.location_hub import (
    driver_location_handler,
    passenger_location_handler,
)

router = APIRouter(tags=["websockets"])


async def _authenticate_ws(websocket: WebSocket, token: str) -> int | None:
    user_id_str = decode_token(token)
    if not user_id_str:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
    return int(user_id_str)


@router.websocket("/ws/driver/{ride_id}")
async def driver_ws(
    websocket: WebSocket,
    ride_id: int,
    token: str = Query(...),
):
    user_id = await _authenticate_ws(websocket, token)
    if user_id is None:
        return
    try:
        await driver_location_handler(websocket, ride_id, driver_user_id=user_id)
    except WebSocketDisconnect:
        pass


@router.websocket("/ws/passenger/{ride_id}")
async def passenger_ws(
    websocket: WebSocket,
    ride_id: int,
    token: str = Query(...),
):
    user_id = await _authenticate_ws(websocket, token)
    if user_id is None:
        return
    try:
        await passenger_location_handler(websocket, ride_id, user_id=user_id)
    except WebSocketDisconnect:
        pass
