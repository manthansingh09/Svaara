from __future__ import annotations

import secrets
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

VERSION = "2.1.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SVAARA_", env_file=".env", extra="ignore")

    env: str = "development"                       # development | production
    database_url: str = "sqlite:///./data/svaara.db"
    secret_key: str = ""                           # REQUIRED in production
    access_token_minutes: int = 12 * 60
    cors_origins: str = ""                         # comma-separated; empty = same-origin only
    max_upload_mb: int = 15
    store_audio: bool = False                      # keep raw recordings? (privacy: off by default)
    audio_dir: str = "./data/audio"
    patient_visibility: str = "all"                # all = every doctor sees every patient | assigned
    auto_create_tables: bool = True                # dev convenience; production uses Alembic
    admin_email: str = ""
    admin_password: str = ""
    admin_name: str = "Administrator"
    screening_rate_per_hour: int = 20              # per patient code
    calibration_file: str = "./data/calibration.json"  # written by `svaara calibrate --apply`

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):  # Heroku/Render style
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.secret_key:
        if s.is_production:
            raise RuntimeError("SVAARA_SECRET_KEY must be set in production.")
        s.secret_key = secrets.token_urlsafe(32)  # dev only: tokens reset on restart
    return s
