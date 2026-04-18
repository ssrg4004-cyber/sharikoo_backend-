from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.db.redis_client import close_redis, get_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    await get_redis()
    yield
    # shutdown
    await close_redis()


app = FastAPI(
    title="Sharikoo Carpooling API",
    description="Peer-to-peer carpooling platform with geospatial ride matching and real-time tracking.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok"}
