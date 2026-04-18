from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.ride import RatingCreate, RatingOut
from app.services.rating_service import get_user_ratings, submit_rating

router = APIRouter(prefix="/ratings", tags=["ratings"])


@router.post("", response_model=RatingOut, status_code=201)
async def submit_rating_route(
    data: RatingCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await submit_rating(data, current_user, db)


@router.get("/user/{user_id}", response_model=list[RatingOut])
async def user_ratings_route(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await get_user_ratings(user_id, db)
