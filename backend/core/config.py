"""Validated application settings, read from environment variables and backend/.env."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from limits import parse_many
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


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
    # Validation errors never echo raw input, so a rejected secret can't reach a log or console.
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", extra="ignore", hide_input_in_errors=True
    )

    # Default matches the pre-PR-1 behaviour of main.py so existing .env files keep working.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://localhost:8000"]
    )
    smtp_email: str = Field(min_length=1)
    smtp_password: SecretStr = Field(min_length=1)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # --- Security (PR 2, data-model.md Settings table) ---
    jwt_secret: SecretStr = Field(min_length=32)
    exhibitor_emails: Annotated[frozenset[str], NoDecode]
    max_upload_mb: int = Field(default=50, ge=1, le=200)
    stt_enabled: bool = True

    rate_limit_chat_session: str = "10/minute"
    rate_limit_chat_ip: str = "120/minute"
    rate_limit_stt_session: str = "10/minute"
    rate_limit_stt_ip: str = "120/minute"
    rate_limit_speak_session: str = "60/minute"
    rate_limit_speak_ip: str = "600/minute"
    rate_limit_visit_session: str = "10/minute"
    rate_limit_visit_ip: str = "300/minute"
    rate_limit_exists_ip: str = "60/minute"
    rate_limit_otp_generate_ip: str = "10/hour"
    rate_limit_otp_verify_ip: str = "30/10minutes"

    # --- RAG agent (specs/004-rag-agent, research R7, R8, R13) ---
    # Answers the model writes at the same time. Ollama is started with as many slots.
    rag_parallel: int = Field(default=4, ge=1, le=8)
    # Visitors who may wait for a free slot; anyone after them gets the busy line at once.
    rag_max_waiting: int = Field(default=8, ge=0, le=100)
    # The relevance gate: below this, Lumira redirects without asking the model.
    # 0.0 lets everything through until the stress set calibrates it (task T030).
    rag_relevance_min: float = Field(default=0.0, ge=0.0, le=1.0)
    # The optional cross-encoder reranker; kept only if it measurably helps (task T026).
    rag_reranker: Literal["off", "on"] = "off"

    @field_validator("exhibitor_emails", mode="before")
    @classmethod
    def _parse_exhibitor_emails(cls, value: object) -> frozenset[str]:
        parts = value.split(",") if isinstance(value, str) else value
        if not isinstance(parts, list | set | frozenset | tuple):
            raise ValueError("must be a comma-separated list of emails")
        emails = frozenset(str(p).strip().lower() for p in parts if str(p).strip())
        if not emails:
            raise ValueError("must list at least one email")
        for email in emails:
            if not EMAIL_PATTERN.fullmatch(email):
                raise ValueError(f"{email!r} is not a valid email")
        return emails

    @field_validator(
        "rate_limit_chat_session",
        "rate_limit_chat_ip",
        "rate_limit_stt_session",
        "rate_limit_stt_ip",
        "rate_limit_speak_session",
        "rate_limit_speak_ip",
        "rate_limit_visit_session",
        "rate_limit_visit_ip",
        "rate_limit_exists_ip",
        "rate_limit_otp_generate_ip",
        "rate_limit_otp_verify_ip",
    )
    @classmethod
    def _check_rate_limit(cls, value: str) -> str:
        try:
            parse_many(value)
        except ValueError as exc:
            raise ValueError(f"{value!r} is not a valid rate limit, e.g. '10/minute'") from exc
        return value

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
