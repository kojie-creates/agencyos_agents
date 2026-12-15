"""
WQ-UNI-3209 — Shadow agent inventory REST surface.

GET /api/discovery/inventory?tenant_id=<id>
    Latest ReconciliationDiff for the tenant. 404 if no scan has run yet.
GET /api/discovery/scans?tenant_id=<id>&limit=<n>
    Scan-summary list for the tenant (most recent first).

Tenant_id query param is required on both; missing/empty → HTTP 400.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from src.protocols.runtime.discovery.persistence import (
    TenantIsolationError,
    read_latest_diff,
    tenant_dir,
)

router = APIRouter()


def _runtime_state_root() -> Path:
    """Resolve the runtime_state directory for read access.

    Allows tests to patch via monkeypatch on ``runtime_state_root``.
    """
    return Path.cwd() / "runtime_state"


@router.get("/api/discovery/inventory")
def get_inventory(
    tenant_id: str = Query(default=""),
):
    """Return the most-recent ReconciliationDiff for ``tenant_id``."""
    if not tenant_id.strip():
        raise HTTPException(status_code=400, detail="tenant_id is required")
    try:
        diff = read_latest_diff(tenant_id, root=_runtime_state_root())
    except TenantIsolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if diff is None:
        raise HTTPException(
            status_code=404,
            detail=f"no discovery scan recorded for tenant {tenant_id!r}",
        )
    return diff.to_dict()


@router.get("/api/discovery/scans")
def list_scans(
    tenant_id: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=500),
):
    """Return up to ``limit`` scan summaries for the tenant (newest first)."""
    if not tenant_id.strip():
        raise HTTPException(status_code=400, detail="tenant_id is required")
    try:
        target = tenant_dir(tenant_id, root=_runtime_state_root())
    except TenantIsolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    summaries: list[dict] = []
    diff_files = sorted(
        target.glob("diff_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for diff_path in diff_files[:limit]:
        try:
            with open(diff_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        summaries.append(
            {
                "scan_id": data.get("scan_id"),
                "timestamp": data.get("timestamp"),
                "tenant_id": data.get("tenant_id"),
                "unregistered_count": len(data.get("unregistered", [])),
                "drifted_count": len(data.get("drifted", [])),
                "clean_count": len(data.get("clean", [])),
            }
        )
    return {"scans": summaries}
