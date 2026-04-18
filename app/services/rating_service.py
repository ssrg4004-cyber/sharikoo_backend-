from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking, BookingStatus
from app.models.driver import Driver
from app.models.rating import Rating
from app.models.user import User
from app.schemas.ride import RatingCreate, RatingOut


async def submit_rating(data: RatingCreate, current_user: User, db: AsyncSession) -> RatingOut:
    # booking must exist and belong to rater
    booking_q = await db.execute(select(Booking).where(Booking.id == data.booking_id))
    booking: Booking | None = booking_q.scalars().first()

    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.passenger_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.status != BookingStatus.completed:
        raise HTTPException(status_code=400, detail="Can only rate completed rides")

    # prevent double-rating
    dup = await db.execute(
        select(Rating).where(
            Rating.booking_id == data.booking_id,
            Rating.rater_id == current_user.id,
        )
    )
    if dup.scalars().first():
        raise HTTPException(status_code=400, detail="Already rated this booking")

    rating = Rating(
        booking_id=data.booking_id,
        rater_id=current_user.id,
        ratee_id=data.ratee_id,
        score=data.score,
        comment=data.comment,
    )
    db.add(rating)
    await db.flush()

    # recompute ratee average and update driver profile if ratee is a driver
    avg_q = await db.execute(
        select(func.avg(Rating.score)).where(Rating.ratee_id == data.ratee_id)
    )
    new_avg = float(avg_q.scalar() or 5.0)

    driver_q = await db.execute(select(Driver).where(Driver.user_id == data.ratee_id))
    driver: Driver | None = driver_q.scalars().first()
    if driver:
        driver.avg_rating = round(new_avg, 2)

    await db.commit()
    await db.refresh(rating)
    return RatingOut.model_validate(rating)


async def get_user_ratings(user_id: int, db: AsyncSession) -> list[RatingOut]:
    result = await db.execute(
        select(Rating)
        .where(Rating.ratee_id == user_id)
        .order_by(Rating.created_at.desc())
    )
    return [RatingOut.model_validate(r) for r in result.scalars().all()]
