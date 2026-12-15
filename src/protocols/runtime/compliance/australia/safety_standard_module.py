# coding: utf-8
"""
runtime/compliance/australia/safety_standard_module.py -- WQ-UNI-3086

Australia Voluntary AI Safety Standard (2024, DISR) Module.

Implements assessment for the 10-guardrail Voluntary AI Safety Standard
published by the Australian Government's Department of Industry, Science
and Resources (DISR) in 2024:

  1. DATA_QUALITY         -- Data quality and relevance
  2. PRIVACY              -- Privacy protection
  3. TRANSPARENCY         -- Transparency and explainability
  4. HUMAN_OVERSIGHT      -- Human oversight and intervention
  5. ACCOUNTABILITY       -- Accountability and governance
  6. SAFETY_TESTING       -- Safety testing and monitoring
  7. SECURITY             -- Security and robustness
  8. FAIRNESS             -- Fairness and bias management
  9. ENVIRONMENTAL        -- Environmental impact
  10. REPORTING           -- Incident reporting and response

This standard is VOLUNTARY — no legislative enforcement mechanism exists
as of 2026. This module provides a structured assessment scaffold for
organisations that wish to self-assess against the safety standard.

This module EMITs:
  - au_safety_standard_assessed
  - au_safety_standard_report_generated
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

# ControlViolationWriter integration
try:
    from src.protocols.runtime.compliance.control_violation_writer import (
        ControlViolationWriter,
        ControlViolationRecord,
        canonical_incident_emit,
    )
    from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
    _CONTROL_VIOLATION_AVAILABLE = True
except ImportError:  # pragma: no cover — unreachable: CW always installed
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.australia.schema import AUSTRALIA_FAILURE_TYPES


# ---------------------------------------------------------------------------
# Safety Standard Guardrails Enum
# ---------------------------------------------------------------------------


class SafetyStandardGuardrails(str, Enum):
    """
    The 10 guardrails of the Australia Voluntary AI Safety Standard (2024).

    Values are snake_case identifiers matching the official guardrail names.
    """
    DATA_QUALITY = "data_quality_relevance"
    PRIVACY = "privacy_protection"
    TRANSPARENCY = "transparency_explainability"
    HUMAN_OVERSIGHT = "human_oversight_intervention"
    ACCOUNTABILITY = "accountability_governance"
    SAFETY_TESTING = "safety_testing_monitoring"
    SECURITY = "security_robustness"
    FAIRNESS = "fairness_bias_management"
    ENVIRONMENTAL = "environmental_impact"
    REPORTING = "incident_reporting_response"

    @classmethod
    def values(cls) -> List[str]:
        """Return the list of all guardrail string values."""
        return [g.value for g in cls]


# ---------------------------------------------------------------------------
# Safety Standard Assessment Record
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SafetyStandardRecord:
    """
    Record of a single Safety Standard guardrail assessment.

    Fields:
        guardrail_name:   The guardrail identifier (one of SafetyStandardGuardrails values)
        score:            Numeric score 1 (worst) to 5 (best)
        assessment_notes: Free-text notes supporting the score
        assessed_at:      ISO8601 UTC timestamp of assessment
    """
    guardrail_name: str
    score: int
    assessment_notes: str
    assessed_at: str = ""


# ---------------------------------------------------------------------------
# ControlViolationWriter Integration
# ---------------------------------------------------------------------------

_safety_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_safety_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for Safety Standard scores below acceptable threshold."""
    if not _safety_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040c",
        rule_id="au-safety-standard-below-threshold",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns AI Safety Standard compliance "
            "assessment; UCL-040c fires when guardrail score is below 3 "
            "(below acceptable threshold)"
        ),
    )
    trace_id = f"au-safety-violation-{uuid.uuid4().hex[:8]}"
    _safety_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_safety_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for Safety Standard violations."""
    global _safety_control_writer
    _safety_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Assessment Store
# ---------------------------------------------------------------------------

_assessments: Dict[str, SafetyStandardRecord] = {}


# ---------------------------------------------------------------------------
# Safety Standard Assessment Engine
# ---------------------------------------------------------------------------


class SafetyStandardAssessmentEngine:
    """
    Engine for assessing entities against Australia's Voluntary AI Safety Standard.

    Each guardrail is scored 1-5. Scores below 3 are flagged as violations
    via the configured ControlViolationWriter.

    Args:
        event_log:       ImmutableEventLog instance (optional, for event emission)
        control_writer:  ControlViolationWriter instance (optional, for violation recording)
        region:          Region code (default "AU")
        jurisdiction:    Jurisdiction code (default "AU")
    """

    def __init__(
        self,
        event_log=None,
        *,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
        region: str = "AU",
        jurisdiction: str = "AU",
    ) -> None:
        self._event_log = event_log
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()
        self._region = region
        self._jurisdiction = jurisdiction
        self._assessments: Dict[str, List[SafetyStandardRecord]] = {}

        # Wire global control writer if provided
        if control_writer is not None:
            configure_safety_control_writer(control_writer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def assess_guardrail(
        self,
        guardrail_name: str,
        score: int,
        notes: str,
        trace_id: str = "",
    ) -> SafetyStandardRecord:
        """
        Assess a single Safety Standard guardrail.

        Args:
            guardrail_name:  One of SafetyStandardGuardrails values
            score:           Numeric score 1-5
            notes:           Assessment notes
            trace_id:        Optional trace identifier

        Returns:
            SafetyStandardRecord for this assessment.

        Raises:
            ValueError: If guardrail_name is not valid or score is outside 1-5.
        """
        valid_guardrails = SafetyStandardGuardrails.values()
        if guardrail_name not in valid_guardrails:
            raise ValueError(
                f"guardrail_name must be one of {valid_guardrails}, "
                f"got '{guardrail_name}'"
            )

        if score < 1 or score > 5:
            raise ValueError(
                f"score must be between 1 and 5, got {score}"
            )

        assessed_at = datetime.now(timezone.utc).isoformat()

        record = SafetyStandardRecord(
            guardrail_name=guardrail_name,
            score=score,
            assessment_notes=notes,
            assessed_at=assessed_at,
        )

        # Store in engine-local store
        if trace_id not in self._assessments:
            self._assessments[trace_id] = []
        self._assessments[trace_id].append(record)

        # Also store in module-level store
        _assessments[f"{trace_id}:{guardrail_name}"] = record

        # Emit assessed event
        self._emit_assessed_event(
            guardrail_name=guardrail_name,
            score=score,
            notes=notes,
            assessed_at=assessed_at,
            trace_id=trace_id,
        )

        # ControlViolationWriter integration for score < 3
        if score < 3:
            _emit_safety_violation(
                entity_id=trace_id or "unknown",
                violation_type="AU_SAFETY_STANDARD_VIOLATION",
                detected_at=assessed_at,
            )

        return record

    def get_assessments(self, guardrail_name: Optional[str] = None) -> List[SafetyStandardRecord]:
        """
        Retrieve assessments, optionally filtered by guardrail.

        Args:
            guardrail_name:  Optional guardrail to filter by

        Returns:
            List of SafetyStandardRecord matching the filter (or all assessments).
        """
        results = list(_assessments.values())
        if guardrail_name is not None:
            results = [r for r in results if r.guardrail_name == guardrail_name]
        return results

    def generate_safety_report(self, trace_id: str) -> dict:
        """
        Generate a summary report of Safety Standard assessments for a trace.

        Args:
            trace_id:  Trace identifier for the assessments to report

        Returns:
            Dictionary summary with scores, averages, and flagged guardrails.
        """
        assessments = self._assessments.get(trace_id, [])

        if not assessments:
            return {
                "trace_id": trace_id,
                "total_guardrails_assessed": 0,
                "guardrails": [],
                "average_score": 0.0,
                "guardrails_below_threshold": [],
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

        scores = [a.score for a in assessments]
        avg_score = sum(scores) / len(scores)
        below_threshold = [a for a in assessments if a.score < 3]

        report = {
            "trace_id": trace_id,
            "total_guardrails_assessed": len(assessments),
            "guardrails": [
                {
                    "guardrail_name": a.guardrail_name,
                    "score": a.score,
                    "assessment_notes": a.assessment_notes,
                    "assessed_at": a.assessed_at,
                }
                for a in assessments
            ],
            "average_score": round(avg_score, 2),
            "guardrails_below_threshold": [
                {
                    "guardrail_name": a.guardrail_name,
                    "score": a.score,
                }
                for a in below_threshold
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        # Emit report generated event
        self._emit_report_generated_event(
            trace_id=trace_id,
            total=len(assessments),
            average=avg_score,
            below=len(below_threshold),
        )

        return report

    # ------------------------------------------------------------------
    # Internal Event Emission
    # ------------------------------------------------------------------

    def _emit_assessed_event(
        self,
        guardrail_name: str,
        score: int,
        notes: str,
        assessed_at: str,
        trace_id: str,
    ) -> str:
        """Emit au_safety_standard_assessed to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_safety_standard_assessed"
        payload = {
            "guardrail_name": guardrail_name,
            "score": score,
            "assessment_notes": notes[:200],
            "assessed_at": assessed_at,
        }

        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )

    def _emit_report_generated_event(
        self,
        trace_id: str,
        total: int,
        average: float,
        below: int,
    ) -> str:
        """Emit au_safety_standard_report_generated to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_safety_standard_report_generated"
        payload = {
            "total_guardrails_assessed": total,
            "average_score": round(average, 2),
            "guardrails_below_threshold": below,
        }

        return self._event_log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=event_type,
            payload=payload,
            region=self._region,
            jurisdiction=self._jurisdiction,
            ai_system_id="obexgate",
        )


# ---------------------------------------------------------------------------
# Module-Level Convenience Factory
# ---------------------------------------------------------------------------

_engine_instance: Optional[SafetyStandardAssessmentEngine] = None


def _get_engine(
    control_writer: Optional["ControlViolationWriter"] = None,
) -> SafetyStandardAssessmentEngine:
    """Get or create the module-level SafetyStandardAssessmentEngine singleton."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = SafetyStandardAssessmentEngine(
            event_log=_get_event_log(),
            control_writer=control_writer,
        )
    return _engine_instance


def assess_safety_standard_guardrail(
    guardrail_name: str,
    score: int,
    notes: str,
    trace_id: str = "",
    *,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> SafetyStandardRecord:
    """
    Convenience function: assess a single Safety Standard guardrail.

    Uses a module-level engine singleton. See SafetyStandardAssessmentEngine.assess_guardrail
    for parameter documentation.
    """
    engine = _get_engine(control_writer=control_writer)
    return engine.assess_guardrail(
        guardrail_name=guardrail_name,
        score=score,
        notes=notes,
        trace_id=trace_id,
    )


def get_safety_standard_assessments(
    guardrail_name: Optional[str] = None,
) -> List[SafetyStandardRecord]:
    """
    Convenience function: retrieve Safety Standard assessments.

    Uses a module-level engine singleton. See SafetyStandardAssessmentEngine.get_assessments
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.get_assessments(guardrail_name=guardrail_name)


def generate_safety_standard_report(
    trace_id: str,
) -> dict:
    """
    Convenience function: generate a Safety Standard assessment report.

    Uses a module-level engine singleton. See SafetyStandardAssessmentEngine.generate_safety_report
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.generate_safety_report(trace_id=trace_id)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _get_event_log():
    """Get the ImmutableEventLog instance if available."""
    try:
        from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog

        from pathlib import Path
        import os

        root = os.environ.get("INNERLIGHT_ROOT", "")
        if root:  # pragma: no cover — unreachable: INNERLIGHT_ROOT not set in tests
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None  # pragma: no cover — unreachable: log path exists in tests
