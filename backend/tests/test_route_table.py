"""Spec FR-007: every /api route is either explicitly public or requires an exhibitor token."""

from fastapi.routing import APIRoute


def _requires_exhibitor(dependant) -> bool:
    from core.security import require_exhibitor

    return any(
        dep.call is require_exhibitor or _requires_exhibitor(dep) for dep in dependant.dependencies
    )


def _api_routes(app) -> dict[tuple[str, str], bool]:
    table = {}
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api"):
            for method in route.methods:
                table[(method, route.path)] = _requires_exhibitor(route.dependant)
    return table


def test_every_api_route_is_public_or_protected(app):
    from core.security import PUBLIC_API_ROUTES

    table = _api_routes(app)
    unclassified = sorted(
        k for k, protected in table.items() if k not in PUBLIC_API_ROUTES and not protected
    )
    both = sorted(k for k, protected in table.items() if k in PUBLIC_API_ROUTES and protected)
    assert unclassified == [], f"neither public nor protected: {unclassified}"
    assert both == [], f"listed as public but protected: {both}"


def test_public_routes_all_exist(app):
    from core.security import PUBLIC_API_ROUTES

    missing = sorted(PUBLIC_API_ROUTES - set(_api_routes(app)))
    assert missing == []


def _unclassifiable_api_routes(app) -> list[str]:
    """Routes under /api the table above can't see: mounts, websockets, raw Starlette routes."""
    return sorted(
        route.path
        for route in app.routes
        if getattr(route, "path", "").startswith("/api") and not isinstance(route, APIRoute)
    )


def test_every_api_path_is_an_api_route(app):
    assert _unclassifiable_api_routes(app) == []


def test_guard_catches_a_websocket_or_mount_under_api(app):
    from starlette.staticfiles import StaticFiles

    @app.websocket("/api/live")
    async def live(websocket):  # pragma: no cover - never connected
        await websocket.close()

    app.mount("/api/raw", StaticFiles(directory="."))
    assert _unclassifiable_api_routes(app) == ["/api/live", "/api/raw"]
