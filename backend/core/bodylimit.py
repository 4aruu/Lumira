"""ASGI middleware that refuses oversized request bodies before anything parses them.

Starlette sets no overall cap on a request body, so without this a multi-GB upload would
be received in full before a handler could look at its size (research R7).
"""

import json

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MB = 1024 * 1024
DEFAULT_LIMIT = 1 * MB
STT_LIMIT = 11 * MB  # 10 MB of audio + 1 MB multipart overhead
UPLOAD_PATHS = frozenset({"/api/upload", "/api/convert"})
TOO_LARGE = "Request too large"
_BODY = json.dumps({"detail": TOO_LARGE}).encode()


class BodyLimitMiddleware:
    """Per-path body limits (contracts/http-api.md, "Body size limits")."""

    def __init__(self, app: ASGIApp, max_upload_mb: int) -> None:
        self.app = app
        self.upload_limit = (max_upload_mb + 1) * MB  # + multipart overhead

    def limit_for(self, path: str) -> int:
        if path in UPLOAD_PATHS:
            return self.upload_limit
        if path == "/api/stt":
            return STT_LIMIT
        return DEFAULT_LIMIT

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self.limit_for(scope["path"])
        declared = _content_length(scope)
        if declared is not None and declared > limit:
            await _reject(send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # FastAPI re-raises HTTPException while reading the body, so the
                    # app's exception handling turns this into the contract's 413.
                    raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, limited_receive, send)


def _content_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", []):
        if name.lower() == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None  # malformed: the byte count in limited_receive still applies
    return None


async def _reject(send: Send) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(_BODY)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": _BODY})
