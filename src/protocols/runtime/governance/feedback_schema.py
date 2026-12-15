"""
WQ-289 — Closed-Loop Governance Feedback Engine.

Schema definitions for the feedback loop:
  - GovernanceFeedbackEvent: an advisory record emitted when execution
    outcomes indicate a governance gap or risk trend.
  - RiskScore: a dynamic per-(org, workflow) risk score updated as outcomes
    are ingested from WQ-285's OutcomeStore.
  - FeedbackSignal: the signal dispatched to the monitoring pipeline when
    re-evaluation should be triggered.

All scoring is advisory. No rule is modified by this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class FeedbackSignalKind(str, Enum):
    """
    Kind of feedback signal emitted by the feedback engine.

    Members RISK_ESCALATION and OUTCOME_ANOMALY are defined here as reserved
    placeholders for future use. They are not emitted by the current engine
    implementation. Do not remove them — downstream consumers and tests depend
    on their presence in the enum.
    """
    # Outcome-based signals
    MISMATCH_DETECTED = "mismatch_detected"       # Confirmed mismatch between expected and actual
    RISK_ESCALATION = "risk_escalation"           # RESERVED — not yet emitted; future: risk score crossed escalation threshold
    OUTCOME_ANOMALY = "outcome_anomaly"           # RESERVED — not yet emitted; future: unusual pattern of unknown outcomes
    RE_EVALUATION_TRIGGERED = "re_evaluation_triggered"  # Workflow flagged for re-evaluation

    # Informational signals (no re-evaluation trigger)
    CONFIRMED_OUTCOME = "confirmed_outcome"       # Confirmed outcome (low risk, informational)
    PENDING_OUTCOME = "pending_outcome"          # Outcome still pending (informational)


class RiskLevel(str, Enum):
    """Risk level for a governance risk score."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class GovernanceFeedbackEvent:
    """
    Immutable advisory record of a feedback signal.

    Emitted when execution outcomes from WQ-285 indicate that a governance
    decision should be re-evaluated. The signal is advisory — it does not
    modify rules or block workflows directly.

    Fields:
        feedback_id:      Unique identifier (uuid4).
        org_id:           Organisation identifier.
        workflow_name:    Workflow name this feedback applies to.
        decision_id:      Governance decision being reflected upon.
        signal_kind:      FeedbackSignalKind — type of feedback.
        risk_level:       RiskLevel at time of signal emission.
        risk_score:       Numeric risk score (0.0–1.0) at emission time.
        triggered_by_outcome_id: The ExecutionOutcomeRecord outcome_id that
                         triggered this feedback event.
        reason:           Human-readable explanation of why feedback was emitted.
        emitted_at:       ISO8601 UTC timestamp.
        re_evaluation_triggered: True if this signal should trigger workflow re-evaluation.
    """

    feedback_id: str
    org_id: str
    workflow_name: str
    decision_id: str
    signal_kind: FeedbackSignalKind
    risk_level: RiskLevel
    risk_score: float
    triggered_by_outcome_id: str
    reason: str
    emitted_at: str
    re_evaluation_triggered: bool = False

    def to_dict(self) -> dict:
        return {
            "feedback_id": self.feedback_id,
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "decision_id": self.decision_id,
            "signal_kind": self.signal_kind.value,
            "risk_level": self.risk_level.value,
            "risk_score": self.risk_score,
            "triggered_by_outcome_id": self.triggered_by_outcome_id,
            "reason": self.reason,
            "emitted_at": self.emitted_at,
            "re_evaluation_triggered": self.re_evaluation_triggered,
        }


@dataclass
class RiskScore:
    """
    Dynamic risk score for a given (org, workflow) pair.

    Updated continuously as execution outcomes from WQ-285 are ingested.
    The score starts at 0.0 and accumulates based on:
      - Confirmed mismatches: +0.25 per mismatch
      - Unknown outcomes: +0.05 per unknown (with 3+ consecutive unknown → +0.15)
      - Confirmed outcomes: -0.02 per confirmed (floor 0.0)

    The score is advisory and does not modify governance rules. It feeds into
    the monitoring pipeline to trigger re-evaluation of affected workflows.

    Fields:
        org_id:           Organisation identifier.
        workflow_name:    Workflow name.
        score:            Numeric score in 0.0–1.0 range.
        level:            RiskLevel derived from score.
        mismatch_count:   Total confirmed mismatches seen.
        unknown_count:    Total unknown outcomes seen.
        confirmed_count:  Total confirmed outcomes seen.
        last_updated_at:  ISO8601 UTC timestamp of last score update.
        outcome_ids:      List of outcome_ids considered in current score.
    """

    org_id: str
    workflow_name: str
    score: float = 0.0
    level: RiskLevel = RiskLevel.LOW
    mismatch_count: int = 0
    unknown_count: int = 0
    confirmed_count: int = 0
    last_updated_at: str = ""
    outcome_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "org_id": self.org_id,
            "workflow_name": self.workflow_name,
            "score": round(self.score, 6),
            "level": self.level.value,
            "mismatch_count": self.mismatch_count,
            "unknown_count": self.unknown_count,
            "confirmed_count": self.confirmed_count,
            "last_updated_at": self.last_updated_at,
            "outcome_ids": list(self.outcome_ids),
        }

    def _recompute_level(self) -> None:
        """Derive RiskLevel from score."""
        if self.score >= 0.75:
            self.level = RiskLevel.CRITICAL
        elif self.score >= 0.50:
            self.level = RiskLevel.HIGH
        elif self.score >= 0.25:
            self.level = RiskLevel.MEDIUM
        else:
            self.level = RiskLevel.LOW


@dataclass
class FeedbackStore:
    """
    In-memory store for GovernanceFeedbackEvent instances.

    Provides write, lookup by decision_id, and full listing.
    Thread-safe. Intended for short-term accumulation; no disk persistence.
    """

    def __init__(self) -> None:
        self._events: List[GovernanceFeedbackEvent] = []
        self._lock = __import__("threading").Lock()

    def put(self, event: GovernanceFeedbackEvent) -> None:
        with self._lock:
            self._events.append(event)

    def get_by_decision(self, decision_id: str) -> List[GovernanceFeedbackEvent]:
        with self._lock:
            return [e for e in self._events if e.decision_id == decision_id]

    def list_all(self) -> List[GovernanceFeedbackEvent]:
        with self._lock:
            return list(self._events)

    def get_by_org(self, org_id: str) -> List[GovernanceFeedbackEvent]:
        with self._lock:
            return [e for e in self._events if e.org_id == org_id]

    def get_triggered(self) -> List[GovernanceFeedbackEvent]:
        """Return all feedback events where re_evaluation_triggered is True."""
        with self._lock:
            return [e for e in self._events if e.re_evaluation_triggered]