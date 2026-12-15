"""
WQ-UNI-3182 — EU AI Act Article 4 AI Literacy enforcement engine.

Implements EU AI Act Article 4 AI literacy obligation. Providers and deployers
of AI systems must ensure that staff and other persons involved in the operation
and use of AI systems have a sufficient level of AI literacy.

Article 4 requires that organisations ensure AI literacy among relevant staff,
taking into account their technical knowledge, experience, education and training,
and the context of use of the AI system. Violations are emitted as
eu_ai_act_art4_ai_literacy_violation.

WQ-UNI-3182 design reference: team/handoffs/WQ-UNI-3182_architect_design.md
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
# Core types — frozen for determinism guarantee
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ART4AILiteracyInput:
    """
    Immutable input record for an AI literacy assessment under EU AI Act Art. 4.

    Fields:
        system_id:            Identifier of the AI system being assessed.
        staff_role:           Role of the staff member or group being assessed.
        literacy_criteria:    Tuple of literacy criteria expected to be met
                              (e.g. "understands_model_limitations",
                               "can_interpret_outputs", "knows_fallback_procedure").
        literacy_assessments: Tuple of bool values corresponding to each
                              literacy_criteria entry (True = criterion met).
        all_staff_trained:    Whether all relevant staff in this role have
                              completed required AI literacy training.
    """
    system_id: str
    staff_role: str
    literacy_criteria: tuple[str, ...]
    literacy_assessments: tuple[bool, ...]
    all_staff_trained: bool


@dataclass(frozen=True)
class ART4AILiteracyAssessment:
    """
    Immutable record of an AI literacy assessment under EU AI Act Art. 4.

    Fields:
        passed:             True if all literacy criteria are met and all staff
                            are trained.
        literacy_verified:  True if all individual literacy criteria are met.
        missing_criteria:   Tuple of literacy criteria that were not met.
        gap_description:    Human-readable description of the literacy gap.
        detected_at:        ISO8601 UTC timestamp of detection.
    """
    passed: bool
    literacy_verified: bool
    missing_criteria: tuple[str, ...]
    gap_description: str
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class ART4AILiteracyEngine:
    """
    Assesses AI literacy compliance under EU AI Act Art. 4.

    Responsibilities:
      - check(): Evaluate whether AI literacy criteria are met for a given
        system and staff role. Returns an ART4AILiteracyAssessment. Emits a
        ControlViolationRecord if literacy criteria are not met.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-3182 design reference: team/handoffs/WQ-UNI-3182_architect_design.md
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-023"  # Art. 4 AI literacy control

    def __init__(
        self,
        control_writer: Optional["ControlViolationWriter"] = None,
        incident_engine: Optional["IncidentResponseEngine"] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._control_writer = control_writer
        self._incident_engine = incident_engine or IncidentResponseEngine()

    def _emit_violation(
        self,
        system_id: str,
        staff_role: str,
        missing_criteria: tuple[str, ...],
        all_staff_trained: bool,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 4 AI literacy gaps."""
        if not self._control_writer:
            return

        gap_summary = "; ".join(missing_criteria) if missing_criteria else "no_criteria_supplied"
        if not all_staff_trained:
            gap_summary += "; staff_training_incomplete"

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art4",
            actor_id=system_id,
            violation_type="eu_ai_act_art4_ai_literacy_violation",
            detected_at=detected_at,
            blocked=False,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-4 engine emission",
        )
        trace_id = f"art4-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def check(self, input_data: ART4AILiteracyInput) -> ART4AILiteracyAssessment:
        """
        Evaluate AI literacy compliance for the given input data.

        Returns an ART4AILiteracyAssessment. If any literacy criteria are not met
        or not all staff are trained, emits a ControlViolationRecord and returns
        an assessment with passed=False.

        Args:
            input_data: An ART4AILiteracyInput containing system, role, criteria,
                        assessments, and training status.

        Returns:
            An ART4AILiteracyAssessment with passed=True if all criteria are met
            and all staff are trained; passed=False otherwise.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        missing_criteria: list[str] = []

        # Pair each criterion with its assessment
        for criterion, is_met in zip(input_data.literacy_criteria, input_data.literacy_assessments):
            if not is_met:
                missing_criteria.append(criterion)

        literacy_verified = len(missing_criteria) == 0
        all_trained = input_data.all_staff_trained
        passed = literacy_verified and all_trained

        gap_parts: list[str] = []
        if missing_criteria:
            gap_parts.append(f"missing_literacy_criteria: {', '.join(missing_criteria)}")
        if not all_trained:
            gap_parts.append("not_all_staff_trained")

        gap_description = "; ".join(gap_parts) if gap_parts else ""

        if not passed and self._control_writer:
            self._emit_violation(
                system_id=input_data.system_id,
                staff_role=input_data.staff_role,
                missing_criteria=tuple(missing_criteria),
                all_staff_trained=all_trained,
                detected_at=detected_at,
            )

        return ART4AILiteracyAssessment(
            passed=passed,
            literacy_verified=literacy_verified,
            missing_criteria=tuple(missing_criteria),
            gap_description=gap_description,
            detected_at=detected_at,
        )
