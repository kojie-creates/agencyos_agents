"""
runtime/decommission/phase_audit.py — WQ-UNI-3089 Phase 4.

Close audit trail: emit final Witness event for sunset ceremony.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.decommission.ceremony_record import (
    CeremonyRecord,
    PhaseName,
    PhaseResult,
)
from src.protocols.runtime.witness.emitter import emit_witness_event


def close_audit_trail(
    record: CeremonyRecord,
    project_root: Optional[str] = None,
) -> PhaseResult:
    """Emit final Witness event closing the audit trail for decommissioned agent."""
    store_statuses: dict[str, str] = {}
    try:
        event_id = emit_witness_event(
            session_id=record.agent_id,
            runtime_status=200,
            runtime_submission_id=record.ceremony_id,
            transport_error=False,
            transport_error_detail=None,
            dashboard_status=200,
            dashboard_error_code=None,
            field_values_present=True,
            project_root=(
                __import__("pathlib").Path(project_root)
                if project_root
                else None
            ),
        )
        store_statuses["witness_event"] = event_id
        return PhaseResult(
            phase=PhaseName.AUDIT,
            success=True,
            details=f"witness event {event_id} emitted",
            store_statuses=store_statuses,
        )
    except Exception as exc:
        store_statuses["witness_event"] = f"failed: {exc}"
        return PhaseResult(
            phase=PhaseName.AUDIT,
            success=False,
            details=f"audit trail closure failed: {exc}",
            store_statuses=store_statuses,
        )
