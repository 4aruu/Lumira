"""Readiness checks reported by GET /api/ready."""

import logging
from collections.abc import Callable

from sqlalchemy import inspect, text

from db.engine import get_engine

logger = logging.getLogger(__name__)

CheckFn = Callable[[], None]  # raises on failure


class ReadinessRegistry:
    def __init__(self) -> None:
        self._checks: dict[str, CheckFn] = {}

    def register(self, name: str, fn: CheckFn) -> None:
        self._checks[name] = fn

    def run(self) -> dict[str, dict]:
        results: dict[str, dict] = {}
        for name, fn in self._checks.items():
            try:
                fn()
            except Exception as exc:  # a failing check must never crash the endpoint
                # Full detail goes to the log only; /api/ready is public, so it gets the type.
                logger.warning(
                    "readiness check failed", exc_info=True, extra={"fields": {"check": name}}
                )
                results[name] = {"ok": False, "error": type(exc).__name__}
            else:
                results[name] = {"ok": True}
        return results


registry = ReadinessRegistry()


def get_registry() -> ReadinessRegistry:
    return registry


def database_check() -> None:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))
        if not inspect(conn).has_table("alembic_version"):
            raise RuntimeError("database is not migrated; run `alembic upgrade head`")
