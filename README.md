# Sharikoo Backend — FastAPI + PostgreSQL/PostGIS + Redis

Peer-to-peer carpooling platform API with geospatial ride matching and real-time WebSocket tracking.

---

## Folder Structure

```
sharikoo_backend/
├── app/
│   ├── api/
│   │   ├── router.py               # mounts all sub-routers
│   │   └── routes/
│   │       ├── auth.py             # signup / login / me
│   │       ├── drivers.py          # register driver, add vehicle
│   │       ├── rides.py            # create, search, get, cancel, simulate
│   │       ├── bookings.py         # book, cancel, list
│   │       ├── ratings.py          # submit, list
│   │       └── ws.py               # WebSocket endpoints
│   ├── core/
│   │   ├── config.py               # pydantic-settings
│   │   ├── security.py             # JWT + bcrypt
│   │   └── dependencies.py         # get_db, get_current_user
│   ├── db/
│   │   ├── base.py                 # DeclarativeBase
│   │   ├── session.py              # async engine + session factory
│   │   └── redis_client.py         # aioredis singleton
│   ├── models/
│   │   ├── user.py
│   │   ├── driver.py               # Driver + Vehicle
│   │   ├── ride.py                 # PostGIS geometry columns
│   │   ├── booking.py
│   │   └── rating.py
│   ├── schemas/
│   │   ├── auth.py
│   │   └── ride.py                 # Ride, Booking, Rating, Vehicle schemas
│   ├── services/
│   │   ├── auth_service.py
│   │   ├── driver_service.py
│   │   ├── ride_service.py
│   │   ├── booking_service.py      # Redis seat locking
│   │   ├── matching_service.py     # PostGIS spatial search + detour ratio
│   │   └── rating_service.py
│   ├── websockets/
│   │   ├── location_hub.py         # driver WS + Redis pub/sub fan-out
│   │   └── simulation.py           # polyline route simulator
│   └── main.py                     # FastAPI app + CORS + lifespan
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial.py         # PostGIS extension + all tables
├── scripts/
│   └── init_db.py                  # seed demo data
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Quick Start (Docker — Recommended)

```bash
# 1. clone / unzip the project
cd sharikoo_backend

# 2. copy env file
cp .env.example .env

# 3. start everything (postgres + postgis + redis + api)
docker compose up --build

# 4. seed demo data (in a second terminal)
docker compose exec api python -m scripts.init_db
```

API is live at **http://localhost:8000**
Interactive docs at **http://localhost:8000/docs**

---

## Local Dev (without Docker)

### Prerequisites
- Python 3.12 to 3.14
- PostgreSQL 16 with PostGIS extension
- Redis 7+

### 1. Create database

```sql
-- run as postgres superuser
CREATE USER sharikoo WITH PASSWORD 'sharikoo_pass';
CREATE DATABASE sharikoo_db OWNER sharikoo;
\c sharikoo_db
CREATE EXTENSION postgis;
```

### 2. Setup Python environment

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

If you are using Python 3.14 on Windows, keep the dependency pins from this repository as-is. Older pins of `psycopg2-binary` and `shapely` can fall back to source builds and fail during installation.

### 3. Configure environment

```bash
cp .env.example .env
# edit .env if your DB/Redis credentials differ
```

### 4. Run migrations

```bash
alembic upgrade head
```

### 5. Seed demo data

```bash
python -m scripts.init_db
```

### 6. Start the API

```bash
uvicorn app.main:app --reload --port 8000
```

---

## API Reference

### Auth

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/signup` | Register new user |
| POST | `/api/v1/auth/login` | Login → JWT token |
| GET | `/api/v1/auth/me` | Current user profile |

**Signup**
```bash
curl -X POST http://localhost:8000/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{
    "full_name": "John Doe",
    "email": "john@example.com",
    "phone": "+923001112222",
    "password": "securepass123"
  }'
```

**Login**
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "marcus@sharikoo.com", "password": "password123"}'

# Save the token
TOKEN="eyJ..."
```

---

### Driver Registration

```bash
# 1. Register as driver
curl -X POST http://localhost:8000/api/v1/drivers/register \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"license_number": "PKR-2024-XYZ"}'

# 2. Add vehicle
curl -X POST http://localhost:8000/api/v1/drivers/vehicles \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "make": "Toyota",
    "model": "Corolla",
    "year": 2022,
    "color": "White",
    "plate_number": "LHR-2022-CRL",
    "is_electric": false
  }'
```

---

### Rides

**Create ride**
```bash
curl -X POST http://localhost:8000/api/v1/rides \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "vehicle_id": 1,
    "origin_label": "F-10 Markaz, Islamabad",
    "destination_label": "Blue Area, Islamabad",
    "origin_lat": 33.6938,
    "origin_lon": 73.0479,
    "destination_lat": 33.7215,
    "destination_lon": 73.0623,
    "route_polyline": "a`p~IiizpA}@jBsAhBqBdBsDhBqBpAmAtAqBlCkBjDgBvD",
    "departure_time": "2025-02-01T08:15:00+05:00",
    "total_seats": 3,
    "price_per_seat": 250.0
  }'
```

**Search rides** (geospatial — finds rides within 2 km of pickup/dropoff)
```bash
curl "http://localhost:8000/api/v1/rides/search?\
pickup_lat=33.6920&pickup_lon=73.0460&\
dropoff_lat=33.7200&dropoff_lon=73.0600&\
departure_after=2025-01-01T00:00:00&\
departure_before=2026-12-31T23:59:59&\
seats_needed=1&max_pickup_km=2.0" \
  -H "Authorization: Bearer $TOKEN"
```

**Get ride details**
```bash
curl http://localhost:8000/api/v1/rides/1 \
  -H "Authorization: Bearer $TOKEN"
```

**Cancel ride** (driver only)
```bash
curl -X DELETE http://localhost:8000/api/v1/rides/1 \
  -H "Authorization: Bearer $TOKEN"
```

**Trigger simulation** (moves virtual driver along polyline)
```bash
curl -X POST "http://localhost:8000/api/v1/rides/1/simulate?speed_kmh=40" \
  -H "Authorization: Bearer $TOKEN"
```

---

### Bookings

**Book a seat**
```bash
curl -X POST http://localhost:8000/api/v1/bookings \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "ride_id": 1,
    "seats_booked": 1,
    "pickup_label": "F-10 Gate 2",
    "dropoff_label": "Blue Area Stop 3"
  }'
```

**My bookings**
```bash
curl http://localhost:8000/api/v1/bookings \
  -H "Authorization: Bearer $TOKEN"
```

**Cancel booking**
```bash
curl -X DELETE http://localhost:8000/api/v1/bookings/1 \
  -H "Authorization: Bearer $TOKEN"
```

---

### Ratings

**Submit rating** (booking must be completed)
```bash
curl -X POST http://localhost:8000/api/v1/ratings \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "booking_id": 1,
    "ratee_id": 1,
    "score": 4.5,
    "comment": "Very smooth and punctual!"
  }'
```

**Get user ratings**
```bash
curl http://localhost:8000/api/v1/ratings/user/1 \
  -H "Authorization: Bearer $TOKEN"
```

---

### WebSockets

**Driver — send live location** (use wscat or Postman WS)
```bash
# install wscat: npm install -g wscat
wscat -c "ws://localhost:8000/ws/driver/1?token=$TOKEN"

# then send JSON frames:
{"lat": 33.6940, "lon": 73.0481, "bearing": 45.0, "speed": 35.0}
{"lat": 33.6980, "lon": 73.0510, "bearing": 48.0, "speed": 38.0}
```

**Passenger — receive live location**
```bash
wscat -c "ws://localhost:8000/ws/passenger/1?token=$PASSENGER_TOKEN"
# Receives:
# {"ride_id": 1, "driver_id": 1, "lat": 33.6940, "lon": 73.0481, "bearing": 45.0, "speed": 35.0, "ts": 1700000000}
```

**Full simulation flow** (no real driver needed — for testing):
```bash
# 1. Start the API simulation background task
curl -X POST "http://localhost:8000/api/v1/rides/1/simulate?speed_kmh=40" \
  -H "Authorization: Bearer $TOKEN"

# 2. Connect passenger WS — watch location stream in real time
wscat -c "ws://localhost:8000/ws/passenger/1?token=$PASSENGER_TOKEN"
```

---

## Matching Logic Explained

```
POST /api/v1/rides/search

1. ST_DWithin(ride.origin,  passenger_pickup,  max_pickup_km  * 1000)  → pickup nearby
2. ST_DWithin(ride.dest,    passenger_dropoff, max_dropoff_km * 1000)  → dropoff nearby
3. departure_time BETWEEN departure_after AND departure_before
4. available_seats >= seats_needed
5. status = 'scheduled'

Results include:
  pickup_distance_m   → metres from ride origin to your pickup
  dropoff_distance_m  → metres from ride destination to your dropoff
  detour_ratio        → route_length / straight_line_distance  (1.0 = perfectly direct)

Sorted by: pickup_distance_m + dropoff_distance_m ASC
```

---

## Seat Locking (Race Condition Prevention)

```
1. Redis SET seat_lock:ride:{id} NX EX 120   ← atomic, only one wins
2. Re-read available_seats from DB inside the lock
3. Decrement + insert Booking row
4. Redis DEL seat_lock:ride:{id}             ← always released in finally block
5. If lock not acquired → HTTP 409 "Try again"
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async DB URL for SQLAlchemy |
| `SYNC_DATABASE_URL` | `postgresql://...` | Sync URL for Alembic |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `SECRET_KEY` | — | JWT signing secret (change in prod!) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token TTL (24h) |
| `SEAT_LOCK_TTL_SECONDS` | `120` | Redis seat lock TTL |

---

## Demo Credentials (after seeding)

| Role | Email | Password |
|------|-------|----------|
| Driver | marcus@sharikoo.com | password123 |
| Passenger | sarah@sharikoo.com | password123 |
| Passenger | alex@sharikoo.com | password123 |
