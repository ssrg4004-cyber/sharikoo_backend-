from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.driver import Driver, Vehicle
from app.models.user import User
from app.schemas.ride import DriverCreate, VehicleCreate, VehicleOut


async def register_driver(data: DriverCreate, current_user: User, db: AsyncSession) -> dict:
    existing = await db.execute(select(Driver).where(Driver.user_id == current_user.id))
    if existing.scalars().first():
        raise HTTPException(status_code=400, detail="Driver profile already exists")

    driver = Driver(
        user_id=current_user.id,
        license_number=data.license_number,
    )
    db.add(driver)
    await db.commit()
    await db.refresh(driver)
    return {"id": driver.id, "message": "Driver profile created. Pending verification."}


async def add_vehicle(data: VehicleCreate, current_user: User, db: AsyncSession) -> VehicleOut:
    driver_q = await db.execute(select(Driver).where(Driver.user_id == current_user.id))
    driver: Driver | None = driver_q.scalars().first()
    if not driver:
        raise HTTPException(status_code=403, detail="Register as a driver first")

    vehicle = Vehicle(
        driver_id=driver.id,
        make=data.make,
        model=data.model,
        year=data.year,
        color=data.color,
        plate_number=data.plate_number,
        is_electric=data.is_electric,
    )
    db.add(vehicle)
    await db.commit()
    await db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


async def list_vehicles(current_user: User, db: AsyncSession) -> list[VehicleOut]:
    driver_q = await db.execute(select(Driver).where(Driver.user_id == current_user.id))
    driver: Driver | None = driver_q.scalars().first()
    if not driver:
        raise HTTPException(status_code=403, detail="Not a driver")

    result = await db.execute(select(Vehicle).where(Vehicle.driver_id == driver.id))
    return [VehicleOut.model_validate(v) for v in result.scalars().all()]
