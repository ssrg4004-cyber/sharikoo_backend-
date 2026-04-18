from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://sharikoo:sharikoo_pass@localhost:5432/sharikoo_db"
    SYNC_DATABASE_URL: str = "postgresql://sharikoo:sharikoo_pass@localhost:5432/sharikoo_db"
    REDIS_URL: str = "redis://localhost:6379/0"
    SECRET_KEY: str = "change-me-in-production-at-least-32-chars!!"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    SEAT_LOCK_TTL_SECONDS: int = 120
    CRON_SECRET: str | None = None

    class Config:
        env_file = ".env"


settings = Settings()
