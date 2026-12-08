"""Validated application settings, read from environment variables and backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class StorageSettings(BaseSettings):
    """Only where runtime data lives. Enough for migrations, which need no credentials."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    data_dir: Path = Field(default=BACKEND_DIR / "data")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "lumira.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


class Settings(StorageSettings):
    # Default matches the pre-PR-1 behaviour of main.py so existing .env files keep working.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://localhost:8000"]
    )
    smtp_email: str = Field(min_length=1)
    smtp_password: SecretStr = Field(min_length=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        parts = value.split(",") if isinstance(value, str) else value
        if not isinstance(parts, list):
            raise ValueError("must be a comma-separated list of origins")
        origins = [str(part).strip() for part in parts if str(part).strip()]
        if not origins:
            raise ValueError("must list at least one origin")
        for origin in origins:
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"origin {origin!r} must start with http:// or https://")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


def ensure_data_dirs(settings: StorageSettings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.log_dir.mkdir(parents=True, exist_ok=True)
