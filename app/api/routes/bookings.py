from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.ride import BookingCreate, BookingOut
from app.services.booking_service import (
    book_seat,
    cancel_booking,
    confirm_booking,
    expire_unconfirmed_bookings,
    get_my_bookings,
)

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingOut, status_code=201)
async def book_seat_route(
    data: BookingCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await book_seat(data, current_user, db)


@router.post("/{booking_id}/confirm", response_model=BookingOut, status_code=200)
async def confirm_booking_route(
    booking_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await confirm_booking(booking_id, current_user, db)


@router.post("/expire-unconfirmed", status_code=200)
async def expire_unconfirmed_route(
    x_cron_secret: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    expected = settings.CRON_SECRET
    if not expected or x_cron_secret != expected:
        raise HTTPException(status_code=403, detail="Cron authorization required")
    return await expire_unconfirmed_bookings(db)


@router.get("", response_model=list[BookingOut])
async def my_bookings_route(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await get_my_bookings(current_user, db)


@router.delete("/{booking_id}", status_code=200)
async def cancel_booking_route(
    booking_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await cancel_booking(booking_id, current_user, db)
