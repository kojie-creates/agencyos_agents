"""Truth state computation for pilot-facing truth labels — WQ-UNI-3512.

Computes per-route truth flags from live system state: org config, SSE health,
scan history, auth session validity. Pure computation — no side effects, no
server imports (avoids circular dependency with dashboard/server.py).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from enum import Enum


class TruthFlag(str, Enum):
    DEMO = "demo"
    LIVE = "live"
    HISTORICAL = "historical"
    NOT_CONNECTED = "not_connected"
    NOT_AUTHORIZED = "not_authorized"
    NOT_SCANNED = "not_scanned"


@dataclass
class RouteTruth:
    route: str
    flags: list[TruthFlag]
    detail: str


@dataclass
class GlobalTruth:
    org_demo_mode: bool
    sse_connected: bool
    auth_valid: bool
    routes: list[RouteTruth]
    computed_at: str


def compute_truth_state(org_id: str, sse_clients: dict) -> GlobalTruth:
    """Compute truth flags for all registered routes from live system state.

    Args:
        org_id: The org to compute truth for.
        sse_clients: Module-level _SSE_CLIENTS dict from dashboard/server.py
            (``dict[str, set[queue.Queue]]`` mapping org_id → client queues).
    """
    from src.protocols.runtime.dashboard_api.page_status import PAGE_STATUS_REGISTRY

    org = _resolve_org(org_id)
    demo_mode = getattr(org, 'demo_mode', False) if org else False
    sse_connected = org_id in sse_clients
    auth_valid = org is not None

    routes: list[RouteTruth] = []
    for entry in PAGE_STATUS_REGISTRY.values():
        flags = _compute_route_flags(entry.route, entry.status.value, demo_mode,
                                     sse_connected, auth_valid, org_id)
        detail = _build_detail(flags, entry.label)
        routes.append(RouteTruth(route=entry.route, flags=flags, detail=detail))

    return GlobalTruth(
        org_demo_mode=demo_mode,
        sse_connected=sse_connected,
        auth_valid=auth_valid,
        routes=routes,
        computed_at=datetime.now(timezone.utc).isoformat(),
    )


def _resolve_org(org_id: str):
    """Resolve org record. Returns None if not found."""
    try:
        from monitor.org import load_orgs
        return load_orgs().get(org_id)
    except Exception:
        return None


def _compute_route_flags(
    route: str,
    page_status: str,
    demo_mode: bool,
    sse_connected: bool,
    auth_valid: bool,
    org_id: str,
) -> list[TruthFlag]:
    """Compute independent truth flags for a single route."""
    flags: list[TruthFlag] = []

    if not auth_valid:
        flags.append(TruthFlag.NOT_AUTHORIZED)
        return flags

    if demo_mode:
        flags.append(TruthFlag.DEMO)
    else:
        if page_status in ("live", "stale", "degraded"):
            flags.append(TruthFlag.LIVE)

    if not sse_connected:
        flags.append(TruthFlag.NOT_CONNECTED)

    if _has_historical_data(route, org_id):
        flags.append(TruthFlag.HISTORICAL)

    if route == "/discovery" and not _has_any_scan(org_id):
        flags.append(TruthFlag.NOT_SCANNED)

    if not flags:
        if demo_mode:
            flags.append(TruthFlag.DEMO)
        else:
            flags.append(TruthFlag.NOT_CONNECTED)

    return flags


def _has_historical_data(route: str, org_id: str) -> bool:
    """Check if historical scan/evidence records exist for the route."""
    try:
        import os
        import json
        store = os.path.join("runtime_state", org_id, "discovery_scans.jsonl")
        if os.path.exists(store):
            return os.path.getsize(store) > 0
    except Exception:
        pass
    return False


def _has_any_scan(org_id: str) -> bool:
    """Check if org has ever run a Discovery scan."""
    return _has_historical_data("/discovery", org_id)


def _build_detail(flags: list[TruthFlag], label: str) -> str:
    """Build human-readable detail string from flags."""
    if TruthFlag.DEMO in flags:
        return f"{label} — demo data (seeded, not live)"
    if TruthFlag.LIVE in flags:
        extras = []
        if TruthFlag.HISTORICAL in flags:
            extras.append("historical records available")
        if TruthFlag.NOT_CONNECTED in flags:
            extras.append("SSE offline")
        base = f"{label} — live data"
        if extras:
            base += "; " + ", ".join(extras)
        return base
    if TruthFlag.NOT_AUTHORIZED in flags:
        return f"{label} — not authorized"
    if TruthFlag.NOT_SCANNED in flags:
        return f"{label} — no scans run yet"
    if TruthFlag.NOT_CONNECTED in flags:
        return f"{label} — not connected"
    return f"{label} — status unknown"


def build_truth_sse_payload(org_id: str, sse_clients: dict) -> str:
    """Build JSON payload string for a truth_state.changed SSE event.

    Callers pass the returned string to ``_broadcast_sse(org_id, payload)``.
    """
    import json
    truth = compute_truth_state(org_id, sse_clients)
    event = {"event": "truth_state.changed", **asdict(truth)}
    return json.dumps(event)
