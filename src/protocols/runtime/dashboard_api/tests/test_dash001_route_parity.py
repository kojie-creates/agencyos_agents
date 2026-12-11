"""WQ-DASH-001 regression: the :8000 FastAPI router is the SOLE backend for
/api/v1/dashboard/* and must serve every path the frontend calls.

After removing the duplicate stdlib handlers from dashboard/server.py (:7070),
the frontend depends entirely on this router. If a future change drops one of
these routes, dashboard panels silently break. This test locks the contract:
the router's served paths must be a superset of the frontend-called set
(source of truth: dashboard/src/lib/dashboard-api.ts).
"""
from __future__ import annotations

from src.protocols.runtime.dashboard_api.router import router

# Paths the frontend calls (dashboard-api.ts), with {param} for path variables.
# These are the routes the former :7070 stdlib server also served (parity set),
# plus governance-intelligence which only the FastAPI router provides.
FRONTEND_DASHBOARD_PATHS = {
    ("GET", "/api/v1/dashboard/overview"),
    ("GET", "/api/v1/dashboard/coverage"),
    ("GET", "/api/v1/dashboard/coverage/{framework_id}"),
    ("GET", "/api/v1/dashboard/gaps"),
    ("GET", "/api/v1/dashboard/alerts"),
    ("GET", "/api/v1/dashboard/evidence-summary"),
    ("GET", "/api/v1/dashboard/risk/overview"),
    ("GET", "/api/v1/dashboard/risk/drift-alerts"),
    ("GET", "/api/v1/dashboard/risk/regulatory-changes"),
    ("GET", "/api/v1/dashboard/risk/{framework_id}"),
    ("GET", "/api/v1/dashboard/governance-intelligence"),
    ("POST", "/api/v1/dashboard/governance-intelligence/proposals/{proposal_id}/approve"),
    ("POST", "/api/v1/dashboard/governance-intelligence/proposals/{proposal_id}/reject"),
}


def _served() -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for route in router.routes:
        for method in getattr(route, "methods", set()) or set():
            if method in {"GET", "POST", "PUT", "DELETE", "PATCH"}:
                out.add((method, route.path))
    return out


def test_router_serves_all_frontend_dashboard_paths():
    served = _served()
    missing = FRONTEND_DASHBOARD_PATHS - served
    assert not missing, f"router missing frontend-called dashboard routes: {sorted(missing)}"


def test_router_prefix_is_dashboard():
    # Every route on this router lives under /api/v1/dashboard — confirms it owns
    # exactly the namespace removed from the :7070 server.
    for route in router.routes:
        assert route.path.startswith("/api/v1/dashboard"), route.path
