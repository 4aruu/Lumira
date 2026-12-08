"""Per-session and per-IP request limits for the public routes (research R5).

Each public route stacks a session limit (key: X-Session-ID) and an IP limit. A missing or
malformed session header skips the session limit; the IP limit always applies. Limit strings
come from Settings.rate_limit_* at request time.
"""

import re
from collections.abc import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from core.config import get_settings

SESSION_HEADER = "X-Session-ID"
SESSION_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
TOO_MANY = "Too many requests. Please wait a moment and try again."


def ip_key(request: Request) -> str:
    # uvicorn rewrites client.host from X-Forwarded-For only for trusted proxies (127.0.0.1).
    return request.client.host if request.client else "unknown"


def session_key(request: Request) -> str:
    return "s:" + request.headers.get(SESSION_HEADER, "")


def no_valid_session(request: Request) -> bool:
    """exempt_when for session limits: no usable session id, so only the IP limit applies."""
    return not SESSION_ID_PATTERN.fullmatch(request.headers.get(SESSION_HEADER, ""))


def setting(name: str) -> Callable[[], str]:
    """A limit provider that reads Settings.<name> on every request."""
    return lambda: getattr(get_settings(), name)


# Every option is explicit so a stray RATELIMIT_* entry in a .env can't change behaviour.
limiter = Limiter(
    key_func=ip_key,
    key_style="endpoint",
    headers_enabled=False,
    storage_uri="memory://",
    strategy="fixed-window",
)


def session_limit(name: str):
    return limiter.limit(setting(name), key_func=session_key, exempt_when=no_valid_session)


def ip_limit(name: str):
    return limiter.limit(setting(name), key_func=ip_key)


def rate_limit_exceeded_handler(request: Request, exc: Exception) -> JSONResponse:
    retry_after = 60
    if isinstance(exc, RateLimitExceeded) and getattr(exc, "limit", None) is not None:
        retry_after = int(exc.limit.limit.get_expiry())
    return JSONResponse(
        status_code=429, content={"detail": TOO_MANY}, headers={"Retry-After": str(retry_after)}
    )
