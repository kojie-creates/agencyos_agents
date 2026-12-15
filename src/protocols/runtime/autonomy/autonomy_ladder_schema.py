"""
WQ-UNI-064 — Autonomy Ladder Enforcement: Schema

Defines the schema for autonomy ladder state and transition records.

Autonomy ladder enforcement ensures:
  - Staged progression through autonomy levels
  - Evidence-based transitions (safety, performance)
  - No skipping of levels without explicit justification
  - Safe regression (fallback to lower autonomy)

Autonomy levels (0-5):
  - Level 0: Fully manual (human operates all functions)
  - Level 1: Assisted operation (AI suggests, human executes)
  - Level 2: Partial automation (AI executes specific tasks, human supervises)
  - Level 3: Conditional automation (AI operates autonomously with human fallback)
  - Level 4: High automation (AI handles most scenarios)
  - Level 5: Full automation (AI operates independently)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional


class AutonomyLevel(str, Enum):
    """
    Closed taxonomy of autonomy levels.

    Level 0 (MANUAL): Human operates all functions, no automation
    Level 1 (ASSISTED): AI suggests actions, human executes
    Level 2 (PARTIAL): AI executes specific tasks, human supervises
    Level 3 (CONDITIONAL): AI operates autonomously, human ready to intervene
    Level 4 (HIGH): AI handles most scenarios, human sets objectives
    Level 5 (FULL): AI operates independently, no human intervention needed
    """
    MANUAL = "level_0_manual"
    ASSISTED = "level_1_assisted"
    PARTIAL = "level_2_partial"
    CONDITIONAL = "level_3_conditional"
    HIGH = "level_4_high"
    FULL = "level_5_full"


AUTONOMY_LEVELS = frozenset({
    AutonomyLevel.MANUAL,
    AutonomyLevel.ASSISTED,
    AutonomyLevel.PARTIAL,
    AutonomyLevel.CONDITIONAL,
    AutonomyLevel.HIGH,
    AutonomyLevel.FULL,
})

# Level ordering for progression validation
LEVEL_ORDER = {
    AutonomyLevel.MANUAL: 0,
    AutonomyLevel.ASSISTED: 1,
    AutonomyLevel.PARTIAL: 2,
    AutonomyLevel.CONDITIONAL: 3,
    AutonomyLevel.HIGH: 4,
    AutonomyLevel.FULL: 5,
}


class TransitionType(str, Enum):
    """
    Types of autonomy level transitions.

    PROGRESSION: Moving to higher autonomy (requires evidence)
    REGRESSION: Moving to lower autonomy (safe fallback)
    EMERGENCY_REGRESSION: Urgent fallback due to safety concern
    MAINTAINED: Staying at same level (periodic validation)
    """
    PROGRESSION = "progression"
    REGRESSION = "regression"
    EMERGENCY_REGRESSION = "emergency_regression"
    MAINTAINED = "maintained"


TRANSITION_TYPES = frozenset({
    TransitionType.PROGRESSION,
    TransitionType.REGRESSION,
    TransitionType.EMERGENCY_REGRESSION,
    TransitionType.MAINTAINED,
})


@dataclass(frozen=True)
class LadderState:
    """
    Immutable record of current autonomy ladder state.

    Fields:
        state_id: Unique identifier
        system_id: System being tracked
        current_level: Current autonomy level
        achieved_at: ISO8601 timestamp when level was achieved
        achieved_by: Actor/entity that authorized the transition
        evidence_summary: Summary of evidence supporting current level
        performance_metrics: Key performance indicators at current level
        safety_incidents: Count of safety incidents at current level
        authorized_by: Human authority who approved (if applicable)
    """
    state_id: str
    system_id: str
    current_level: AutonomyLevel
    achieved_at: str
    achieved_by: str
    evidence_summary: str
    performance_metrics: Dict[str, Any]
    safety_incidents: int
    authorized_by: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "state_id": self.state_id,
            "system_id": self.system_id,
            "current_level": self.current_level.value,
            "achieved_at": self.achieved_at,
            "achieved_by": self.achieved_by,
            "evidence_summary": self.evidence_summary,
            "performance_metrics": self.performance_metrics,
            "safety_incidents": self.safety_incidents,
            "authorized_by": self.authorized_by,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LadderState":
        """Create LadderState from dict."""
        return cls(
            state_id=data["state_id"],
            system_id=data["system_id"],
            current_level=AutonomyLevel(data["current_level"]),
            achieved_at=data["achieved_at"],
            achieved_by=data["achieved_by"],
            evidence_summary=data["evidence_summary"],
            performance_metrics=data.get("performance_metrics", {}),
            safety_incidents=data.get("safety_incidents", 0),
            authorized_by=data.get("authorized_by"),
        )


@dataclass(frozen=True)
class TransitionRecord:
    """
    Immutable record of an autonomy level transition.

    Fields:
        transition_id: Unique identifier
        system_id: System undergoing transition
        from_level: Previous autonomy level
        to_level: New autonomy level
        transition_type: Type of transition (progression/regression/etc)
        transition_reason: Justification for the transition
        evidence_provided: List of evidence items supporting transition
        transitioned_at: ISO8601 timestamp
        transitioned_by: Actor performing transition
        authorized_by: Human authority approval (required for progression)
        safety_gate_passed: Whether safety gate validation passed
        performance_threshold_met: Whether performance thresholds were met
        rejection_reason: Optional reason if transition was rejected
    """
    transition_id: str
    system_id: str
    from_level: AutonomyLevel
    to_level: AutonomyLevel
    transition_type: TransitionType
    transition_reason: str
    evidence_provided: List[str]
    transitioned_at: str
    transitioned_by: str
    authorized_by: Optional[str] = None
    safety_gate_passed: bool = True
    performance_threshold_met: bool = True
    rejection_reason: Optional[str] = None

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "transition_id": self.transition_id,
            "system_id": self.system_id,
            "from_level": self.from_level.value,
            "to_level": self.to_level.value,
            "transition_type": self.transition_type.value,
            "transition_reason": self.transition_reason,
            "evidence_provided": self.evidence_provided,
            "transitioned_at": self.transitioned_at,
            "transitioned_by": self.transitioned_by,
            "authorized_by": self.authorized_by,
            "safety_gate_passed": self.safety_gate_passed,
            "performance_threshold_met": self.performance_threshold_met,
            "rejection_reason": self.rejection_reason,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TransitionRecord":
        """Create TransitionRecord from dict."""
        return cls(
            transition_id=data["transition_id"],
            system_id=data["system_id"],
            from_level=AutonomyLevel(data["from_level"]),
            to_level=AutonomyLevel(data["to_level"]),
            transition_type=TransitionType(data["transition_type"]),
            transition_reason=data["transition_reason"],
            evidence_provided=data.get("evidence_provided", []),
            transitioned_at=data["transitioned_at"],
            transitioned_by=data["transitioned_by"],
            authorized_by=data.get("authorized_by"),
            safety_gate_passed=data.get("safety_gate_passed", True),
            performance_threshold_met=data.get("performance_threshold_met", True),
            rejection_reason=data.get("rejection_reason"),
        )


@dataclass(frozen=True)
class LadderTransitionReport:
    """
    Aggregated report of autonomy ladder transitions.

    Fields:
        report_id: Unique identifier
        generated_at: ISO8601 timestamp
        system_id: System being reported on
        current_level: Current autonomy level
        total_transitions: Total number of transitions
        progressions: Count of upward transitions
        regressions: Count of downward transitions
        emergency_regressions: Count of emergency fallbacks
        rejected_transitions: Count of rejected transition attempts
        transition_history: List of transition records
        average_time_at_level: Average time spent at each level (days)
    """
    report_id: str
    generated_at: str
    system_id: str
    current_level: AutonomyLevel
    total_transitions: int
    progressions: int
    regressions: int
    emergency_regressions: int
    rejected_transitions: int
    transition_history: List[TransitionRecord]
    average_time_at_level: Dict[str, float]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at,
            "system_id": self.system_id,
            "current_level": self.current_level.value,
            "total_transitions": self.total_transitions,
            "progressions": self.progressions,
            "regressions": self.regressions,
            "emergency_regressions": self.emergency_regressions,
            "rejected_transitions": self.rejected_transitions,
            "transition_history": [t.to_dict() for t in self.transition_history],
            "average_time_at_level": self.average_time_at_level,
        }


@dataclass(frozen=True)
class TransitionRejection:
    """
    Record of a rejected transition attempt.

    Fields:
        rejection_id: Unique identifier
        system_id: System attempting transition
        requested_from_level: Level transitioning from
        requested_to_level: Level transitioning to
        rejection_reason: Why the transition was rejected
        rejected_at: ISO8601 timestamp
        rejected_by: Actor performing rejection
        missing_requirements: List of unmet requirements
    """
    rejection_id: str
    system_id: str
    requested_from_level: AutonomyLevel
    requested_to_level: AutonomyLevel
    rejection_reason: str
    rejected_at: str
    rejected_by: str
    missing_requirements: List[str]

    def to_dict(self) -> dict:
        """Return plain-dict representation for JSON serialization."""
        return {
            "rejection_id": self.rejection_id,
            "system_id": self.system_id,
            "requested_from_level": self.requested_from_level.value,
            "requested_to_level": self.requested_to_level.value,
            "rejection_reason": self.rejection_reason,
            "rejected_at": self.rejected_at,
            "rejected_by": self.rejected_by,
            "missing_requirements": self.missing_requirements,
        }
