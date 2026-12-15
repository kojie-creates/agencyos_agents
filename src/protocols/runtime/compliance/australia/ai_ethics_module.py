# coding: utf-8
"""
runtime/compliance/australia/ai_ethics_module.py -- WQ-UNI-3071

Australia AI Ethics Principles (voluntary) Stub Module.

Implements the 8 voluntary AI Ethics Principles published by the Australian
Government's Department of Industry, Science and Resources (DISR):

  1. HUMAN_SOCIAL      -- Human, social and environmental wellbeing
  2. ENVIRONMENTAL     -- Environmental sustainability (separate principle)
  3. TRANSPARENCY      -- Transparency and explainability
  4. FAIRNESS          -- Fairness and non-discrimination
  5. ACCOUNTABILITY    -- Accountability and contestability
  6. PRIVACY           -- Privacy and security
  7. CONTESTABILITY    -- Contestability (individual right to challenge)
  8. HUMAN_CENTRED     -- Human-centred values

These principles are VOLUNTARY — no legislative enforcement mechanism exists
as of 2026.  This module provides a structured assessment scaffold for
organisations that wish to self-assess against the framework.

This module EMITs:
  - au_ai_ethics_principle_assessed
  - au_ai_ethics_report_generated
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
except ImportError:
    _CONTROL_VIOLATION_AVAILABLE = False
    ControlViolationWriter = None  # type: ignore
    ControlViolationRecord = None  # type: ignore

from src.protocols.runtime.compliance.australia.schema import AUSTRALIA_FAILURE_TYPES


# ---------------------------------------------------------------------------
# AI Ethics Principles Enum
# ---------------------------------------------------------------------------


class AIEthicsPrinciples(str, Enum):
    """
    The 8 voluntary AI Ethics Principles published by the Australian Government.

    Values are snake_case identifiers matching the official principle names.
    """
    HUMAN_SOCIAL = "human_social_wellbeing"
    ENVIRONMENTAL = "environmental_sustainability"
    TRANSPARENCY = "transparency_explainability"
    FAIRNESS = "fairness_non_discrimination"
    ACCOUNTABILITY = "accountability"
    PRIVACY = "privacy_security"
    CONTESTABILITY = "contestability"
    HUMAN_CENTRED = "human_centred_values"

    @classmethod
    def values(cls) -> List[str]:
        """Return the list of all principle string values."""
        return [p.value for p in cls]


# ---------------------------------------------------------------------------
# AI Ethics Record Schema Type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AIEthicsRecord:
    """
    Record of a single AI Ethics Principle assessment.

    Fields:
        principle_name:   The AI principle identifier (one of AIEthicsPrinciples values)
        score:            Numeric score 1 (worst) to 5 (best)
        assessment_notes: Free-text notes supporting the score
        assessed_at:      ISO8601 UTC timestamp of assessment
    """
    principle_name: str
    score: int
    assessment_notes: str
    assessed_at: str = ""


# ---------------------------------------------------------------------------
# ControlViolationWriter Integration
# ---------------------------------------------------------------------------

_ethics_control_writer: Optional["ControlViolationWriter"] = None
_incident_engine = None  # IncidentResponseEngine singleton


def _get_incident_engine():
    global _incident_engine
    if _incident_engine is None:
        from src.protocols.runtime.compliance.incident_response.engine import IncidentResponseEngine
        _incident_engine = IncidentResponseEngine()
    return _incident_engine


def _emit_ethics_violation(
    entity_id: str,
    violation_type: str,
    detected_at: str,
) -> None:
    """Emit ControlViolationRecord for AI Ethics scores below acceptable threshold."""
    if not _ethics_control_writer or not _CONTROL_VIOLATION_AVAILABLE:
        return

    record = ControlViolationRecord(
        control_id="UCL-040b",
        rule_id="au-ai-ethics-below-threshold",
        actor_id=entity_id,
        violation_type=violation_type,
        detected_at=detected_at,
        blocked=False,
        consequence_owner="Engineering",
        accountable_role="Engineering",
        ownership_basis=(
            "role_descriptions.md: Engineering owns AI Ethics compliance "
            "assessment; UCL-040b fires when principle score is below 3 "
            "(below acceptable threshold)"
        ),
    )
    trace_id = f"au-ethics-violation-{uuid.uuid4().hex[:8]}"
    _ethics_control_writer.write(
        violation=record,
        trace_id=trace_id,
        turn_number=1,
        sequence=1,
    )
    canonical_incident_emit(record, engine=_get_incident_engine())


def configure_ethics_control_writer(control_writer: "ControlViolationWriter") -> None:
    """Configure the module-level ControlViolationWriter for AI Ethics violations."""
    global _ethics_control_writer
    _ethics_control_writer = control_writer


# ---------------------------------------------------------------------------
# In-Memory Assessment Store
# ---------------------------------------------------------------------------

_assessments: Dict[str, AIEthicsRecord] = {}


# ---------------------------------------------------------------------------
# AI Ethics Assessment Engine
# ---------------------------------------------------------------------------


class AIEthicsAssessmentEngine:
    """
    Engine for assessing entities against Australia's 8 voluntary AI Ethics Principles.

    Each principle is scored 1-5.  Scores below 3 are flagged as violations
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
        region: str = "AU",
        jurisdiction: str = "AU",
    ) -> None:
        self._event_log = event_log
        self._control_writer = control_writer
        self._region = region
        self._jurisdiction = jurisdiction
        self._assessments: Dict[str, List[AIEthicsRecord]] = {}

        # Wire global control writer if provided
        if control_writer is not None:
            configure_ethics_control_writer(control_writer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def assess_principle(
        self,
        principle_name: str,
        score: int,
        notes: str,
        trace_id: str = "",
    ) -> AIEthicsRecord:
        """
        Assess a single AI Ethics principle.

        Args:
            principle_name:  One of AIEthicsPrinciples values
            score:           Numeric score 1-5
            notes:           Assessment notes
            trace_id:        Optional trace identifier

        Returns:
            AIEthicsRecord for this assessment.

        Raises:
            ValueError: If principle_name is not a valid principle or
                        score is outside 1-5.
        """
        valid_principles = AIEthicsPrinciples.values()
        if principle_name not in valid_principles:
            raise ValueError(
                f"principle_name must be one of {valid_principles}, "
                f"got '{principle_name}'"
            )

        if score < 1 or score > 5:
            raise ValueError(
                f"score must be between 1 and 5, got {score}"
            )

        assessed_at = datetime.now(timezone.utc).isoformat()

        record = AIEthicsRecord(
            principle_name=principle_name,
            score=score,
            assessment_notes=notes,
            assessed_at=assessed_at,
        )

        # Store in engine-local store
        if trace_id not in self._assessments:
            self._assessments[trace_id] = []
        self._assessments[trace_id].append(record)

        # Also store in module-level store
        _assessments[f"{trace_id}:{principle_name}"] = record

        # Emit principle assessed event
        self._emit_principle_assessed_event(
            principle_name=principle_name,
            score=score,
            notes=notes,
            assessed_at=assessed_at,
            trace_id=trace_id,
        )

        # ControlViolationWriter integration for score < 3
        if score < 3:
            _emit_ethics_violation(
                entity_id=trace_id or "unknown",
                violation_type="AU_AI_ETHICS_VIOLATION",
                detected_at=assessed_at,
            )

        return record

    def get_assessments(self, principle_name: Optional[str] = None) -> List[AIEthicsRecord]:
        """
        Retrieve assessments, optionally filtered by principle.

        Args:
            principle_name:  Optional principle to filter by

        Returns:
            List of AIEthicsRecord matching the filter (or all assessments).
        """
        results = list(_assessments.values())
        if principle_name is not None:
            results = [r for r in results if r.principle_name == principle_name]
        return results

    def generate_ethics_report(self, trace_id: str) -> dict:
        """
        Generate a summary report of AI Ethics assessments for a trace.

        Args:
            trace_id:  Trace identifier for the assessments to report

        Returns:
            Dictionary summary with scores, averages, and flagged principles.
        """
        assessments = self._assessments.get(trace_id, [])

        if not assessments:
            return {
                "trace_id": trace_id,
                "total_principles_assessed": 0,
                "principles": [],
                "average_score": 0.0,
                "principles_below_threshold": [],
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }

        scores = [a.score for a in assessments]
        avg_score = sum(scores) / len(scores)
        below_threshold = [a for a in assessments if a.score < 3]

        report = {
            "trace_id": trace_id,
            "total_principles_assessed": len(assessments),
            "principles": [
                {
                    "principle_name": a.principle_name,
                    "score": a.score,
                    "assessment_notes": a.assessment_notes,
                    "assessed_at": a.assessed_at,
                }
                for a in assessments
            ],
            "average_score": round(avg_score, 2),
            "principles_below_threshold": [
                {
                    "principle_name": a.principle_name,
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

    def _emit_principle_assessed_event(
        self,
        principle_name: str,
        score: int,
        notes: str,
        assessed_at: str,
        trace_id: str,
    ) -> str:
        """Emit au_ai_ethics_principle_assessed to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_ai_ethics_principle_assessed"
        payload = {
            "principle_name": principle_name,
            "score": score,
            "assessment_notes": notes[:200],  # truncate for log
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
        """Emit au_ai_ethics_report_generated to ImmutableEventLog."""
        if self._event_log is None:
            return ""

        event_type = "au_ai_ethics_report_generated"
        payload = {
            "total_principles_assessed": total,
            "average_score": round(average, 2),
            "principles_below_threshold": below,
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

_engine_instance: Optional[AIEthicsAssessmentEngine] = None


def _get_engine(
    control_writer: Optional["ControlViolationWriter"] = None,
) -> AIEthicsAssessmentEngine:
    """Get or create the module-level AIEthicsAssessmentEngine singleton."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = AIEthicsAssessmentEngine(
            event_log=_get_event_log(),
            control_writer=control_writer,
        )
    return _engine_instance


def assess_ai_ethics_principle(
    principle_name: str,
    score: int,
    notes: str,
    trace_id: str = "",
    *,
    control_writer: Optional["ControlViolationWriter"] = None,
) -> AIEthicsRecord:
    """
    Convenience function: assess a single AI Ethics principle.

    Uses a module-level engine singleton.  See AIEthicsAssessmentEngine.assess_principle
    for parameter documentation.
    """
    engine = _get_engine(control_writer=control_writer)
    return engine.assess_principle(
        principle_name=principle_name,
        score=score,
        notes=notes,
        trace_id=trace_id,
    )


def get_ai_ethics_assessments(
    principle_name: Optional[str] = None,
) -> List[AIEthicsRecord]:
    """
    Convenience function: retrieve AI Ethics assessments.

    Uses a module-level engine singleton.  See AIEthicsAssessmentEngine.get_assessments
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.get_assessments(principle_name=principle_name)


def generate_ai_ethics_report(
    trace_id: str,
) -> dict:
    """
    Convenience function: generate an AI Ethics assessment report.

    Uses a module-level engine singleton.  See AIEthicsAssessmentEngine.generate_ethics_report
    for parameter documentation.
    """
    engine = _get_engine()
    return engine.generate_ethics_report(trace_id=trace_id)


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
        if root:
            log_path = Path(root) / "runtime_state" / "event_log.jsonl"
        else:
            log_path = Path(__file__).resolve().parents[3] / "runtime_state" / "event_log.jsonl"

        if log_path.parent.exists():
            return ImmutableEventLog(log_path, enable_crypto=False)
    except Exception:  # pragma: no cover
        pass  # pragma: no cover
    return None
