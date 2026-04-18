from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.ride import DriverCreate, VehicleCreate, VehicleOut
from app.services.driver_service import add_vehicle, list_vehicles, register_driver

router = APIRouter(prefix="/drivers", tags=["drivers"])


@router.post("/register", status_code=201)
async def register_driver_route(
    data: DriverCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await register_driver(data, current_user, db)


@router.post("/vehicles", response_model=VehicleOut, status_code=201)
async def add_vehicle_route(
    data: VehicleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await add_vehicle(data, current_user, db)


@router.get("/vehicles", response_model=list[VehicleOut])
async def list_vehicles_route(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await list_vehicles(current_user, db)
