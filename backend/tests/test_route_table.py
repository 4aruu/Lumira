"""Spec FR-007: every /api route is either explicitly public or requires an exhibitor token."""

import pytest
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


@pytest.mark.xfail(strict=True, reason="protected in US1")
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
