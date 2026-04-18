#!/usr/bin/env python3
"""
scripts/init_db.py
Run once after migrations to seed demo data.

Usage:
    python -m scripts.init_db
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.security import hash_password
from app.models.booking import Booking, BookingStatus
from app.models.driver import Driver, Vehicle
from app.models.ride import Ride, RideStatus
from app.models.user import User

# PostGIS point helper
from geoalchemy2.shape import from_shape
from shapely.geometry import Point, LineString
import polyline as polyline_lib

engine = create_async_engine(settings.DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def wkb_point(lon: float, lat: float):
    return from_shape(Point(lon, lat), srid=4326)


def wkb_line(coords: list[tuple[float, float]]):
    """coords = [(lon, lat), ...]"""
    return from_shape(LineString(coords), srid=4326)


async def seed():
    async with AsyncSessionLocal() as db:

        # ── Users ────────────────────────────────────────────────────────────
        driver_user = User(
            full_name="Marcus Thorne",
            email="marcus@sharikoo.com",
            phone="+923001234567",
            hashed_password=hash_password("password123"),
            is_active=True,
            is_verified=True,
        )
        passenger1 = User(
            full_name="Sarah Johnson",
            email="sarah@sharikoo.com",
            phone="+923009876543",
            hashed_password=hash_password("password123"),
            is_active=True,
            is_verified=True,
        )
        passenger2 = User(
            full_name="Alex Sterling",
            email="alex@sharikoo.com",
            phone="+923005551234",
            hashed_password=hash_password("password123"),
            is_active=True,
            is_verified=True,
        )

        db.add_all([driver_user, passenger1, passenger2])
        await db.flush()

        # ── Driver Profile ────────────────────────────────────────────────────
        driver = Driver(
            user_id=driver_user.id,
            license_number="PKR-2024-00123",
            is_verified=True,
            avg_rating=4.9,
            total_rides=128,
        )
        db.add(driver)
        await db.flush()

        # ── Vehicle ───────────────────────────────────────────────────────────
        vehicle = Vehicle(
            driver_id=driver.id,
            make="Tesla",
            model="Model 3",
            year=2023,
            color="Midnight Silver",
            plate_number="ISB-2024-TM3",
            is_electric=True,
        )
        db.add(vehicle)
        await db.flush()

        # ── Rides ─────────────────────────────────────────────────────────────
        # Islamabad: F-10 Markaz → Blue Area
        # rough polyline for demo (Google-encoded)
        demo_polyline = "a`p~IiizpA}@jBsAhBqBdBsDhBqBpAmAtAqBlCkBjDgBvD"

        departure_1 = datetime.now(timezone.utc) + timedelta(hours=1)
        ride1 = Ride(
            driver_id=driver.id,
            vehicle_id=vehicle.id,
            origin_label="F-10 Markaz, Islamabad",
            destination_label="Blue Area, Islamabad",
            origin_point=wkb_point(73.0479, 33.6938),       # F-10 Markaz
            destination_point=wkb_point(73.0623, 33.7215),  # Blue Area
            route_polyline=demo_polyline,
            route_geometry=wkb_line([
                (73.0479, 33.6938),
                (73.0520, 33.7000),
                (73.0560, 33.7100),
                (73.0600, 33.7180),
                (73.0623, 33.7215),
            ]),
            departure_time=departure_1,
            estimated_arrival=departure_1 + timedelta(minutes=35),
            total_seats=4,
            available_seats=3,
            price_per_seat=250.0,
            status=RideStatus.scheduled,
        )

        departure_2 = datetime.now(timezone.utc) + timedelta(hours=3)
        ride2 = Ride(
            driver_id=driver.id,
            vehicle_id=vehicle.id,
            origin_label="G-11 Markaz, Islamabad",
            destination_label="Centaurus Mall, Islamabad",
            origin_point=wkb_point(73.0235, 33.6844),
            destination_point=wkb_point(73.0607, 33.7089),
            route_polyline=None,
            route_geometry=None,
            departure_time=departure_2,
            estimated_arrival=departure_2 + timedelta(minutes=40),
            total_seats=3,
            available_seats=3,
            price_per_seat=200.0,
            status=RideStatus.scheduled,
        )

        db.add_all([ride1, ride2])
        await db.flush()

        # ── Booking ───────────────────────────────────────────────────────────
        booking = Booking(
            ride_id=ride1.id,
            passenger_id=passenger1.id,
            seats_booked=1,
            total_price=250.0,
            pickup_label="F-10 Markaz Main Gate",
            dropoff_label="Blue Area Jinnah Ave",
            status=BookingStatus.confirmed,
        )
        db.add(booking)

        ride1.available_seats -= 1

        await db.commit()

        print("✅  Seed complete.")
        print(f"    Driver user  : marcus@sharikoo.com  / password123")
        print(f"    Passenger 1  : sarah@sharikoo.com   / password123")
        print(f"    Passenger 2  : alex@sharikoo.com    / password123")
        print(f"    Ride IDs     : {ride1.id}, {ride2.id}")
        print(f"    Booking ID   : {booking.id}")


if __name__ == "__main__":
    asyncio.run(seed())
