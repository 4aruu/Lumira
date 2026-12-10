"""Structured JSON logging with a per-request id."""

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_LUMIRA_HANDLER = "_lumira_handler"
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


class JsonFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, msg, request_id, [exc], [extra fields]."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def _hide_query(record: logging.LogRecord) -> bool:
    """Drop "?..." from uvicorn's access lines: /api/speak carries the answer's text there."""
    if isinstance(record.args, tuple) and len(record.args) == 5:
        client, method, path, version, status = record.args
        record.args = (client, method, str(path).partition("?")[0], version, status)
    return True


def configure_logging(level: str, log_dir: Path) -> None:
    """Send root logs to stderr and a rotating file as JSON. Safe to call more than once."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, _LUMIRA_HANDLER, False)]:
        root.removeHandler(handler)
        handler.close()

    formatter = JsonFormatter()
    stream = logging.StreamHandler()
    file = RotatingFileHandler(
        log_dir / "lumira.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    for handler in (stream, file):
        handler.setFormatter(formatter)
        setattr(handler, _LUMIRA_HANDLER, True)
        root.addHandler(handler)
    root.setLevel(level)

    # uvicorn installs its own plain-text handlers with propagate=False; route its server
    # errors and access lines through the JSON handlers instead.
    for name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").addFilter(_hide_query)
