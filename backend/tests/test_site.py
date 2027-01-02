"""GET /api/site: the address the dashboard puts in visitors' QR codes."""

from core.config import get_settings


def test_the_visitor_address_is_for_exhibitors_only(client):
    assert client.get("/api/site").status_code == 401


def test_no_visitor_address_by_default(client, auth_headers):
    response = client.get("/api/site", headers=auth_headers())
    assert response.status_code == 200
    assert response.json() == {"visitor_url": None}


def test_the_visitor_address_comes_from_public_url(client, auth_headers, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://lumira.example.com/")
    get_settings.cache_clear()
    response = client.get("/api/site", headers=auth_headers())
    assert response.json() == {"visitor_url": "https://lumira.example.com"}
