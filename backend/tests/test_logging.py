import json
import logging
import re
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _record(msg: str, **extra: object) -> logging.LogRecord:
    logger = logging.getLogger("test")
    return logger.makeRecord("test", logging.INFO, __file__, 1, msg, None, None, extra=extra)


def test_formatter_emits_json_with_request_id():
    from core.logging import JsonFormatter, request_id_var

    token = request_id_var.set("abc")
    try:
        parsed = json.loads(JsonFormatter().format(_record("hello")))
    finally:
        request_id_var.reset(token)
    assert parsed["request_id"] == "abc"
    assert parsed["msg"] == "hello"
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "test"
    assert parsed["ts"].endswith("+00:00")


def test_formatter_includes_extra_fields():
    from core.logging import JsonFormatter

    parsed = json.loads(JsonFormatter().format(_record("x", fields={"mode": "normal"})))
    assert parsed["mode"] == "normal"
    assert parsed["request_id"] == "-"


def test_formatter_includes_exception():
    from core.logging import JsonFormatter

    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.getLogger("test").makeRecord(
            "test", logging.ERROR, __file__, 1, "failed", None, __import__("sys").exc_info()
        )
    parsed = json.loads(JsonFormatter().format(record))
    assert "ValueError: boom" in parsed["exc"]


def test_configure_logging_idempotent(tmp_path, restore_root_logger):
    from core.logging import configure_logging

    before = len(logging.getLogger().handlers)  # pytest installs its own capture handlers
    configure_logging("INFO", tmp_path)
    configure_logging("INFO", tmp_path)
    assert len(logging.getLogger().handlers) - before == 2
    logging.getLogger("t").info("written")
    for handler in logging.getLogger().handlers:
        handler.flush()
    line = (tmp_path / "lumira.log").read_text("utf-8").strip().splitlines()[-1]
    assert json.loads(line)["msg"] == "written"


def _app() -> FastAPI:
    from core.logging import request_id_var
    from core.middleware import RequestIdMiddleware

    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/rid")
    def rid() -> dict[str, str]:
        return {"rid": request_id_var.get()}

    return app


def test_valid_request_id_echoed():
    response = TestClient(_app()).get("/rid", headers={"X-Request-ID": "req-123"})
    assert response.headers["X-Request-ID"] == "req-123"


@pytest.mark.parametrize("bad", ["bad\nid", "a" * 10_000, "has space", ""])
def test_invalid_request_id_replaced(bad):
    response = TestClient(_app()).get("/rid", headers={"X-Request-ID": bad})
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_missing_request_id_generated():
    response = TestClient(_app()).get("/rid")
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_request_id_visible_inside_handler():
    response = TestClient(_app()).get("/rid")
    assert response.json()["rid"] == response.headers["X-Request-ID"]


def _crashing_app() -> FastAPI:
    from core.middleware import RequestIdMiddleware

    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    return app


def test_unhandled_exception_returns_500_with_request_id():
    response = TestClient(_crashing_app()).get("/boom", headers={"X-Request-ID": "crash-1"})
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "crash-1"
    assert response.json() == {"detail": "Internal Server Error"}
    assert "kaboom" not in response.text


def test_unhandled_exception_logged_with_request_id(caplog):
    from core.logging import JsonFormatter

    caplog.set_level(logging.ERROR)
    caplog.handler.setFormatter(JsonFormatter())
    TestClient(_crashing_app()).get("/boom", headers={"X-Request-ID": "crash-2"})
    lines = [json.loads(line) for line in caplog.text.splitlines() if line.startswith("{")]
    crash = [line for line in lines if "kaboom" in line.get("exc", "")]
    assert crash and crash[0]["request_id"] == "crash-2"


@pytest.fixture
def restore_uvicorn_loggers() -> Iterator[None]:
    names = ("uvicorn", "uvicorn.error", "uvicorn.access")
    saved = {n: (logging.getLogger(n).handlers[:], logging.getLogger(n).propagate) for n in names}
    yield
    for name, (handlers, propagate) in saved.items():
        logging.getLogger(name).handlers[:] = handlers
        logging.getLogger(name).propagate = propagate


def test_configure_logging_routes_uvicorn_loggers_to_root(
    tmp_path, restore_root_logger, restore_uvicorn_loggers
):
    from core.logging import configure_logging

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).handlers[:] = [logging.StreamHandler()]
        logging.getLogger(name).propagate = False
    configure_logging("INFO", tmp_path)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        assert logging.getLogger(name).handlers == []
        assert logging.getLogger(name).propagate is True


def test_access_log_leaves_out_what_was_asked_for(
    tmp_path, restore_root_logger, restore_uvicorn_loggers
):
    """/api/speak carries the answer in its address, which must not end up in the log."""
    from core.logging import configure_logging

    configure_logging("INFO", tmp_path)
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", "/api/speak?text=my+secret", "1.1", 200
    )
    logged = (tmp_path / "lumira.log").read_text("utf-8")
    assert "GET /api/speak HTTP/1.1" in logged
    assert "secret" not in logged
