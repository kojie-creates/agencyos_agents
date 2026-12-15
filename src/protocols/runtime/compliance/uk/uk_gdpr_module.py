# coding: utf-8
"""
runtime/compliance/uk/uk_gdpr_module.py -- WQ-UNI-225

UK GDPR Divergence Overlay.

Implements UK GDPR divergence from EU GDPR:
  - One-Stop Shop Mechanism divergence
  - Right to Lodge Complaint divergence
  - ICO as lead supervisory authority
  - ICO Enforcement Powers
  - Data Subject Rights (Art. 18 — identical to EU GDPR)
  - Data Transfers (Chapter V)

This module EMITs:
  - uk_gdpr_divergence_documented
  - uk_ico_complaint_lodged
  - uk_ico_complaint_response_received

This module CONSUMEs:
  - runtime/compliance/lgpd/ (LGPD Art. 18 workflow — base; UK GDPR is divergence overlay)

Emit/consume contract per architect design §6.

IMPORTANT: UK GDPR is a separate legal regime from EU GDPR. This module does NOT
treat UK GDPR as a superset of EU GDPR.
"""

from __future__ import annotations

import uuid
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

# WQ-UNI-429: ControlViolationWriter integration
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
    UKGDPRDivergenceRecord,
    ICOComplaintRecord,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# UK GDPR Module Exceptions
# ---------------------------------------------------------------------------


class UKGDPRComplianceError(Exception):
    """Raised when UK GDPR compliance check fails."""
    failure_mode: str = "UK_REGULATORY_COMPLIANCE_FAILURE"


class UKGDPRDivergenceUndocumented(UKGDPRComplianceError):
    """Raised when UK GDPR divergence identified but not documented."""
    failure_mode: str = "UK_GDPR_DIVERGENCE_UNDOCUMENTED"


class ICOComplaintUnaddressed(UKGDPRComplianceError):
    """Raised when ICO complaint response deadline breached."""
    failure_mode: str = "UK_ICO_COMPLAINT_UNADDRESSED"


class CrossBorderTransferViolation(UKGDPRComplianceError):
    """Raised when UK GDPR cross-border transfer to non-adequate jurisdiction."""
    failure_mode: str = "UK_CROSS_BORDER_TRANSFER_VIOLATION"


# ---------------------------------------------------------------------------
# WQ-UNI-429: ControlViolationWriter integration
# ---------------------------------------------------------------------------

_uk_gdpr_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_uk_gdpr_violation(
    system_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for UK GDPR violations (WQ-UNI-429)."""
    if not _uk_gdpr_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-039",
        rule_id="uk-gdpr-divergence-gap",
        actor_id=system_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns UK GDPR compliance implementation; UCL-039 gap trigger fires when divergence is not on file",
    )
    trace_id = f"uk-gdpr-violation-{uuid.uuid4().hex[:8]}"
    _uk_gdpr_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_uk_gdpr_control_writer(control_writer: "ControlViolationWriter") -> None:
    """
    Configure the module-level ControlViolationWriter for UK GDPR violations.

    Called by operator_surface during wiring. Thread-safe.
    """
    global _uk_gdpr_control_writer
    _uk_gdpr_control_writer = control_writer


def evaluate(
    system_id: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> bool:
    """
    Evaluate UK GDPR compliance posture for a system.

    Emits uk_gdpr_violation when:
      - System processes UK personal data but has no divergence record on file.

    Args:
        system_id: AI system identifier.
        control_writer: Optional ControlViolationWriter for OBEXGATE integration.

    Returns:
        True if compliant (divergence documented), False if violation emitted.
    """
    global _uk_gdpr_control_writer
    if control_writer is not None:
        _uk_gdpr_control_writer = control_writer

    detected_at = datetime.now(timezone.utc).isoformat()
    divergence = _uk_gdpr_divergences.get(f"sys_{system_id}")
    if divergence is None:
        _emit_uk_gdpr_violation(
            system_id=system_id,
            violation_type="uk_gdpr_violation",
            detected_at=detected_at,
        )
        return False
    return True


# ---------------------------------------------------------------------------
# In-Memory Store (for query operations)
# ---------------------------------------------------------------------------

_uk_gdpr_divergences: Dict[str, UKGDPRDivergenceRecord] = {}
_ico_complaints: Dict[str, ICOComplaintRecord] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def document_divergence(
    system_id: str,
    eu_gdpr_reference: str,
    uk_gdpr_reference: str,
    divergence_description: str,
    legal_basis: str,
    applicable_scope: str,
    reviewed_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> UKGDPRDivergenceRecord:
    """
    Document a UK GDPR divergence from EU GDPR.

    The divergence_id is generated and used as the key for retrieval.

    Emits: uk_gdpr_divergence_documented event to ImmutableEventLog.

    Args:
        system_id:                AI system identifier
        eu_gdpr_reference:       e.g. "Art. 77" or "Chapter V"
        uk_gdpr_reference:        Corresponding UK GDPR provision
        divergence_description:   Nature of the divergence
        legal_basis:              "adequacy" | "SCCs" | "BCRs" | "consent" | "legitimate_interest"
        applicable_scope:         "cross_border" | "domestic" | "both"
        reviewed_by:             DPO or LegalComplianceLead role
        trace_id:                Trace identifier for event log
        turn_number:             Turn number for event log
        sequence:                Sequence number for event log
        region:                  Region code (default "UK")
        jurisdiction:            Jurisdiction code (default "UK")

    Returns:
        UKGDPRDivergenceRecord

    Raises:
        UKGDPRDivergenceUndocumented: If documentation fails
    """
    divergence_id = f"uk_gdpr_div_{uuid.uuid4().hex[:12]}"

    try:
        record = UKGDPRDivergenceRecord(
            divergence_id=divergence_id,
            system_id=system_id,
            eu_gdpr_reference=eu_gdpr_reference,
            uk_gdpr_reference=uk_gdpr_reference,
            divergence_description=divergence_description,
            legal_basis=legal_basis,
            applicable_scope=applicable_scope,
            documented_at=datetime.now(timezone.utc).isoformat(),
            reviewed_by=reviewed_by,
        )
    except ValueError as exc:
        raise UKGDPRDivergenceUndocumented(
            f"UK GDPR divergence documentation failed for system {system_id}: {exc}"
        ) from exc

    # Store for query operations (keyed by divergence_id)
    _uk_gdpr_divergences[divergence_id] = record

    # Also index by system_id for surface queries
    _uk_gdpr_divergences[f"sys_{system_id}"] = record

    # Emit event to ImmutableEventLog
    _emit_divergence_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def lodge_ico_complaint(
    data_subject_id: str,
    system_id: str,
    complaint_basis: str,
    ico_response_expected_by: str,
    lodged_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> ICOComplaintRecord:
    """
    Lodge a complaint with the ICO per UK GDPR Art. 77.

    ICO is the lead supervisory authority for UK GDPR.

    Emits: uk_ico_complaint_lodged event to ImmutableEventLog.

    Args:
        data_subject_id:           Complaining data subject
        system_id:                AI system complained about
        complaint_basis:          "right_of_access" | "right_to_erasure" | "profiling" | "other"
        ico_response_expected_by: ISO8601 UTC (ICO target: 3 months)
        lodged_by:                Lodging role
        trace_id:                 Trace identifier for event log
        turn_number:              Turn number for event log
        sequence:                  Sequence number for event log
        region:                   Region code (default "UK")
        jurisdiction:             Jurisdiction code (default "UK")

    Returns:
        ICOComplaintRecord

    Raises:
        ICOComplaintUnaddressed: If lodging fails
    """
    complaint_ref = f"ico_{uuid.uuid4().hex[:12]}"

    try:
        record = ICOComplaintRecord(
            complaint_ref=complaint_ref,
            data_subject_id=data_subject_id,
            system_id=system_id,
            complaint_basis=complaint_basis,
            lodged_at=datetime.now(timezone.utc).isoformat(),
            ico_response_expected_by=ico_response_expected_by,
            status="lodged",
        )
    except ValueError as exc:
        raise ICOComplaintUnaddressed(
            f"ICO complaint lodging failed for system {system_id}: {exc}"
        ) from exc

    # Store for query operations
    _ico_complaints[complaint_ref] = record

    # Also index by system_id for surface queries
    _ico_complaints[f"sys_{system_id}"] = record

    # Emit event to ImmutableEventLog
    _emit_ico_complaint_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def record_ico_response(
    complaint_ref: str,
    response_summary: str,
    updated_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> ICOComplaintRecord:
    """
    Record ICO response to a complaint.

    Emits: uk_ico_complaint_response_received event to ImmutableEventLog.

    Args:
        complaint_ref:      ICO-issued complaint reference
        response_summary:  Summary of ICO response
        updated_by:        Updating role
        trace_id:          Trace identifier for event log
        turn_number:       Turn number for event log
        sequence:          Sequence number for event log
        region:            Region code (default "UK")
        jurisdiction:      Jurisdiction code (default "UK")

    Returns:
        Updated ICOComplaintRecord

    Raises:
        ICOComplaintUnaddressed: If complaint not found or update fails
    """
    record = _ico_complaints.get(complaint_ref)
    if record is None:
        raise ICOComplaintUnaddressed(
            f"ICO complaint {complaint_ref} not found"
        )

    # Create updated record
    updated_record = ICOComplaintRecord(
        complaint_ref=record.complaint_ref,
        data_subject_id=record.data_subject_id,
        system_id=record.system_id,
        complaint_basis=record.complaint_basis,
        lodged_at=record.lodged_at,
        ico_response_expected_by=record.ico_response_expected_by,
        status="response_received",
    )

    # Update store
    _ico_complaints[complaint_ref] = updated_record

    # Emit event to ImmutableEventLog
    _emit_ico_response_event(
        record=updated_record,
        response_summary=response_summary,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return updated_record


def get_divergence_record(divergence_id: str) -> Optional[UKGDPRDivergenceRecord]:
    """
    Retrieve UK GDPR divergence record by ID.

    Args:
        divergence_id: UK GDPR divergence identifier

    Returns:
        UKGDPRDivergenceRecord if found, None otherwise
    """
    return _uk_gdpr_divergences.get(divergence_id)


def get_divergence_by_system(system_id: str) -> Optional[UKGDPRDivergenceRecord]:
    """
    Retrieve UK GDPR divergence record by system ID.

    Args:
        system_id: AI system identifier

    Returns:
        UKGDPRDivergenceRecord if found, None otherwise
    """
    return _uk_gdpr_divergences.get(f"sys_{system_id}")


def get_ico_complaint(complaint_ref: str) -> Optional[ICOComplaintRecord]:
    """
    Retrieve ICO complaint record by reference.

    Args:
        complaint_ref: ICO-issued complaint reference

    Returns:
        ICOComplaintRecord if found, None otherwise
    """
    return _ico_complaints.get(complaint_ref)


def get_ico_complaints_by_system(system_id: str) -> List[ICOComplaintRecord]:
    """
    Retrieve all ICO complaints for a system.

    Args:
        system_id: AI system identifier

    Returns:
        List of ICOComplaintRecord (empty if none)
    """
    return [
        c for key, c in _ico_complaints.items()
        if key.startswith("sys_") and c.system_id == system_id
    ]


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_divergence_event(
    record: UKGDPRDivergenceRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_gdpr_divergence_documented to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_gdpr_divergence_documented"
    payload = {
        "divergence_id": record.divergence_id,
        "system_id": record.system_id,
        "eu_gdpr_reference": record.eu_gdpr_reference,
        "uk_gdpr_reference": record.uk_gdpr_reference,
        "legal_basis": record.legal_basis,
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


def _emit_ico_complaint_event(
    record: ICOComplaintRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_ico_complaint_lodged to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_ico_complaint_lodged"
    payload = {
        "complaint_ref": record.complaint_ref,
        "data_subject_id": record.data_subject_id,
        "system_id": record.system_id,
        "complaint_basis": record.complaint_basis,
        "lodged_at": record.lodged_at,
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


def _emit_ico_response_event(
    record: ICOComplaintRecord,
    response_summary: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_ico_complaint_response_received to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_ico_complaint_response_received"
    payload = {
        "complaint_ref": record.complaint_ref,
        "status": record.status,
        "response_summary": response_summary,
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

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None