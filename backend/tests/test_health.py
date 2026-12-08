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
    assert body["checks"]["x"] == {"ok": False, "error": "db locked"}
    assert body["checks"]["ok"] == {"ok": True}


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
