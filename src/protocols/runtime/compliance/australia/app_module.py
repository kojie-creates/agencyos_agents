# coding: utf-8
"""
runtime/compliance/australia/app_module.py -- WQ-UNI-3066

Australian Privacy Principle (APP) Compliance Surface.

Implements compliance record-keeping for all 13 Australian Privacy Principles
under the Privacy Act 1988 (Cth):

  - APP 1: Open and transparent management of personal information
  - APP 2: Anonymity and pseudonymity
  - APP 3: Collection of solicited personal information
  - APP 4: Dealing with unsolicited personal information
  - APP 5: Notification of the collection of personal information
  - APP 6: Use or disclosure of personal information
  - APP 7: Direct marketing
  - APP 8: Cross-border disclosure of personal information (IDA NZ flows)
  - APP 9: Adoption, use or disclosure of government related identifiers
  - APP 10: Quality of personal information
  - APP 11: Security of personal information
  - APP 12: Access to personal information
  - APP 13: Correction of personal information

This module EMITs:
  - au_app_compliance_recorded
  - au_app_principle_assessed

Cross-border data disclosure check (APP 8) includes an `is_cross_border` flag
needed for IDA trial NZ data flows.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.australia.schema import (
    APPComplianceRecord,
    AUSTRALIA_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# APP Module Exceptions
# ---------------------------------------------------------------------------


class APPComplianceError(Exception):
    """Raised when APP compliance check fails."""
    failure_mode: str = "AU_APP_PRINCIPLE_VIOLATION"


class CrossBorderDataViolation(APPComplianceError):
    """Raised when APP 8 cross-border data disclosure is non-compliant."""
    failure_mode: str = "AU_CROSS_BORDER_DATA_VIOLATION"


# ---------------------------------------------------------------------------
# ControlViolationWriter integration (following UK FCA pattern)
# ---------------------------------------------------------------------------

_app_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None  # IncidentResponseEngine singleton


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_app_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for APP compliance gaps."""
    if not _app_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040a",
        rule_id="au-app-compliance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns APP compliance implementation; "
            "UCL-040a fires when APP compliance assessment detects non-compliant principle"
        ),
    )
    trace_id = f"au-app-violation-{uuid.uuid4().hex[:8]}"
    _app_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_app_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for APP violations."""
    global _app_control_writer
    _app_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Compliance Record Store
# ---------------------------------------------------------------------------

_app_compliance_records: Dict[str, APPComplianceRecord] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def register_app_compliance(record: APPComplianceRecord) -> None:
    """
    Register an APP compliance record.

    Args:
        record: Fully constructed APPComplianceRecord

    Raises:
        APPComplianceError: If record fails validation
    """
    _app_compliance_records[record.entity_id] = record

    _emit_app_registration_event(record)


def assess_app_principle(
    principle: int,
    status: str,
    evidence: str,
    entity_id: str = "",
) -> APPComplianceRecord:
    """
    Assess a single APP principle for an entity.

    Creates or updates an APPComplianceRecord with the specified principle's
    assessment result.

    Args:
        principle:   APP principle number (1-13)
        status:      "compliant" | "non_compliant" | "partial" | "not_applicable"
        evidence:    Evidence reference string
        entity_id:   Entity being assessed

    Returns:
        APPComplianceRecord with the assessed principle populated.

    Raises:
        ValueError: If principle is out of range or status is invalid.
        APPComplianceError: If record construction fails.
    """
    if principle < 1 or principle > 13:
        raise ValueError(f"principle must be between 1 and 13, got {principle}")

    valid_statuses = frozenset({"compliant", "non_compliant", "partial", "not_applicable"})
    if status not in valid_statuses:
        raise ValueError(f"status must be one of {valid_statuses}, got '{status}'")

    if not entity_id:
        entity_id = f"entity-{uuid.uuid4().hex[:8]}"

    # Build keyword arguments for the specific principle
    kwargs: dict = {
        "entity_id": entity_id,
        "assessed_at": datetime.now(timezone.utc).isoformat(),
    }

    status_field = f"app_{principle}_status"
    evidence_field = f"app_{principle}_evidence"
    kwargs[status_field] = status
    kwargs[evidence_field] = evidence

    try:
        record = APPComplianceRecord(**kwargs)
    except ValueError as exc:
        raise APPComplianceError(
            f"APP assessment failed for entity {entity_id} principle {principle}: {exc}"
        ) from exc

    # Store for query operations
    _app_compliance_records[entity_id] = record

    # Emit event
    _emit_app_principle_assessed_event(
        entity_id=entity_id,
        principle=principle,
        status=status,
        record=record,
    )

    return record


def get_app_compliance_record(entity_id: str) -> Optional[APPComplianceRecord]:
    """
    Retrieve APP compliance record for an entity.

    Args:
        entity_id: Entity identifier

    Returns:
        APPComplianceRecord if found, None otherwise
    """
    return _app_compliance_records.get(entity_id)


def check_cross_border_app8(
    entity_id: str,
    *,
    has_cross_border_flows: bool = False,
    adequate_jurisdiction: bool = False,
    consent_obtained: bool = False,
    contractual_safeguards: bool = False,
) -> bool:
    """
    Check APP 8 cross-border data disclosure compliance.

    APP 8 requires that before disclosing personal information to an overseas
    recipient, the entity must take reasonable steps to ensure the recipient
    does not breach the APPs.  This is critical for IDA trial NZ data flows.

    Args:
        entity_id:                Entity identifier
        has_cross_border_flows:   True if entity has cross-border data flows
        adequate_jurisdiction:    True if recipient jurisdiction has adequate privacy protection
        consent_obtained:         True if individual has consented to cross-border disclosure
        contractual_safeguards:   True if contractual safeguards are in place

    Returns:
        True if APP 8 is compliant, False if violation is detected.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    if not has_cross_border_flows:
        return True

    compliant = adequate_jurisdiction or consent_obtained or contractual_safeguards

    if not compliant:
        _emit_app_violation(
            entity_id=entity_id,
            violation_type="AU_CROSS_BORDER_DATA_VIOLATION",
            detected_at=detected_at,
        )
        return False

    return True


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_app_registration_event(record: APPComplianceRecord) -> str:
    """Emit au_app_compliance_recorded to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "au_app_compliance_recorded"
    payload = {
        "entity_id": record.entity_id,
        "assessed_at": record.assessed_at,
    }

    return event_log.append_event(
        trace_id="",
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=payload,
        region="AU",
        jurisdiction="AU",
        ai_system_id="obexgate",
    )


def _emit_app_principle_assessed_event(
    entity_id: str,
    principle: int,
    status: str,
    record: APPComplianceRecord,
) -> str:
    """Emit au_app_principle_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "au_app_principle_assessed"
    payload = {
        "entity_id": entity_id,
        "principle": principle,
        "status": status,
        "assessed_at": record.assessed_at,
    }

    return event_log.append_event(
        trace_id="",
        turn_number=0,
        sequence=0,
        event_type=event_type,
        payload=payload,
        region="AU",
        jurisdiction="AU",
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
