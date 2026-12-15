"""
WQ-UNI-175 — EU AI Act Article 14 Human Oversight ControlViolationRecord Emission.

Implements EU AI Act Article 14 human oversight violation detection for high-risk
AI systems. Emits ControlViolationRecord via ControlViolationWriter when a human
oversight violation is detected.

Governed artifact — do not modify without architectural review.

Article 14 requires that high-risk AI systems be designed to allow human oversight
and that such oversight be obtained where required. Violations are emitted as
eu_ai_act_art14_human_oversight_violation.

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §7
WQ-UNI-208 relationship: WQ-UNI-208 implements the operational event stream;
this module provides the structured governance-plane violation record.
Both systems coexist — WQ-UNI-208 events are not replaced by these records.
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
class HumanOversightAssessment:
    """
    Immutable record of a human oversight assessment for an AI system decision.

    Fields:
        decision_id:           The AI system decision that required human oversight.
        oversight_mode:       "human_in_the_loop" or "human_on_the_loop".
        oversight_was_obtained: False if human oversight was required but not obtained.
        gap_description:      What oversight step was missing.
        blocked:              True if the action was blocked due to this violation.
        detected_at:          ISO8601 UTC timestamp of detection.
    """
    decision_id: str
    oversight_mode: str
    oversight_was_obtained: bool
    gap_description: str
    blocked: bool
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART14HumanOversightEngine:
    """
    Assesses human oversight compliance for high-risk AI systems under EU AI Act Art. 14.

    Responsibilities:
      - verify_oversight_obtained(): Verify human oversight was obtained for a decision.
        Returns True if oversight was obtained; emits ControlViolationRecord and
        returns False if not.
      - assess_oversight_mode():   Assess whether the correct oversight mode was applied.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §7
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-022"  # Art. 14 human oversight control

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
        decision_id: str,
        oversight_mode: str,
        oversight_was_obtained: bool,
        gap_description: str,
        blocked: bool,
        actor_id: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 14 human oversight gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art14",
            actor_id=actor_id,
            violation_type="eu_ai_act_art14_human_oversight_violation",
            detected_at=detected_at,
            blocked=blocked,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-14 engine emission",
        )
        trace_id = f"art14-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def verify_oversight_obtained(
        self,
        decision_id: str,
        oversight_mode: str,
        oversight_was_obtained: bool,
        gap_description: str,
        blocked: bool,
        actor_id: str = "",
    ) -> bool:
        """
        Verify human oversight was obtained for a decision.

        Returns True if oversight_was_obtained is True (oversight was obtained).
        Returns False and emits a ControlViolationRecord if oversight was required
        but not obtained.

        Args:
            decision_id:             The AI system decision that required oversight.
            oversight_mode:          "human_in_the_loop" or "human_on_the_loop".
            oversight_was_obtained:   False if human oversight was required but not obtained.
            gap_description:         What oversight step was missing.
            blocked:                 True if this violation blocked the action.
            actor_id:                System or actor that generated the violation.

        Returns:
            True if oversight was obtained; False if a violation was detected and emitted.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        if not oversight_was_obtained and self._control_writer:
            self._emit_violation(
                decision_id=decision_id,
                oversight_mode=oversight_mode,
                oversight_was_obtained=oversight_was_obtained,
                gap_description=gap_description,
                blocked=blocked,
                actor_id=actor_id or decision_id,
                detected_at=detected_at,
            )

        return oversight_was_obtained

    def assess_oversight_mode(
        self,
        decision_id: str,
        required_mode: str,
        applied_mode: str,
        actor_id: str = "",
    ) -> bool:
        """
        Assess whether the correct human oversight mode was applied.

        Returns True if required_mode == applied_mode (correct oversight mode).
        Returns False and emits a ControlViolationRecord if modes don't match.

        Args:
            decision_id:   The AI system decision that required oversight.
            required_mode: The required oversight mode ("human_in_the_loop" or "human_on_the_loop").
            applied_mode:  The oversight mode that was actually applied.
            actor_id:      System or actor that generated the violation.

        Returns:
            True if correct mode was applied; False if a violation was detected and emitted.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        mode_compliant = required_mode == applied_mode

        if not mode_compliant and self._control_writer:
            gap_description = (
                f"oversight_mode_mismatch: required={required_mode}, applied={applied_mode}"
            )
            self._emit_violation(
                decision_id=decision_id,
                oversight_mode=required_mode,
                oversight_was_obtained=False,
                gap_description=gap_description,
                blocked=False,
                actor_id=actor_id or decision_id,
                detected_at=detected_at,
            )

        return mode_compliant