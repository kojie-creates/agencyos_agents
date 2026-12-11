"""
runtime/decommission/phase_memory.py — WQ-UNI-3089 Phase 3.

Purge agent data: cascade erasure across data stores, retention deletion,
upload erasure. Adapter over gdpr.art17, retention.deletion_engine, storage.uploads.
"""

from __future__ import annotations

from typing import Optional

from src.protocols.runtime.compliance.gdpr.art17.erasure_engine import CascadingErasureEngine
from src.protocols.runtime.compliance.gdpr.art17.schema import StoreErasureStatus
from src.protocols.runtime.decommission.ceremony_record import PhaseName, PhaseResult
from src.protocols.runtime.retention.deletion_engine import DeletionEngine
from src.protocols.runtime.storage.uploads.erasure import erase_org


def purge_agent_data(
    agent_id: str,
    org_id: str,
    erasure_engine: Optional[CascadingErasureEngine] = None,
    deletion_engine: Optional[DeletionEngine] = None,
) -> PhaseResult:
    """Cascade erasure across stores + retention deletion + upload erasure."""
    store_statuses: dict[str, str] = {}
    errors: list[str] = []

    # 1. Cascade erasure via Art 17 engine
    try:
        engine = erasure_engine or CascadingErasureEngine()
        result = engine.execute_erasure(
            erasure_request_id=f"sunset-{agent_id}",
            store_ids=["memory", "audit", "state"],
            data_subject_id=agent_id,
        )
        for sid, status in result.per_store_status.items():
            store_statuses[f"art17_{sid}"] = status.value
    except Exception as exc:
        errors.append(f"cascade erasure: {exc}")
        store_statuses["art17"] = f"failed: {exc}"

    # 2. Retention deletion (optional — requires explicit DeletionEngine)
    if deletion_engine is not None:
        try:
            from src.protocols.runtime.retention.schema import DataCategory

            de = deletion_engine
            de.soft_delete(
                category=DataCategory("agent_data"),
                object_ids=[agent_id],
                operator="sunset_ceremony",
                reason=f"agent decommission: {agent_id}",
            )
            store_statuses["retention"] = "deleted"
        except Exception as exc:
            errors.append(f"retention deletion: {exc}")
            store_statuses["retention"] = f"failed: {exc}"
    else:
        store_statuses["retention"] = "skipped (no engine)"

    # 3. Upload erasure (best-effort — requires R2 config)
    try:
        count = erase_org(org_id)
        store_statuses["uploads"] = f"erased_{count}_objects"
    except Exception as exc:
        store_statuses["uploads"] = f"skipped: {exc}"

    return PhaseResult(
        phase=PhaseName.MEMORY,
        success=len(errors) == 0,
        details="; ".join(errors) if errors else f"data purged for {agent_id}",
        store_statuses=store_statuses,
    )
