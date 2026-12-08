from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]


def _client(registry) -> TestClient:
    from core.readiness import get_registry
    from routes.health import router

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_registry] = lambda: registry
    return TestClient(app)


def _failing() -> None:
    raise RuntimeError("db locked")


def test_health_unchanged():
    from core.readiness import ReadinessRegistry

    response = _client(ReadinessRegistry()).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "Lumira Backend Online"}


def test_ready_all_ok():
    from core.readiness import ReadinessRegistry

    registry = ReadinessRegistry()
    registry.register("x", lambda: None)
    response = _client(registry).get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"ready": True, "checks": {"x": {"ok": True}}}


def test_ready_check_exception_reports_503():
    from core.readiness import ReadinessRegistry

    registry = ReadinessRegistry()
    registry.register("ok", lambda: None)
    registry.register("x", _failing)
    response = _client(registry).get("/api/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["ready"] is False
    assert body["checks"]["x"] == {"ok": False, "error": "RuntimeError"}
    assert body["checks"]["ok"] == {"ok": True}
    assert "db locked" not in response.text  # internal detail stays out of the public response


def test_ready_check_failure_logged_with_detail(caplog):
    from core.readiness import ReadinessRegistry

    registry = ReadinessRegistry()
    registry.register("x", _failing)
    registry.run()
    record = next(r for r in caplog.records if r.name == "core.readiness")
    assert record.exc_info is not None
    assert "db locked" in str(record.exc_info[1])
    assert record.fields == {"check": "x"}


def test_database_check_passes_after_migration(settings_env):
    from alembic import command
    from alembic.config import Config

    from core.readiness import database_check

    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    database_check()


def test_database_check_fails_without_migration(settings_env):
    from core.config import ensure_data_dirs, get_settings
    from core.readiness import database_check

    ensure_data_dirs(get_settings())
    with pytest.raises(RuntimeError, match="alembic upgrade head"):
        database_check()


def test_migrations_need_only_data_dir(settings_env, monkeypatch):
    from alembic import command
    from alembic.config import Config

    from core import config

    def _no_full_settings():
        raise AssertionError("migrations must not require SMTP settings")

    monkeypatch.delenv("SMTP_EMAIL")
    monkeypatch.delenv("SMTP_PASSWORD")
    monkeypatch.setattr(config, "get_settings", _no_full_settings)
    monkeypatch.setattr(config, "Settings", _no_full_settings)
    try:
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    finally:
        monkeypatch.undo()  # restore get_settings before settings_env clears its cache
    assert (settings_env / "data" / "lumira.db").exists()
