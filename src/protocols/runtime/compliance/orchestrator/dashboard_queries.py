"""
WQ-UNI-3110 — Read-only projections over ImmutableEventLog for the
`/api/compliance/...` dashboard endpoints (design §6.1).

Pure functions over an event log. No side effects. Engineering owns these
queries; dashboard surface owns the HTTP wrapping in `dashboard/server.py`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from src.protocols.runtime.compliance.orchestrator.decision_context import (
    TenantComplianceConfig,
    load_tenant_config,
)
from src.protocols.runtime.compliance.orchestrator.jurisdiction_registry import (
    jurisdictions_for,
)
from src.protocols.runtime.compliance.orchestrator.orchestration_event import (
    ORCHESTRATION_EVENT_TYPE,
)

log = logging.getLogger(__name__)


def list_tenant_ids(
    *,
    config_dir: Optional[Path] = None,
) -> list[str]:
    """Scan `config_dir/*.json` and return sorted tenant IDs.

    Reads `tenant_id` from each JSON file's contents. Falls back to the
    filename stem (without ``.json``) when the field is missing or the file
    cannot be parsed. Invalid / unreadable files are silently skipped.
    Returns ``[]`` for a missing or empty directory.
    """
    if config_dir is None:
        from src.protocols.runtime.compliance.orchestrator.compliance_orchestrator import (
            DEFAULT_TENANT_CONFIG_DIR,
        )
        config_dir = DEFAULT_TENANT_CONFIG_DIR

    resolved = Path(config_dir)
    if not resolved.is_dir():
        return []

    tenant_ids: list[str] = []
    for p in sorted(resolved.glob("*.json")):
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            log.warning("Skipping unreadable tenant config: %s", p)
            continue
        tid = raw.get("tenant_id")
        if isinstance(tid, str) and tid.strip():
            tenant_ids.append(tid.strip())
        else:
            tenant_ids.append(p.stem)
    return sorted(tenant_ids)


def _orchestration_events_for_tenant(event_log: Any, tenant_id: str) -> list:
    """Return all `compliance_orchestration_decision` events for a tenant."""
    events = event_log.get_events()
    out = []
    for r in events:
        if r.event_type != ORCHESTRATION_EVENT_TYPE:
            continue
        payload = r.payload or {}
        if payload.get("tenant_id") != tenant_id:
            continue
        out.append(r)
    return out


def list_frameworks(
    *,
    event_log: Any,
    tenant_id: str,
    tenant_config: Optional[TenantComplianceConfig] = None,
) -> list[dict]:
    """GET /api/compliance/frameworks?tenant_id=... shape."""
    cfg = tenant_config or load_tenant_config(tenant_id)
    enabled = sorted(cfg.enabled_frameworks)
    events = _orchestration_events_for_tenant(event_log, tenant_id)
    last_eval: dict[str, str] = {}
    for r in events:
        for fid in (r.payload or {}).get("selected_framework_ids", ()):
            # Last-write wins on timestamp ordering (get_events returns
            # timestamp-ordered results).
            last_eval[fid] = r.timestamp
    out: list[dict] = []
    for fid in enabled:
        juris = sorted(jurisdictions_for(fid))
        out.append(
            {
                "framework_id": fid,
                "name": fid,
                "status": "enabled",
                "scope_tier": _scope_tier_for(fid),
                "jurisdiction": ",".join(juris),
                "last_evaluated_at": last_eval.get(fid),
            }
        )
    return out


def list_decisions(
    *,
    event_log: Any,
    tenant_id: str,
    framework_id: Optional[str] = None,
    since: Optional[str] = None,
    limit: int = 50,
) -> list[dict]:
    """GET /api/compliance/decisions?... shape."""
    events = _orchestration_events_for_tenant(event_log, tenant_id)
    if since is not None:
        events = [r for r in events if r.timestamp >= since]
    if framework_id is not None:
        events = [
            r for r in events
            if framework_id in (r.payload or {}).get("selected_framework_ids", ())
        ]
    # Most recent first
    events.sort(key=lambda r: r.timestamp, reverse=True)
    events = events[: max(0, int(limit))]
    return [_event_to_dict(r) for r in events]


def get_decision(
    *,
    event_log: Any,
    decision_id: str,
) -> Optional[dict]:
    """GET /api/compliance/decisions/{decision_id} shape.

    `decision_id` here is the event_id of the orchestration event.
    """
    for r in event_log.get_events():
        if r.event_type != ORCHESTRATION_EVENT_TYPE:
            continue
        if r.event_id == decision_id:
            return _event_to_dict(r)
    return None


def _event_to_dict(record: Any) -> dict:
    return {
        "decision_id": record.event_id,
        "trace_id": record.trace_id,
        "timestamp": record.timestamp,
        "region": record.region,
        "jurisdiction": record.jurisdiction,
        "tenant_id": (record.payload or {}).get("tenant_id"),
        "selected_framework_ids": list(
            (record.payload or {}).get("selected_framework_ids", ())
        ),
        "aggregated": (record.payload or {}).get("aggregated", {}),
        "control_id": (record.payload or {}).get("control_id"),
    }


def _scope_tier_for(framework_id: str) -> str:
    """Heuristic scope tier classification per design §2.2.

    Tier 2 = jurisdiction-derived (GDPR/EU AI Act/UK/etc.)
    Tier 3 = domain-derived (HIPAA/FDA/DORA/NIS2/etc.)
    """
    domain_prefixes = ("hipaa", "fda_", "ftc_", "dora", "nis2", "fedramp",
                       "pci_dss", "soc2", "soc3", "nist", "iso_27001",
                       "onc", "cfr_part2")
    if any(framework_id.startswith(p) for p in domain_prefixes):
        return "domain"
    return "jurisdiction"
