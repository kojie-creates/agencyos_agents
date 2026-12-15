# coding: utf-8
"""
runtime/compliance/uk/aisi_module.py -- WQ-UNI-225

UK AI Safety Institute Alignment Module.

Implements alignment with UK AI Safety Institute (AISI) evaluations,
safety case requirements, and incident reporting expectations.

IMPORTANT: AISI alignment is ADVISORY/COMPARATIVE. The UK AI Safety Institute
is a research/standards body, NOT a regulator with enforcement powers.
This module must NOT implement AISI requirements as primary enforcement.

This module EMITs:
  - uk_aisi_alignment_recorded

This module CONSUMEs:
  - runtime/prism/schema.py (PRISMDecisionPackage — for safety case evidence)

Emit/consume contract per architect design §6.
"""

from __future__ import annotations

import uuid
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

# WQ-UNI-430: ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.uk.schema import (
    UKAISafetyInstituteAlignmentRecord,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# AISI Module Exceptions
# ---------------------------------------------------------------------------


class AISIComplianceError(Exception):
    """Raised when AISI alignment check fails."""
    failure_mode: str = "UK_REGULATORY_COMPLIANCE_FAILURE"


class AISIAlignmentMissing(AISIComplianceError):
    """Raised when system in scope for AISI alignment but no record exists."""
    failure_mode: str = "UK_AISI_ALIGNMENT_MISSING"


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter integration
# ---------------------------------------------------------------------------

_aisi_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_aisi_violation(
    system_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for AISI alignment gaps (WQ-UNI-430)."""
    if not _aisi_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040",
        rule_id="uk-aisi-alignment-gap",
        actor_id=system_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns AISI alignment implementation; UCL-040 fires when system is in scope but no alignment record exists",
    )
    trace_id = f"uk-aisi-violation-{uuid.uuid4().hex[:8]}"
    _aisi_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_aisi_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for AISI violations."""
    global _aisi_control_writer
    _aisi_control_writer = control_writer


def evaluate_aisi_alignment(
    system_id: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> bool:
    """
    Evaluate AISI alignment compliance posture for a system.

    Emits uk_aisi_violation when:
      - System is in scope for AISI but no alignment record exists.

    Args:
        system_id: AI system identifier.
        control_writer: Optional ControlViolationWriter for OBEXGATE integration.

    Returns:
        True if aligned, False if violation emitted.
    """
    global _aisi_control_writer
    if control_writer is not None:
        _aisi_control_writer = control_writer

    detected_at = datetime.now(timezone.utc).isoformat()
    alignment = _aisi_alignments.get(system_id)
    if alignment is None:
        _emit_aisi_violation(
            system_id=system_id,
            violation_type="uk_aisi_violation",
            detected_at=detected_at,
        )
        return False
    return True


# ---------------------------------------------------------------------------
# In-Memory Store (for query operations)
# ---------------------------------------------------------------------------

_aisi_alignments: Dict[str, UKAISafetyInstituteAlignmentRecord] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def record_aisi_alignment(
    system_id: str,
    safety_case_version: str,
    safety_case_status: str,
    incident_reporting_enabled: bool,
    alignment_level: str,
    alignment_evidence_refs: tuple[str, ...],
    alignment_reviewed_by: str,
    aisi_evaluation_ref: str = "",
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> UKAISafetyInstituteAlignmentRecord:
    """
    Record UK AI Safety Institute alignment.

    Emits: uk_aisi_alignment_recorded event to ImmutableEventLog.

    Args:
        system_id:                    AI system identifier
        safety_case_version:          Safety case document version
        safety_case_status:           "draft" | "submitted" | "approved" | "superseded"
        incident_reporting_enabled:   Whether incident reports feed AISI channels
        alignment_level:              "aligned" | "partially_aligned" | "not_aligned"
        alignment_evidence_refs:      Evidence references
        alignment_reviewed_by:        TechnicalSafetyLead role
        aisi_evaluation_ref:         Reference to AISI evaluation (if conducted)
        trace_id:                     Trace identifier for event log
        turn_number:                  Turn number for event log
        sequence:                     Sequence number for event log
        region:                       Region code (default "UK")
        jurisdiction:                  Jurisdiction code (default "UK")

    Returns:
        UKAISafetyInstituteAlignmentRecord

    Raises:
        AISIAlignmentMissing: If alignment record creation fails
    """
    alignment_id = f"aisi_align_{uuid.uuid4().hex[:12]}"

    try:
        record = UKAISafetyInstituteAlignmentRecord(
            alignment_id=alignment_id,
            system_id=system_id,
            aisi_evaluation_ref=aisi_evaluation_ref or "not_conducted",
            safety_case_version=safety_case_version,
            safety_case_status=safety_case_status,
            incident_reporting_enabled=incident_reporting_enabled,
            alignment_level=alignment_level,
            alignment_evidence_refs=alignment_evidence_refs,
            alignment_reviewed_by=alignment_reviewed_by,
            aligned_at=datetime.now(timezone.utc).isoformat(),
        )
    except ValueError as exc:
        raise AISIAlignmentMissing(
            f"AISI alignment recording failed for system {system_id}: {exc}"
        ) from exc

    # Store for query operations
    _aisi_alignments[system_id] = record

    # Emit event to ImmutableEventLog
    _emit_aisi_alignment_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def get_alignment_record(system_id: str) -> Optional[UKAISafetyInstituteAlignmentRecord]:
    """
    Retrieve AISI alignment record for a system.

    Args:
        system_id: AI system identifier

    Returns:
        UKAISafetyInstituteAlignmentRecord if found, None otherwise
    """
    return _aisi_alignments.get(system_id)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_aisi_alignment_event(
    record: UKAISafetyInstituteAlignmentRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_aisi_alignment_recorded to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_aisi_alignment_recorded"
    payload = {
        "alignment_id": record.alignment_id,
        "system_id": record.system_id,
        "aisi_evaluation_ref": record.aisi_evaluation_ref,
        "alignment_level": record.alignment_level,
    }

    return event_log.append_event(
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
        region=region,
        jurisdiction=jurisdiction,
        ai_system_id="obexgate",
    )


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():  # pragma: no cover
            return ImmutableEventLog(log_path, enable_crypto=False)  # pragma: no cover
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None