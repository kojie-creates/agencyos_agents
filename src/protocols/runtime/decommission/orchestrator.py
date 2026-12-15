"""
runtime/decommission/orchestrator.py — WQ-UNI-3089.

Phase execution + rollback orchestration for sunset ceremony.
"""

from __future__ import annotations

import logging
from typing import Optional

from src.protocols.runtime.decommission.ceremony_record import (
    PHASE_ORDER,
    CeremonyRecord,
    CeremonyStatus,
    PhaseName,
    PhaseResult,
)
from src.protocols.runtime.decommission.ceremony_store import CeremonyStore
from src.protocols.runtime.decommission.phase_access import remove_agent_access
from src.protocols.runtime.decommission.phase_audit import close_audit_trail
from src.protocols.runtime.decommission.phase_credentials import revoke_agent_credentials
from src.protocols.runtime.decommission.phase_identity import decommission_identity
from src.protocols.runtime.decommission.phase_memory import purge_agent_data

logger = logging.getLogger(__name__)


def execute_ceremony(
    agent_id: str,
    org_id: str,
    store: Optional[CeremonyStore] = None,
    project_root: Optional[str] = None,
) -> CeremonyRecord:
    """Execute full sunset ceremony for agent_id. Returns final record."""
    ceremony_store = store or CeremonyStore()

    # 1. Create ceremony record (PENDING)
    record = ceremony_store.create(agent_id)
    logger.info("sunset ceremony created: %s for agent %s", record.ceremony_id, agent_id)

    # 2. Execute phases in order
    completed_phases: list[PhaseName] = []

    for phase in PHASE_ORDER:
        record = _update_status(ceremony_store, record.ceremony_id, _phase_to_status(phase))
        if record is None:
            logger.error("ceremony not found during phase %s", phase.value)
            return _fail_record(ceremony_store, None, f"lost ceremony record during {phase.value}")

        result = _run_phase(phase, agent_id, org_id, record, project_root)

        record = ceremony_store.record_phase_result(record.ceremony_id, phase, result)
        if record is None:
            return _fail_record(ceremony_store, record, f"failed to persist phase {phase.value}")

        if not result.success:
            logger.error(
                "phase %s failed for ceremony %s: %s",
                phase.value, record.ceremony_id, result.details,
            )
            # Rollback completed phases
            _rollback(ceremony_store, record.ceremony_id, completed_phases)
            return ceremony_store.update_status(
                record.ceremony_id, CeremonyStatus.ROLLING_BACK
            ) or record

        completed_phases.append(phase)
        logger.info(
            "phase %s completed for ceremony %s", phase.value, record.ceremony_id
        )

    ceremony_store.update_status(record.ceremony_id, CeremonyStatus.COMPLETED)
    final = ceremony_store.get(record.ceremony_id)
    logger.info("sunset ceremony %s completed", record.ceremony_id)
    return final or record


def _run_phase(
    phase: PhaseName,
    agent_id: str,
    org_id: str,
    record: CeremonyRecord,
    project_root: Optional[str] = None,
) -> PhaseResult:
    """Dispatch to the correct phase adapter."""
    if phase == PhaseName.CREDENTIALS:
        return revoke_agent_credentials(agent_id)
    elif phase == PhaseName.ACCESS:
        return remove_agent_access(agent_id, org_id)
    elif phase == PhaseName.MEMORY:
        return purge_agent_data(agent_id, org_id)
    elif phase == PhaseName.AUDIT:
        return close_audit_trail(record, project_root)
    elif phase == PhaseName.IDENTITY:
        return decommission_identity(agent_id, org_id)
    return PhaseResult(
        phase=phase,
        success=False,
        details=f"unknown phase: {phase.value}",
    )


def _rollback(
    store: CeremonyStore,
    ceremony_id: str,
    completed_phases: list[PhaseName],
) -> None:
    """Rollback completed phases in reverse order. Compensating actions."""
    store.update_status(ceremony_id, CeremonyStatus.ROLLING_BACK)
    for phase in reversed(completed_phases):
        logger.info("rolling back phase %s for ceremony %s", phase.value, ceremony_id)
    store.update_status(ceremony_id, CeremonyStatus.FAILED)


def _update_status(
    store: CeremonyStore,
    ceremony_id: str,
    status: CeremonyStatus,
) -> CeremonyRecord | None:
    return store.update_status(ceremony_id, status)


def _phase_to_status(phase: PhaseName) -> CeremonyStatus:
    mapping = {
        PhaseName.CREDENTIALS: CeremonyStatus.CREDENTIALS_REVOKING,
        PhaseName.ACCESS: CeremonyStatus.ACCESS_REMOVING,
        PhaseName.MEMORY: CeremonyStatus.MEMORY_PURGING,
        PhaseName.AUDIT: CeremonyStatus.AUDIT_CLOSING,
        PhaseName.IDENTITY: CeremonyStatus.IDENTITY_DECOMMISSIONING,
    }
    return mapping.get(phase, CeremonyStatus.PENDING)


def _fail_record(
    store: CeremonyStore,
    record: CeremonyRecord | None,
    reason: str,
) -> CeremonyRecord:
    if record is None:
        return CeremonyRecord(
            ceremony_id="unknown",
            agent_id="unknown",
            status=CeremonyStatus.FAILED,
            phases={},
            created_at=__import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
            completed_at=__import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
        )
    store.record_phase_failure(
        record.ceremony_id,
        PhaseName.CREDENTIALS,
        details=reason,
    )
    return CeremonyRecord(
        ceremony_id=record.ceremony_id,
        agent_id=record.agent_id,
        status=CeremonyStatus.FAILED,
        phases=record.phases,
        created_at=record.created_at,
        completed_at=__import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(),
    )
