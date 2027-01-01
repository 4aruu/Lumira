"""Spec FR-007: every /api route is either explicitly public or requires an exhibitor token."""

from fastapi.routing import APIRoute, iter_route_contexts

# Since FastAPI 0.137, app.routes is a tree: an included router shows up as one internal node,
# not as its routes. iter_route_contexts() is FastAPI's way to walk every route with its
# effective path and dependencies; never walk app.routes directly here.


def _requires_exhibitor(dependant) -> bool:
    from core.security import require_exhibitor

    return any(
        dep.call is require_exhibitor or _requires_exhibitor(dep) for dep in dependant.dependencies
    )


def _api_routes(app) -> dict[tuple[str, str], bool]:
    table = {}
    for route in iter_route_contexts(app.routes):
        if isinstance(route.original_route, APIRoute) and route.path.startswith("/api"):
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


def test_route_walk_sees_every_documented_operation(app):
    """The walk above must not go blind again: every /api operation in OpenAPI is in it."""
    documented = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/api")
        for method in operations
    }
    table = _api_routes(app)
    assert documented, "OpenAPI lists no /api operations"
    assert sorted(documented - set(table)) == []
    assert any(table.values()), "no protected route found"


def _unclassifiable_api_routes(app) -> list[str]:
    """Routes under /api the table above can't see: mounts, websockets, raw Starlette routes."""
    return sorted(
        route.path
        for route in iter_route_contexts(app.routes)
        if (route.path or "").startswith("/api") and not isinstance(route.original_route, APIRoute)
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
