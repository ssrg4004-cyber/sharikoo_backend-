from fastapi import APIRouter

from app.api.routes import auth, bookings, drivers, ratings, rides, ws

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(drivers.router)
api_router.include_router(rides.router)
api_router.include_router(bookings.router)
api_router.include_router(ratings.router)
api_router.include_router(ws.router)
