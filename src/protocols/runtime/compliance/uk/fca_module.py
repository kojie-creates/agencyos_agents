# coding: utf-8
"""
runtime/compliance/uk/fca_module.py -- WQ-UNI-225

FCA AI/ML Compliance Surface.

Implements FCA AI/ML guidance compliance:
  - FG21/1 AI/ML risk taxonomy
  - FG21/1 governance frameworks
  - FG21/1 explainability requirements
  - FG21/1 bias and fairness
  - FCA Consumer Duty outcomes

This module EMITs:
  - uk_fca_ai_registration_recorded
  - uk_fca_consumer_duty_assessed

This module CONSUMEs:
  - system_design_invariants.md (system classification)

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
    FCAAIRegistrationRecord,
    FCAConsumerDutyAssessment,
    UK_REGULATORY_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# FCA Module Exceptions
# ---------------------------------------------------------------------------


class FCAComplianceError(Exception):
    """Raised when FCA compliance check fails."""
    failure_mode: str = "UK_REGULATORY_COMPLIANCE_FAILURE"


class FCARegistrationMissing(FCAComplianceError):
    """Raised when FCA-regulated entity deploys AI without registration."""
    failure_mode: str = "UK_FCA_REGISTRATION_MISSING"


class FCAConsumerDutyBreach(FCAComplianceError):
    """Raised when FCA Consumer Duty outcome not met."""
    failure_mode: str = "UK_FCA_CONSUMER_DUTY_BREACH"


# ---------------------------------------------------------------------------
# WQ-UNI-430: ControlViolationWriter integration
# ---------------------------------------------------------------------------

_fca_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_fca_violation(
    system_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for FCA compliance gaps (WQ-UNI-430)."""
    if not _fca_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040b",
        rule_id="uk-fca-ai-compliance-gap",
        actor_id=system_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns FCA AI compliance implementation; UCL-040b fires when AI system is deployed without required FCA registration or Consumer Duty assessment",
    )
    trace_id = f"uk-fca-violation-{uuid.uuid4().hex[:8]}"
    _fca_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_fca_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for FCA violations."""
    global _fca_control_writer
    _fca_control_writer = control_writer


def evaluate_fca_compliance(
    system_id: str,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> bool:
    """
    Evaluate FCA AI compliance posture for a system.

    Emits uk_fca_violation when:
      - System is deployed by FCA-regulated entity without AI registration, OR
      - Consumer Duty assessment not completed.

    Args:
        system_id: AI system identifier.
        control_writer: Optional ControlViolationWriter for OBEXGATE integration.

    Returns:
        True if compliant, False if violation emitted.
    """
    global _fca_control_writer
    if control_writer is not None:
        _fca_control_writer = control_writer

    detected_at = datetime.now(timezone.utc).isoformat()

    # Check FCA registration
    registration = _fca_registrations.get(system_id)
    if registration is None:
        _emit_fca_violation(
            system_id=system_id,
            violation_type="uk_fca_violation",
            detected_at=detected_at,
        )
        return False

    # Check Consumer Duty assessment exists
    assessment = _fca_consumer_duty_assessments.get(system_id)
    if assessment is None:
        _emit_fca_violation(
            system_id=system_id,
            violation_type="uk_fca_violation",
            detected_at=detected_at,
        )
        return False

    return True


# ---------------------------------------------------------------------------
# In-Memory Registration Store (for query operations)
# ---------------------------------------------------------------------------

_fca_registrations: Dict[str, FCAAIRegistrationRecord] = {}
_fca_consumer_duty_assessments: Dict[str, FCAConsumerDutyAssessment] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def register_fca_ai_system(
    system_id: str,
    fca_firm_reference: str,
    deployment_context: str,
    risk_classification: str,
    bias_assessment_ref: str,
    explainability_level: str,
    oversight_mechanism: str,
    registered_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> FCAAIRegistrationRecord:
    """
    Register an AI system with the FCA per FG21/1.

    Emits: uk_fca_ai_registration_recorded event to ImmutableEventLog.

    Args:
        system_id:              AI system being registered
        fca_firm_reference:     FCA firm reference number (FRN)
        deployment_context:     "credit_scoring" | "claims_handling" | "fraud_detection" | "other"
        risk_classification:    FCA risk tier: "low" | "medium" | "high"
        bias_assessment_ref:    Reference to bias assessment record
        explainability_level:   "high" | "medium" | "low"
        oversight_mechanism:     "human_in_loop" | "human_in_command" | "automated"
        registered_by:          FCA-regulated entity role
        trace_id:               Trace identifier for event log
        turn_number:            Turn number for event log
        sequence:               Sequence number for event log
        region:                 Region code (default "UK")
        jurisdiction:            Jurisdiction code (default "UK")

    Returns:
        FCAAIRegistrationRecord

    Raises:
        FCARegistrationMissing: If registration fails
    """
    registration_id = f"fca_reg_{uuid.uuid4().hex[:12]}"

    try:
        record = FCAAIRegistrationRecord(
            registration_id=registration_id,
            system_id=system_id,
            fca_firm_reference=fca_firm_reference,
            deployment_context=deployment_context,
            risk_classification=risk_classification,
            bias_assessment_ref=bias_assessment_ref,
            explainability_level=explainability_level,
            oversight_mechanism=oversight_mechanism,
            registered_at=datetime.now(timezone.utc).isoformat(),
            registered_by=registered_by,
        )
    except ValueError as exc:
        raise FCARegistrationMissing(
            f"FCA registration failed for system {system_id}: {exc}"
        ) from exc

    # Store for query operations
    _fca_registrations[system_id] = record

    # Emit event to ImmutableEventLog
    _emit_fca_registration_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    return record


def assess_consumer_duty(
    system_id: str,
    outcome_1_met: bool,
    outcome_2_met: bool,
    outcome_3_met: bool,
    outcome_4_met: bool,
    evidence_refs: tuple[str, ...],
    assessed_by: str,
    *,
    trace_id: str = "",
    turn_number: int = 0,
    sequence: int = 0,
    region: str = "UK",
    jurisdiction: str = "UK",
) -> FCAConsumerDutyAssessment:
    """
    Assess FCA Consumer Duty outcomes per PS21/21.

    Emits: uk_fca_consumer_duty_assessed event to ImmutableEventLog.

    Args:
        system_id:       AI system assessed
        outcome_1_met:   Products/services meet consumer needs
        outcome_2_met:   Price/value is fair
        outcome_3_met:   Consumer understanding supported
        outcome_4_met:   Consumer support adequate
        evidence_refs:   Evidence items supporting each outcome
        assessed_by:     Assessing role
        trace_id:        Trace identifier for event log
        turn_number:     Turn number for event log
        sequence:        Sequence number for event log
        region:          Region code (default "UK")
        jurisdiction:     Jurisdiction code (default "UK")

    Returns:
        FCAConsumerDutyAssessment

    Raises:
        FCAConsumerDutyBreach: If any required outcome is not met
    """
    assessment_id = f"fca_cd_{uuid.uuid4().hex[:12]}"

    # Check if all outcomes are met (required for compliance)
    all_met = outcome_1_met and outcome_2_met and outcome_3_met and outcome_4_met

    record = FCAConsumerDutyAssessment(
        assessment_id=assessment_id,
        system_id=system_id,
        outcome_1_met=outcome_1_met,
        outcome_2_met=outcome_2_met,
        outcome_3_met=outcome_3_met,
        outcome_4_met=outcome_4_met,
        evidence_refs=evidence_refs,
        assessed_at=datetime.now(timezone.utc).isoformat(),
    )

    # Store for query operations
    _fca_consumer_duty_assessments[system_id] = record

    # Emit event to ImmutableEventLog
    _emit_fca_consumer_duty_event(
        record=record,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
        region=region,
        jurisdiction=jurisdiction,
    )

    # Raise breach if outcomes not met
    if not all_met:
        raise FCAConsumerDutyBreach(
            f"FCA Consumer Duty breach for system {system_id}: not all outcomes met"
        )

    return record


def get_fca_registration(system_id: str) -> Optional[FCAAIRegistrationRecord]:
    """
    Retrieve FCA AI registration for a system.

    Args:
        system_id: AI system identifier

    Returns:
        FCAAIRegistrationRecord if registered, None otherwise
    """
    return _fca_registrations.get(system_id)


def get_fca_consumer_duty_assessment(system_id: str) -> Optional[FCAConsumerDutyAssessment]:
    """
    Retrieve FCA Consumer Duty assessment for a system.

    Args:
        system_id: AI system identifier

    Returns:
        FCAConsumerDutyAssessment if assessed, None otherwise
    """
    return _fca_consumer_duty_assessments.get(system_id)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_fca_registration_event(
    record: FCAAIRegistrationRecord,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_fca_ai_registration_recorded to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_fca_ai_registration_recorded"
    payload = {
        "registration_id": record.registration_id,
        "system_id": record.system_id,
        "fca_firm_reference": record.fca_firm_reference,
        "deployment_context": record.deployment_context,
        "risk_classification": record.risk_classification,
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


def _emit_fca_consumer_duty_event(
    record: FCAConsumerDutyAssessment,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
) -> str:
    """Emit uk_fca_consumer_duty_assessed to ImmutableEventLog."""
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "uk_fca_consumer_duty_assessed"
    payload = {
        "assessment_id": record.assessment_id,
        "system_id": record.system_id,
        "outcome_1_met": record.outcome_1_met,
        "outcome_2_met": record.outcome_2_met,
        "outcome_3_met": record.outcome_3_met,
        "outcome_4_met": record.outcome_4_met,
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

        # Try to get a default log path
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