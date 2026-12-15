# coding: utf-8
"""
runtime/compliance/singapore/pdpa_module.py -- WQ-UNI-3068

PDPA (Personal Data Protection Act 2012) Compliance Surface.

Implements PDPA obligations:
  - Part IV: Consent, purpose limitation, notification obligations
  - Part V: Access and correction rights, data portability
  - Part VIA: Data breach notification (72-hour deadline)
  - Part IX: Cross-border transfer restrictions

Key Singapore-specific differences from GDPR:
  - "Deemed consent" is recognised (wider than GDPR explicit consent)
    where a reasonable person would expect collection/use.
  - Breach notification deadline: 72 hours (same as GDPR Art 33,
    but NOT 30-day like Australia's NDB scheme).
  - Data portability introduced in 2020 amendments, narrower scope.

This module EMITs:
  - sg_pdpa_compliance_registered
  - sg_pdpa_obligation_assessed
  - sg_pdpa_breach_recorded

This module CONSUMEs:
  - system_design_invariants.md (system classification)

Emit/consume contract per architect design.
"""

from __future__ import annotations

import uuid
import threading
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional, Tuple

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
from src.protocols.runtime.compliance.singapore.schema import (
    PDPAComplianceRecord,
    PDPABreachRecord,
    SINGAPORE_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# PDPA Module Exceptions
# ---------------------------------------------------------------------------


class PDPAComplianceError(Exception):
    """Raised when PDPA compliance check fails."""
    failure_mode: str = "SG_PDPA_CONSENT_VIOLATION"


class PDPAConsentViolation(PDPAComplianceError):
    """Raised when PDPA consent obligation is not met."""
    failure_mode: str = "SG_PDPA_CONSENT_VIOLATION"


class PDPAPurposeLimitViolation(PDPAComplianceError):
    """Raised when PDPA purpose limitation is violated."""
    failure_mode: str = "SG_PDPA_PURPOSE_LIMIT_VIOLATION"


class PDPANotificationViolation(PDPAComplianceError):
    """Raised when PDPA notification obligation is not met."""
    failure_mode: str = "SG_PDPA_NOTIFICATION_VIOLATION"


class PDPAAccessCorrectionViolation(PDPAComplianceError):
    """Raised when PDPA access/correction rights are not provided."""
    failure_mode: str = "SG_PDPA_ACCESS_CORRECTION_VIOLATION"


class PDPABreachLate(PDPAComplianceError):
    """Raised when PDPA breach notification exceeds 72-hour deadline."""
    failure_mode: str = "SG_PDPA_DATA_BREACH_LATE"


# ---------------------------------------------------------------------------
# ControlViolationWriter integration
# ---------------------------------------------------------------------------

_pdpa_control_writer: Optional["ControlViolationWriter"] = None
_pdpa_incident_engine: Optional["IncidentResponseEngine"] = None


def _emit_pdpa_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for PDPA compliance gaps."""
    if not _pdpa_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040c",
        rule_id="sg-pdpa-compliance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns PDPA compliance implementation; UCL-040c fires when PDPA obligations are not met or breach notification exceeds 72-hour deadline",
    )
    trace_id = f"sg-pdpa-violation-{uuid.uuid4().hex[:8]}"
    _pdpa_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if _pdpa_incident_engine:
        canonical_incident_emit(record, engine=_pdpa_incident_engine)


def configure_pdpa_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for PDPA violations."""
    global _pdpa_control_writer
    _pdpa_control_writer = control_writer


def configure_pdpa_incident_engine(incident_engine: "IncidentResponseEngine") -> None:
    """Configure the module-level IncidentResponseEngine for canonical incident emit."""
    global _pdpa_incident_engine
    _pdpa_incident_engine = incident_engine


# ---------------------------------------------------------------------------
# In-Memory Store
# ---------------------------------------------------------------------------

_pdpa_compliance_records: Dict[str, PDPAComplianceRecord] = {}
_pdpa_breach_records: Dict[str, PDPABreachRecord] = {}
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Internal validation helpers
# ---------------------------------------------------------------------------

# PDPA 72-hour breach notification deadline
PDPA_BREACH_DEADLINE_HOURS = 72


def _check_breach_deadline(discovered_at: str, notified_at: Optional[str]) -> bool:
    """Check if breach notification was within 72-hour PDPA deadline."""
    if notified_at is None:
        return False

    discovered = datetime.fromisoformat(discovered_at)
    notified = datetime.fromisoformat(notified_at)
    deadline = discovered + timedelta(hours=PDPA_BREACH_DEADLINE_HOURS)
    return notified <= deadline


# ---------------------------------------------------------------------------
# Public API -- Compliance Registration
# ---------------------------------------------------------------------------


def register_pdpa_compliance(record: PDPAComplianceRecord) -> None:
    """
    Register a PDPA compliance record for an entity.

    Stores the record and emits sg_pdpa_compliance_registered event.

    Args:
        record: PDPAComplianceRecord to register.

    Raises:
        PDPAConsentViolation: If record indicates consent violation.
        PDPAPurposeLimitViolation: If purpose limitation is not met.
        PDPANotificationViolation: If notification obligations not met.
        PDPAAccessCorrectionViolation: If access/correction rights not provided.
    """
    if record.consent_obligations not in ("deemed", "explicit"):
        raise PDPAConsentViolation(
            f"PDPA consent violation for entity {record.entity_id}: "
            f"consent basis '{record.consent_obligations}' is not recognised "
            f"under PDPA (must be 'deemed' or 'explicit')"
        )

    if not record.purpose_limitation:
        raise PDPAPurposeLimitViolation(
            f"PDPA purpose limitation violation for entity {record.entity_id}: "
            f"purpose must be notified and limited"
        )

    if not record.notification_obligations:
        raise PDPANotificationViolation(
            f"PDPA notification violation for entity {record.entity_id}: "
            f"collection/use/retention must be notified"
        )

    if not record.access_correction_rights:
        raise PDPAAccessCorrectionViolation(
            f"PDPA access/correction violation for entity {record.entity_id}: "
            f"access and correction rights must be provided"
        )

    with _lock:
        _pdpa_compliance_records[record.entity_id] = record

    # Emit event
    _emit_pdpa_compliance_event(record=record)

    # Emit control violation for any non-compliant fields
    detected_at = datetime.now(timezone.utc).isoformat()
    if not record.data_breach_notification:
        _emit_pdpa_violation(
            entity_id=record.entity_id,
            violation_type="sg_pdpa_data_breach_notification_gap",
            detected_at=detected_at,
        )
    if not record.data_portability:
        _emit_pdpa_violation(
            entity_id=record.entity_id,
            violation_type="sg_pdpa_data_portability_gap",
            detected_at=detected_at,
        )
    if not record.transfer_restrictions:
        _emit_pdpa_violation(
            entity_id=record.entity_id,
            violation_type="sg_pdpa_transfer_restriction_gap",
            detected_at=detected_at,
        )


def assess_pdpa_obligation(
    obligation: str,
    status: str,
) -> PDPAComplianceRecord:
    """
    Assess a specific PDPA obligation and return a compliance record.

    This is a convenience function that creates a PDPAComplianceRecord
    with all fields defaulting to False/empty except the specified obligation.

    Args:
        obligation: PDPA obligation to assess.
                    One of: "consent", "purpose_limitation", "notification",
                    "access_correction", "data_breach", "data_portability",
                    "transfer_restrictions".
        status:     "compliant" or "non_compliant".

    Returns:
        PDPAComplianceRecord with the specified obligation set.

    Raises:
        ValueError: If obligation or status is invalid.
    """
    valid_obligations = frozenset({
        "consent", "purpose_limitation", "notification",
        "access_correction", "data_breach", "data_portability",
        "transfer_restrictions",
    })
    if obligation not in valid_obligations:
        raise ValueError(
            f"obligation must be one of {valid_obligations}, got '{obligation}'"
        )

    if status not in ("compliant", "non_compliant"):
        raise ValueError(
            f"status must be 'compliant' or 'non_compliant', got '{status}'"
        )

    is_compliant = status == "compliant"

    record = PDPAComplianceRecord(
        entity_id=f"obligation-assessment-{uuid.uuid4().hex[:8]}",
        consent_obligations="deemed" if is_compliant else "opt_out",
        purpose_limitation=obligation == "purpose_limitation" and is_compliant,
        notification_obligations=obligation == "notification" and is_compliant,
        access_correction_rights=obligation == "access_correction" and is_compliant,
        data_breach_notification=obligation == "data_breach" and is_compliant,
        data_portability=obligation == "data_portability" and is_compliant,
        transfer_restrictions=obligation == "transfer_restrictions" and is_compliant,
    )

    # Emit event
    _emit_pdpa_obligation_event(record=record, obligation=obligation, status=status)

    return record


def record_data_breach(breach_details: dict) -> None:
    """
    Record a PDPA data breach notification.

    Enforces the 72-hour notification deadline per Part VIA Section 26C.
    Emits sg_pdpa_breach_recorded event.

    Args:
        breach_details: Dictionary with keys:
            - entity_id (required)
            - breach_description (required)
            - discovered_at (required, ISO8601 UTC)
            - affected_individuals (required, int)
            - remedial_actions (optional, list of str)
            - notified_at (optional, ISO8601 UTC)

    Raises:
        PDPABreachLate: If notification exceeds 72-hour deadline.
        ValueError: If required fields are missing.
    """
    required = {"entity_id", "breach_description", "discovered_at", "affected_individuals"}
    missing = required - set(breach_details.keys())
    if missing:
        raise ValueError(f"Missing required breach_details keys: {missing}")

    breach_id = f"pdpa-breach-{uuid.uuid4().hex[:12]}"

    notified_at = breach_details.get("notified_at")
    affected = int(breach_details["affected_individuals"])
    remedial = tuple(breach_details.get("remedial_actions", []))

    # Check 72-hour deadline
    within_72 = _check_breach_deadline(
        discovered_at=breach_details["discovered_at"],
        notified_at=notified_at,
    ) if notified_at else False

    record = PDPABreachRecord(
        breach_id=breach_id,
        entity_id=breach_details["entity_id"],
        breach_description=breach_details["breach_description"],
        discovered_at=breach_details["discovered_at"],
        notified_at=notified_at,
        within_72_hours=within_72,
        affected_individuals=affected,
        remedial_actions=remedial,
    )

    with _lock:
        _pdpa_breach_records[breach_id] = record

    # Emit event
    _emit_pdpa_breach_event(record=record)

    # Check 72-hour deadline enforcement
    if notified_at and not within_72:
        detected_at = datetime.now(timezone.utc).isoformat()
        _emit_pdpa_violation(
            entity_id=breach_details["entity_id"],
            violation_type="sg_pdpa_breach_notification_late",
            detected_at=detected_at,
        )
        raise PDPABreachLate(
            f"PDPA breach notification for entity {breach_details['entity_id']} "
            f"exceeded 72-hour deadline. Discovered: {breach_details['discovered_at']}, "
            f"Notified: {notified_at}"
        )


def get_pdpa_compliance_record(entity_id: str) -> Optional[PDPAComplianceRecord]:
    """
    Retrieve PDPA compliance record for an entity.

    Args:
        entity_id: Entity identifier.

    Returns:
        PDPAComplianceRecord if registered, None otherwise.
    """
    return _pdpa_compliance_records.get(entity_id)


def get_pdpa_breach_record(breach_id: str) -> Optional[PDPABreachRecord]:
    """
    Retrieve PDPA breach record by breach ID.

    Args:
        breach_id: Breach identifier.

    Returns:
        PDPABreachRecord if found, None otherwise.
    """
    return _pdpa_breach_records.get(breach_id)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_pdpa_compliance_event(record: PDPAComplianceRecord) -> str:
    """Emit sg_pdpa_compliance_registered to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_pdpa_compliance_registered"
    payload = {
        "entity_id": record.entity_id,
        "consent_obligations": record.consent_obligations,
        "purpose_limitation": record.purpose_limitation,
        "notification_obligations": record.notification_obligations,
        "access_correction_rights": record.access_correction_rights,
        "data_breach_notification": record.data_breach_notification,
    }

    return event_log.append_event(
        trace_id=f"sg-pdpa-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _emit_pdpa_obligation_event(
    record: PDPAComplianceRecord,
    obligation: str,
    status: str,
) -> str:
    """Emit sg_pdpa_obligation_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_pdpa_obligation_assessed"
    payload = {
        "entity_id": record.entity_id,
        "obligation": obligation,
        "status": status,
    }

    return event_log.append_event(
        trace_id=f"sg-pdpa-obligation-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _emit_pdpa_breach_event(record: PDPABreachRecord) -> str:
    """Emit sg_pdpa_breach_recorded to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_pdpa_breach_recorded"
    payload = {
        "breach_id": record.breach_id,
        "entity_id": record.entity_id,
        "within_72_hours": record.within_72_hours,
        "affected_individuals": record.affected_individuals,
    }

    return event_log.append_event(
        trace_id=f"sg-pdpa-breach-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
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
