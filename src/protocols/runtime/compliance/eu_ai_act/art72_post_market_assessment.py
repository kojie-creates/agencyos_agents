"""
WQ-UNI-3185 / WQ-UNI-3467 -- EU AI Act Article 72 Post-Market Assessment Engine.

Implements EU AI Act Article 72 post-market monitoring system adequacy assessment.
Emits ControlViolationRecord via ControlViolationWriter when a provider's
post-market monitoring system is inadequate relative to the system's risk
classification.

Governed artifact -- do not modify without architectural review.

Article 72 requires that providers of AI systems establish and document a
post-market monitoring system that is proportionate to the nature of the AI
system and its risk classification. Violations are emitted as
eu_ai_act_art72_post_market_assessment_violation.

WQ-UNI-3185 design reference: team/handoffs/WQ-UNI-3185_architect_design.md
WQ-UNI-3467 relocation reference: team/handoffs/WQ-UNI-3467_architect_design.md
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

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

try:
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
except ImportError:  # pragma: no cover
    IncidentResponseEngine = None  # type: ignore


# ---------------------------------------------------------------------------
# Core types -- frozen for determinism guarantee
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ART72PostMarketAssessmentInput:
    """
    Immutable input for an Article 72 post-market monitoring assessment.

    Fields:
        system_id:                Identifier of the AI system under assessment.
        risk_classification:      Risk class of the system:
                                  "minimal", "limited", "high-risk", "unacceptable".
        monitoring_plan_exists:   Whether a post-market monitoring plan exists.
        data_collection_active:   Whether data collection for monitoring is active.
        review_intervals_set:     Whether review intervals / cadence are defined.
        incident_feedback_loop:   Whether incidents feed back into monitoring.
    """
    system_id: str
    risk_classification: str
    monitoring_plan_exists: bool
    data_collection_active: bool
    review_intervals_set: bool
    incident_feedback_loop: bool


@dataclass(frozen=True)
class ART72PostMarketAssessment:
    """
    Immutable record of an Article 72 post-market monitoring assessment.

    Fields:
        passed:                   True if all obligations for the risk class are met.
        monitoring_plan_exists:   Whether a monitoring plan exists.
        data_collection_active:   Whether data collection is active.
        review_intervals_set:     Whether review intervals are defined.
        incident_feedback_loop:   Whether incident feedback loop is active.
        risk_classification:      Risk class of the system.
        gap_description:          What monitoring obligations are not met.
        detected_at:              ISO8601 UTC timestamp of detection.
    """
    passed: bool
    monitoring_plan_exists: bool
    data_collection_active: bool
    review_intervals_set: bool
    incident_feedback_loop: bool
    risk_classification: str
    gap_description: str
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class ART72PostMarketAssessmentEngine:
    """
    Assesses post-market monitoring compliance under EU AI Act Art. 72.

    Responsibilities:
      - check(): Evaluate all four Art. 72 obligation fields and determine
        whether the post-market monitoring system is compliant. Returns an
        ART72PostMarketAssessment. Emits ControlViolationRecord
        if monitoring is inadequate.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-3185 design reference: team/handoffs/WQ-UNI-3185_architect_design.md
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-025"  # Art. 72 post-market monitoring adequacy control

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def check(
        self,
        input_data: ART72PostMarketAssessmentInput,
    ) -> ART72PostMarketAssessment:
        """
        Check post-market monitoring compliance for an AI system.

        For high-risk systems, ALL four monitoring fields must be True
        (monitoring_plan_exists, data_collection_active, review_intervals_set,
        incident_feedback_loop).

        For limited/minimal risk systems, all fields that are provided are
        evaluated; only False fields are reported as gaps. A monitoring plan
        is always expected regardless of risk classification.

        Returns an ART72PostMarketAssessment. If the assessment
        does not pass, emits a ControlViolationRecord and returns an
        assessment with passed=False and a gap_description.

        Args:
            input_data: ART72PostMarketAssessmentInput with system and
                        monitoring fields.

        Returns:
            ART72PostMarketAssessment reflecting compliance.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        # Build gap list
        gaps: list[str] = []

        if not input_data.monitoring_plan_exists:
            gaps.append("no_monitoring_plan")

        if not input_data.data_collection_active:
            gaps.append("no_data_collection")

        if not input_data.review_intervals_set:
            gaps.append("no_review_intervals")

        if not input_data.incident_feedback_loop:
            gaps.append("no_incident_feedback_loop")

        # For high-risk systems all fields are mandatory
        is_high_risk = input_data.risk_classification == "high-risk"

        if is_high_risk:
            # Every gap is a hard requirement for high-risk
            pass
        else:
            # For minimal/limited: monitoring plan is always mandatory;
            # the other fields are still expected but reported as gaps
            # regardless. All non-passing assessments get violations
            # emitted when a control_writer is present.
            pass

        passed = len(gaps) == 0

        gap_description = "; ".join(gaps) if gaps else "all_obligations_met"

        if not passed and self._control_writer:
            self._emit_violation(
                system_id=input_data.system_id,
                gap_description=gap_description,
                detected_at=detected_at,
            )

        return ART72PostMarketAssessment(
            passed=passed,
            monitoring_plan_exists=input_data.monitoring_plan_exists,
            data_collection_active=input_data.data_collection_active,
            review_intervals_set=input_data.review_intervals_set,
            incident_feedback_loop=input_data.incident_feedback_loop,
            risk_classification=input_data.risk_classification,
            gap_description=gap_description,
            detected_at=detected_at,
        )

    def _emit_violation(
        self,
        system_id: str,
        gap_description: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 72 post-market monitoring adequacy gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art72_assessment",
            actor_id=system_id,
            violation_type="eu_ai_act_art72_post_market_assessment_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns -- implementation; ART-72 assessment engine emission",
        )
        trace_id = f"art72-assessment-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)
