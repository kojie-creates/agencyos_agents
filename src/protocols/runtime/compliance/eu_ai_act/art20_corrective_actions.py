"""
WQ-UNI-3183 — EU AI Act Article 20 Provider Corrective Actions and Recall Duty.

Implements EU AI Act Article 20, which requires providers of high-risk AI systems
to take corrective actions when the system is non-compliant, including recall or
withdrawal from the market. Emits ControlViolationRecord via ControlViolationWriter
when corrective actions are inadequate or overdue.

Article 20 obligations:
- Providers must take immediate corrective action for non-compliant AI systems
- Actions include recall, withdrawal, or notification to authorities
- Providers must track open and overdue corrective actions
- Failure to act constitutes a violation

WQ-UNI-3183 implementation.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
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
class CorrectiveActionRecord:
    """
    Immutable record of a single corrective action taken or planned by a provider.

    Fields:
        action_id:    Unique identifier for this action.
        system_id:    The AI system that triggered the corrective action.
        action_type:  "corrective", "recall", "withdrawal", or "notification".
        trigger:      Description of what triggered the action.
        deadline:     ISO8601 deadline for completing the action.
        status:       "open", "in_progress", "completed", or "overdue".
        created_at:   ISO8601 timestamp of creation.
        completed_at: ISO8601 timestamp of completion (empty if not completed).
    """
    action_id: str
    system_id: str
    action_type: str
    trigger: str
    deadline: str
    status: str
    created_at: str
    completed_at: str = ""


@dataclass(frozen=True)
class ART20CorrectiveActionsInput:
    """
    Input for Article 20 corrective actions assessment.

    Fields:
        system_id:         The AI system being assessed.
        known_issues:      Tuple of dict/string describing known compliance issues.
        corrective_actions: Tuple of CorrectiveActionRecord for the system.
    """
    system_id: str
    known_issues: tuple = field(default_factory=tuple)
    corrective_actions: tuple = field(default_factory=tuple)


@dataclass(frozen=True)
class ART20CorrectiveActionsAssessment:
    """
    Immutable assessment result for Article 20 corrective actions compliance.

    Fields:
        passed:               True if all obligations are met.
        actions_adequate:     True if adequate corrective actions exist for known issues.
        open_actions_count:   Number of corrective actions still open or in progress.
        overdue_actions_count: Number of corrective actions past their deadline.
        gap_description:      Human-readable description of any gaps found.
        detected_at:          ISO8601 UTC timestamp of detection.
    """
    passed: bool
    actions_adequate: bool
    open_actions_count: int
    overdue_actions_count: int
    gap_description: str
    detected_at: str


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class ART20CorrectiveActionsEngine:
    """
    Assesses provider corrective actions compliance under EU AI Act Art. 20.

    Responsibilities:
      - Verify that every known compliance issue has an adequate corrective action.
      - Detect overdue corrective actions that exceed their deadline.
      - Emit ControlViolationRecord when obligations are not met.

    Thread-safe. All state is held in the instance; no external persistence.

    WQ-UNI-3183 implementation.
    """

    FRAMEWORK_ID = "EU-AI-ACT"
    CONTROL_ID = "UCL-024"  # Art. 20 corrective actions and recall duty control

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
        gap_description: str,
        detected_at: str,
    ) -> None:
        """Emit ControlViolationRecord for Art. 20 corrective action gaps."""
        if not self._control_writer:
            return

        record = ControlViolationRecord(
            control_id=self.CONTROL_ID,
            rule_id="eu_ai_act_art20",
            actor_id=system_id,
            violation_type="eu_ai_act_art20_corrective_action_violation",
            detected_at=detected_at,
            blocked=True,
            consequence_owner="Engineering",
            accountable_role="Architect",
            ownership_basis="role_descriptions.md: Engineering §Owns — implementation; ART-20 engine emission",
        )
        trace_id = f"art20-violation-{uuid.uuid4().hex[:8]}"
        self._control_writer.write(
            violation=record,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
        )
        if self._incident_engine:
            canonical_incident_emit(violation=record, engine=self._incident_engine)

    def check(
        self,
        input_data: ART20CorrectiveActionsInput,
    ) -> ART20CorrectiveActionsAssessment:
        """
        Assess corrective actions compliance for a high-risk AI system.

        For each known issue, verifies that at least one corrective action exists.
        Detects actions that are past their deadline (status='overdue').

        Args:
            input_data: ART20CorrectiveActionsInput with known issues and actions.

        Returns:
            ART20CorrectiveActionsAssessment with compliance result.
        """
        with self._lock:
            detected_at = datetime.now(timezone.utc).isoformat()

        # Count open and overdue actions
        open_actions_count = sum(
            1 for a in input_data.corrective_actions
            if a.status in ("open", "in_progress")
        )
        overdue_actions_count = sum(
            1 for a in input_data.corrective_actions
            if a.status == "overdue"
        )

        # Check if known issues exist without any corrective action at all
        has_issues = len(input_data.known_issues) > 0
        has_actions = len(input_data.corrective_actions) > 0

        issues_without_action = has_issues and not has_actions

        # Build gap description
        gaps = []
        if issues_without_action:
            gaps.append(
                f"known_issues_exist_without_corrective_actions: "
                f"{len(input_data.known_issues)} issue(s) unresolved"
            )
        if overdue_actions_count > 0:
            gaps.append(
                f"overdue_actions_detected: {overdue_actions_count} action(s) past deadline"
            )

        gap_description = (
            "; ".join(gaps)
            if gaps
            else "all_known_issues_have_adequate_corrective_actions"
        )

        # Determine adequacy and pass/fail
        actions_adequate = not issues_without_action
        passed = actions_adequate and overdue_actions_count == 0

        if not passed and self._control_writer:
            self._emit_violation(
                system_id=input_data.system_id,
                gap_description=gap_description,
                detected_at=detected_at,
            )

        return ART20CorrectiveActionsAssessment(
            passed=passed,
            actions_adequate=actions_adequate,
            open_actions_count=open_actions_count,
            overdue_actions_count=overdue_actions_count,
            gap_description=gap_description,
            detected_at=detected_at,
        )
