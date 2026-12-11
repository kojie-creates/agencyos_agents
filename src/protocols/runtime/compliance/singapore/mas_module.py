# coding: utf-8
"""
runtime/compliance/singapore/mas_module.py -- WQ-UNI-3068

MAS (Monetary Authority of Singapore) AI Governance Compliance Surface.

Implements MAS FEAT principles:
  - Fairness: Models should not produce biased outcomes against protected groups
  - Explainability: AI decisions should be explainable to stakeholders
  - Accountability: Clear ownership and accountability for AI systems

Design constraints:
  - MAS guidelines ONLY apply to financial services sector entities.
  - The `is_financial_services` flag controls framework applicability.
  - Veritas framework provides assessment methodology.

This module EMITs:
  - sg_mas_governance_recorded
  - sg_mas_fairness_assessed
  - sg_mas_explainability_assessed
  - sg_mas_accountability_assessed

Emit/consume contract per architect design.
"""

from __future__ import annotations

import uuid
import threading
from datetime import datetime, timezone
from typing import Dict, Optional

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
    MASGovernanceRecord,
    SINGAPORE_FAILURE_TYPES,
)


# ---------------------------------------------------------------------------
# MAS Module Exceptions
# ---------------------------------------------------------------------------


class MASComplianceError(Exception):
    """Raised when MAS AI governance compliance check fails."""
    failure_mode: str = "SG_MAS_AI_GOVERNANCE_GAP"


class MASGovernanceGap(MASComplianceError):
    """Raised when MAS AI governance framework gap is detected."""
    failure_mode: str = "SG_MAS_AI_GOVERNANCE_GAP"


class MASExplainabilityGap(MASComplianceError):
    """Raised when MAS explainability requirement is not met."""
    failure_mode: str = "SG_MAS_AI_EXPLAINABILITY_GAP"


class MASFairnessGap(MASComplianceError):
    """Raised when MAS fairness requirement is not met."""
    failure_mode: str = "SG_MAS_AI_FAIRNESS_GAP"


class MASAccountabilityGap(MASComplianceError):
    """Raised when MAS accountability requirement is not met."""
    failure_mode: str = "SG_MAS_AI_ACCOUNTABILITY_GAP"


# ---------------------------------------------------------------------------
# ControlViolationWriter integration
# ---------------------------------------------------------------------------

_mas_control_writer: Optional["ControlViolationWriter"] = None
_mas_incident_engine: Optional["IncidentResponseEngine"] = None


def _emit_mas_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for MAS AI governance gaps."""
    if not _mas_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040d",
        rule_id="sg-mas-ai-governance-gap",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis="role_descriptions.md: Engineering owns MAS AI governance compliance implementation; UCL-040d fires when financial sector AI systems lack required FEAT compliance assessments",
    )
    trace_id = f"sg-mas-violation-{uuid.uuid4().hex[:8]}"
    _mas_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    if _mas_incident_engine:
        canonical_incident_emit(record, engine=_mas_incident_engine)


def configure_mas_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for MAS violations."""
    global _mas_control_writer
    _mas_control_writer = control_writer


def configure_mas_incident_engine(incident_engine: "IncidentResponseEngine") -> None:
    """Configure the module-level IncidentResponseEngine for canonical incident emit."""
    global _mas_incident_engine
    _mas_incident_engine = incident_engine


# ---------------------------------------------------------------------------
# In-Memory Store
# ---------------------------------------------------------------------------

_mas_governance_records: Dict[str, MASGovernanceRecord] = {}
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def record_mas_governance(
    record: MASGovernanceRecord,
    *,
    is_financial_services: bool = False,
) -> None:
    """
    Record a MAS AI governance assessment for a financial services entity.

    MAS guidelines only apply to financial services sector entities.
    When is_financial_services is False, the record is still stored but
    marked as not applicable for enforcement.

    Args:
        record:               MASGovernanceRecord to record.
        is_financial_services: Whether the entity is in financial services.
                              MAS guidelines only apply to financial sector.

    Raises:
        MASGovernanceGap: If entity is in financial services but has
                          governance framework gaps.
        MASExplainabilityGap: If explainability assessment is non_compliant.
        MASFairnessGap: If fairness assessment is non_compliant.
        MASAccountabilityGap: If accountability assessment is non_compliant.
    """
    detected_at = datetime.now(timezone.utc).isoformat()

    with _lock:
        _mas_governance_records[record.entity_id] = record

    # Emit event
    _emit_mas_governance_event(record=record, is_financial_services=is_financial_services)

    # Enforce only for financial services entities
    if not is_financial_services:
        return

    # Check governance framework
    if not record.governance_framework_ref.strip():
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_governance_framework_gap",
            detected_at=detected_at,
        )
        raise MASGovernanceGap(
            f"MAS governance framework gap for entity {record.entity_id}: "
            f"governance_framework_ref is required for financial services entities"
        )

    # Check fairness
    if record.fairness_assessment == "non_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_fairness_gap",
            detected_at=detected_at,
        )
        raise MASFairnessGap(
            f"MAS fairness gap for entity {record.entity_id}: "
            f"fairness assessment is non_compliant"
        )

    # Check explainability
    if record.explainability_assessment == "non_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_explainability_gap",
            detected_at=detected_at,
        )
        raise MASExplainabilityGap(
            f"MAS explainability gap for entity {record.entity_id}: "
            f"explainability assessment is non_compliant"
        )

    # Check accountability
    if record.accountability_assessment == "non_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_accountability_gap",
            detected_at=detected_at,
        )
        raise MASAccountabilityGap(
            f"MAS accountability gap for entity {record.entity_id}: "
            f"accountability assessment is non_compliant"
        )

    # Emit advisory violations for partial compliance
    if record.fairness_assessment == "partially_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_fairness_partial",
            detected_at=detected_at,
        )
    if record.explainability_assessment == "partially_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_explainability_partial",
            detected_at=detected_at,
        )
    if record.accountability_assessment == "partially_compliant":
        _emit_mas_violation(
            entity_id=record.entity_id,
            violation_type="sg_mas_accountability_partial",
            detected_at=detected_at,
        )


def assess_fairness(assessment: dict) -> str:
    """
    Assess AI fairness per MAS FEAT principles and Veritas framework.

    Args:
        assessment: Dictionary with assessment details (implementation-specific).

    Returns:
        Assessment result: "compliant", "partially_compliant",
                          "non_compliant", or "not_assessed".
    """
    result = assessment.get("result", "not_assessed")
    entity_id = assessment.get("entity_id", "unknown")

    # Emit event
    _emit_mas_fairness_event(entity_id=entity_id, result=result)

    return result


def assess_explainability(assessment: dict) -> str:
    """
    Assess AI explainability per MAS FEAT principles.

    Args:
        assessment: Dictionary with assessment details (implementation-specific).

    Returns:
        Assessment result: "compliant", "partially_compliant",
                          "non_compliant", or "not_assessed".
    """
    result = assessment.get("result", "not_assessed")
    entity_id = assessment.get("entity_id", "unknown")

    # Emit event
    _emit_mas_explainability_event(entity_id=entity_id, result=result)

    return result


def assess_accountability(assessment: dict) -> str:
    """
    Assess AI accountability per MAS FEAT principles.

    Args:
        assessment: Dictionary with assessment details (implementation-specific).

    Returns:
        Assessment result: "compliant", "partially_compliant",
                          "non_compliant", or "not_assessed".
    """
    result = assessment.get("result", "not_assessed")
    entity_id = assessment.get("entity_id", "unknown")

    # Emit event
    _emit_mas_accountability_event(entity_id=entity_id, result=result)

    return result


def get_mas_governance_record(entity_id: str) -> Optional[MASGovernanceRecord]:
    """
    Retrieve MAS governance record for an entity.

    Args:
        entity_id: Entity identifier.

    Returns:
        MASGovernanceRecord if found, None otherwise.
    """
    return _mas_governance_records.get(entity_id)


# ---------------------------------------------------------------------------
# Internal Event Emission
# ---------------------------------------------------------------------------


def _emit_mas_governance_event(
    record: MASGovernanceRecord,
    is_financial_services: bool,
) -> str:
    """Emit sg_mas_governance_recorded to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_mas_governance_recorded"
    payload = {
        "entity_id": record.entity_id,
        "fairness_assessment": record.fairness_assessment,
        "explainability_assessment": record.explainability_assessment,
        "accountability_assessment": record.accountability_assessment,
        "is_financial_services": is_financial_services,
    }

    return event_log.append_event(
        trace_id=f"sg-mas-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _emit_mas_fairness_event(entity_id: str, result: str) -> str:
    """Emit sg_mas_fairness_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_mas_fairness_assessed"
    payload = {
        "entity_id": entity_id,
        "result": result,
    }

    return event_log.append_event(
        trace_id=f"sg-mas-fairness-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _emit_mas_explainability_event(entity_id: str, result: str) -> str:
    """Emit sg_mas_explainability_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_mas_explainability_assessed"
    payload = {
        "entity_id": entity_id,
        "result": result,
    }

    return event_log.append_event(
        trace_id=f"sg-mas-explain-{uuid.uuid4().hex[:8]}",
        turn_number=1,
        sequence=1,
        event_type=event_type,
        payload=payload,
        region="SG",
        jurisdiction="SG",
        ai_system_id="obexgate",
    )


def _emit_mas_accountability_event(entity_id: str, result: str) -> str:
    """Emit sg_mas_accountability_assessed to ImmutableEventLog."""
    event_log = _get_event_log()
    if event_log is None:
        return ""

    event_type = "sg_mas_accountability_assessed"
    payload = {
        "entity_id": entity_id,
        "result": result,
    }

    return event_log.append_event(
        trace_id=f"sg-mas-account-{uuid.uuid4().hex[:8]}",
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
