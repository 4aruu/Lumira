from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture
def settings_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Minimal valid environment with an isolated data dir; yields tmp_path."""
    from core import config  # lazy: keeps collection working before core exists
    from db import engine

    monkeypatch.setenv("SMTP_EMAIL", "test@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "x")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("JWT_SECRET", "t" * 64)
    monkeypatch.setenv("EXHIBITOR_EMAILS", "exhibitor@example.com")
    monkeypatch.setenv("STT_ENABLED", "false")
    config.get_settings.cache_clear()
    engine.get_engine.cache_clear()
    yield tmp_path
    if engine.get_engine.cache_info().currsize:
        engine.get_engine().dispose()  # release the SQLite file before tmp_path cleanup
    engine.get_engine.cache_clear()
    config.get_settings.cache_clear()
