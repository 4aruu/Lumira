"""Every protected route in contracts/http-api.md refuses anything but a valid exhibitor token.

All requests run under conftest's autouse `isolated_storage`, and the signed-in inputs are
chosen so no handler changes anything: uploads carry no file, file actions name a file that
isn't in the temp Dataset folder, and analytics reads and clears hit the temp database.
"""

from datetime import timedelta

import pytest

ABSENT = "absent-project.pdf"

PROTECTED = [
    ("GET", "/api/files", 200),
    ("POST", "/api/upload", 422),
    ("POST", "/api/convert", 422),
    ("DELETE", f"/api/files/{ABSENT}", 404),
    ("POST", f"/api/files/{ABSENT}/toggle-qr", 404),
    ("POST", f"/api/files/{ABSENT}/destroy-qr", 404),
    ("POST", f"/api/files/{ABSENT}/regenerate-qr", 404),
    ("GET", "/api/analytics", 200),
    ("GET", f"/api/analytics/{ABSENT}", 200),
    ("DELETE", "/api/analytics/clear", 200),
]
IDS = [f"{method} {path}" for method, path, _ in PROTECTED]
UNAUTHENTICATED = {"detail": "Not authenticated"}


def _bad_headers(kind, make_token):
    if kind == "missing":
        return {}
    if kind == "malformed":
        return {"Authorization": "Bearer not.a.jwt"}
    if kind == "wrong-scheme":
        return {"Authorization": f"Basic {make_token('exhibitor@example.com')}"}
    if kind == "bad-signature":
        return {"Authorization": f"Bearer {make_token('exhibitor@example.com', secret='w' * 64)}"}
    if kind == "expired":
        token = make_token("exhibitor@example.com", exp_delta=timedelta(seconds=-1))
        return {"Authorization": f"Bearer {token}"}
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind", ["missing", "malformed", "wrong-scheme", "bad-signature", "expired"]
)
@pytest.mark.parametrize(("method", "path", "_ok"), PROTECTED, ids=IDS)
def test_refused_without_valid_token(client, make_token, kind, method, path, _ok):
    response = client.request(method, path, headers=_bad_headers(kind, make_token))
    assert response.status_code == 401
    assert response.json() == UNAUTHENTICATED
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(("method", "path", "_ok"), PROTECTED, ids=IDS)
def test_refused_after_email_removed_from_allowlist(
    client, auth_headers, monkeypatch, method, path, _ok
):
    from core.config import get_settings

    headers = auth_headers()
    monkeypatch.setenv("EXHIBITOR_EMAILS", "someone-else@example.com")
    get_settings.cache_clear()
    response = client.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.json() == UNAUTHENTICATED


@pytest.mark.parametrize(("method", "path", "ok"), PROTECTED, ids=IDS)
def test_allowed_with_valid_token(client, auth_headers, method, path, ok):
    response = client.request(method, path, headers=auth_headers())
    assert response.status_code == ok
