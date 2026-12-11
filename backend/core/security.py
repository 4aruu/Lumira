"""Exhibitor access tokens (HS256 JWT) and the FastAPI dependencies that enforce them."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config import Settings, get_settings

TOKEN_LIFETIME = timedelta(hours=12)
_ALGORITHM = "HS256"

# Every /api route that needs no token. Mirrors the public table in
# specs/001-security-hardening/contracts/http-api.md; tests/test_route_table.py fails if a
# route is in neither this set nor protected by require_exhibitor.
PUBLIC_API_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/health"),
        ("GET", "/api/ready"),
        ("POST", "/api/auth/otp/generate"),
        ("POST", "/api/auth/otp/verify"),
        ("GET", "/api/files/{filename}/exists"),
        ("POST", "/api/chat"),
        ("GET", "/api/suggestions"),
        ("POST", "/api/stt"),
        ("GET", "/api/speak"),
        ("POST", "/api/analytics/session/start"),
        ("POST", "/api/analytics/session/heartbeat"),
    }
)


class AuthError(Exception):
    """Any reason a token is not accepted. Deliberately carries no detail for the client."""


def create_access_token(email: str, settings: Settings) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": email,
        "iat": int(now.timestamp()),
        "exp": int((now + TOKEN_LIFETIME).timestamp()),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=_ALGORITHM)


def verify_access_token(token: str, settings: Settings) -> str:
    """Return the token's email if it is valid and the email is allowlisted right now."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise AuthError from exc
    email = claims["sub"]
    # Re-checked on every request so removing an email (and restarting) revokes its tokens.
    if not isinstance(email, str) or email not in settings.exhibitor_emails:
        raise AuthError
    return email


_bearer = HTTPBearer(auto_error=False)
_Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
_Settings = Annotated[Settings, Depends(get_settings)]


def _not_authenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def optional_exhibitor(credentials: _Credentials, settings: _Settings) -> str | None:
    """The signed-in exhibitor's email, or None for a visitor (missing or invalid token)."""
    if credentials is None:
        return None
    try:
        return verify_access_token(credentials.credentials, settings)
    except AuthError:
        return None


def require_exhibitor(credentials: _Credentials, settings: _Settings) -> str:
    """The signed-in exhibitor's email; 401 with one fixed body for every failure."""
    if credentials is None:
        raise _not_authenticated()
    try:
        return verify_access_token(credentials.credentials, settings)
    except AuthError:
        raise _not_authenticated() from None
