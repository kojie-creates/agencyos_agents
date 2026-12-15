"""
WQ-289 — Closed-Loop Governance Feedback Engine.

Main engine that:
  1. Ingests ExecutionOutcomeRecords from WQ-285's OutcomeStore
  2. Updates per-(org, workflow) risk scores dynamically
  3. Stores GovernanceFeedbackEvent records
  4. Emits feedback signals to the monitoring pipeline
  5. Triggers re-evaluation of affected workflows via the MonitorLoop

All scoring is advisory. Rules are never modified by this engine.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Callable, List, Optional

from src.protocols.runtime.enforcement.outcome_store import OutcomeStore
from src.protocols.runtime.enforcement.verification_schema import (
    ExecutionOutcomeRecord,
    VerificationStatus,
)

from .feedback_schema import (
    FeedbackStore,
    GovernanceFeedbackEvent,
    FeedbackSignalKind,
    RiskLevel,
    RiskScore,
)


# Risk score delta constants (advisory, not rule changes)
_DELTA_MISMATCH: float = 0.25       # +0.25 per confirmed mismatch
_DELTA_UNKNOWN: float = 0.05        # +0.05 per unknown outcome
_DELTA_UNKNOWN_STREAK: float = 0.15  # +0.15 when 3+ consecutive unknowns
_DELTA_CONFIRMED: float = -0.02      # -0.02 per confirmed outcome (floor 0.0)

# Score thresholds
_ESCALATION_THRESHOLD: float = 0.50  # Trigger re-evaluation signal at this level
_SCORE_FLOOR: float = 0.0
_SCORE_CAP: float = 1.0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FeedbackLoop:
    """
    Closed-loop governance feedback engine.

    Ingest execution outcomes from WQ-285's OutcomeStore, update dynamic
    risk scores, store feedback events, and trigger re-evaluation when needed.

    The engine is additive — it does not modify governance rules. All
    scoring and feedback signals are advisory to the governance engine.

    Usage::

        store = OutcomeStore()        # from WQ-285
        feedback_store = FeedbackStore()  # created by this engine
        engine = FeedbackLoop(
            outcome_store=store,
            feedback_store=feedback_store,
        )

        # Periodically ingest new outcomes
        engine.ingest_all()
    """

    def __init__(
        self,
        outcome_store: OutcomeStore,
        feedback_store: FeedbackStore,
        monitor_callback: Optional[
            Callable[[GovernanceFeedbackEvent], None]
        ] = None,
    ) -> None:
        self._outcome_store = outcome_store
        self._feedback_store = feedback_store
        self._monitor_callback = monitor_callback  # called with each feedback event
        self._scores: dict[str, RiskScore] = {}  # key = f"{org_id}::{workflow_name}"
        self._unknown_streak: dict[str, int] = {}  # key = f"{org_id}::{workflow_name}"
        self._seen_outcome_ids: set[str] = set()  # guards against cross-call re-processing
        self._lock = threading.Lock()

    # -------------------------------------------------------------------------
    # Key generation
    # -------------------------------------------------------------------------

    @staticmethod
    def _score_key(org_id: str, workflow_name: str) -> str:
        return f"{org_id}::{workflow_name}"

    # -------------------------------------------------------------------------
    # Core ingestion
    # -------------------------------------------------------------------------

    def ingest_all(self) -> List[GovernanceFeedbackEvent]:
        """
        Ingest all unprocessed ExecutionOutcomeRecords from OutcomeStore.

        Calls ingest() for each record currently in the store.

        Returns:
            List of GovernanceFeedbackEvent emitted during this ingestion pass.
        """
        records = self._outcome_store.list_all()
        events = []
        for record in records:
            event = self._ingest_one(record)
            if event is not None:
                events.append(event)
        return events

    def _ingest_one(
        self,
        record: ExecutionOutcomeRecord,
    ) -> Optional[GovernanceFeedbackEvent]:
        """
        Ingest a single ExecutionOutcomeRecord, update risk score,
        store feedback event, and dispatch monitor callback if triggered.

        Returns:
            GovernanceFeedbackEvent if one was emitted, else None.
        """
        # Derive org_id and workflow_name from the record's source.
        # The record carries source, decision_id. We derive the key from
        # source which is set by the verification collector.
        # For unmatched records, use source as org_id placeholder and
        # derive workflow from decision_id.
        org_id, workflow_name = self._resolve_org_workflow(record)

        key = self._score_key(org_id, workflow_name)

        with self._lock:
            # Guard against cross-call re-processing of the same outcome_id
            if record.outcome_id in self._seen_outcome_ids:
                return None
            self._seen_outcome_ids.add(record.outcome_id)

            # Compute score delta and signal kind
            signal_kind, delta, reason = self._compute_feedback(
                record, self._unknown_streak.get(key, 0)
            )

            # Update streak tracking
            if record.verification_status == VerificationStatus.unknown:
                self._unknown_streak[key] = self._unknown_streak.get(key, 0) + 1
                # Apply streak bonus if threshold reached
                if self._unknown_streak[key] >= 3:
                    delta += _DELTA_UNKNOWN_STREAK
                    reason += " [3+ consecutive unknown outcomes]"
            else:
                self._unknown_streak[key] = 0

            # Update risk score
            score_changed, prev_score = self._update_score(key, org_id, workflow_name, delta, record)

            # Build feedback event (reads _scores — must remain inside lock)
            risk_level = self._current_level(key)
            re_eval = risk_level in (RiskLevel.HIGH, RiskLevel.CRITICAL)

            event = GovernanceFeedbackEvent(
                feedback_id=f"gf_{uuid.uuid4().hex[:16]}",
                org_id=org_id,
                workflow_name=workflow_name,
                decision_id=record.decision_id,
                signal_kind=signal_kind,
                risk_level=risk_level,
                risk_score=self._current_score(key),
                triggered_by_outcome_id=record.outcome_id,
                reason=reason,
                emitted_at=_utc_now(),
                re_evaluation_triggered=re_eval,
            )

        self._feedback_store.put(event)

        if self._monitor_callback is not None and re_eval:
            try:
                self._monitor_callback(event)
            except Exception:
                pass  # Fire-and-forget

        return event

    # -------------------------------------------------------------------------
    # Score management
    # -------------------------------------------------------------------------

    def _get_or_create_score(
        self,
        key: str,
        org_id: str,
        workflow_name: str,
    ) -> RiskScore:
        if key not in self._scores:
            self._scores[key] = RiskScore(
                org_id=org_id,
                workflow_name=workflow_name,
                score=0.0,
                level=RiskLevel.LOW,
            )
        return self._scores[key]

    def _current_score(self, key: str) -> float:
        return self._scores[key].score if key in self._scores else 0.0

    def _current_level(self, key: str) -> RiskLevel:
        return self._scores[key].level if key in self._scores else RiskLevel.LOW

    def _update_score(
        self,
        key: str,
        org_id: str,
        workflow_name: str,
        delta: float,
        record: ExecutionOutcomeRecord,
    ) -> tuple[bool, float]:
        prev_score = self._current_score(key)
        score = self._scores.get(key)
        if score is None:
            score = self._get_or_create_score(key, org_id, workflow_name)

        score.score = max(_SCORE_FLOOR, min(score.score + delta, _SCORE_CAP))
        score._recompute_level()
        score.last_updated_at = _utc_now()
        if record.outcome_id not in score.outcome_ids:
            score.outcome_ids.append(record.outcome_id)

        if record.verification_status == VerificationStatus.confirmed:
            score.confirmed_count += 1
        elif record.verification_status == VerificationStatus.mismatch:
            score.mismatch_count += 1
        elif record.verification_status == VerificationStatus.unknown:
            score.unknown_count += 1

        return prev_score != score.score, prev_score

    # -------------------------------------------------------------------------
    # Feedback computation
    # -------------------------------------------------------------------------

    def _compute_feedback(
        self,
        record: ExecutionOutcomeRecord,
        unknown_streak: int,
    ) -> tuple[FeedbackSignalKind, float, str]:
        """
        Compute the feedback signal kind, score delta, and reason.

        Returns (signal_kind, delta, reason).
        """
        status = record.verification_status

        if status == VerificationStatus.mismatch:
            return (
                FeedbackSignalKind.MISMATCH_DETECTED,
                _DELTA_MISMATCH,
                f"Confirmed mismatch: expected={record.expected_action!r}, "
                f"actual={record.actual_outcome!r}",
            )

        if status == VerificationStatus.unknown:
            # Streak bonus applied at ingestion level
            return (
                FeedbackSignalKind.PENDING_OUTCOME,
                _DELTA_UNKNOWN,
                f"Outcome unknown (source={record.source!r})",
            )

        # Confirmed
        return (
            FeedbackSignalKind.CONFIRMED_OUTCOME,
            _DELTA_CONFIRMED,
            f"Confirmed outcome matches expected: {record.expected_action!r}",
        )

    # -------------------------------------------------------------------------
    # Org/workflow resolution
    # -------------------------------------------------------------------------

    def _resolve_org_workflow(
        self,
        record: ExecutionOutcomeRecord,
    ) -> tuple[str, str]:
        """
        Resolve org_id and workflow_name from an ExecutionOutcomeRecord.

        We look up the decision_id in the event log to find org_id and
        workflow_name. If the decision cannot be resolved, we fall back
        to deriving from the decision_id pattern (gdec_{turn}_{seq}).

        Returns (org_id, workflow_name).
        """
        # Try to derive from decision_id — decision_id format: gdec_{turn}_{seq}
        # We don't have access to event_log here, so we fall back to
        # using source as org_id proxy and decision_id parts for workflow.
        parts = record.decision_id.split("_")
        workflow_name = f"workflow_{parts[1]}" if len(parts) >= 2 else "unknown"
        org_id = record.source or "unknown"

        # LIMITATION — source as org_id proxy:
        #   (a) record.source is used here as an org_id proxy. It is only as
        #       reliable as what VerificationCollector set at emit time (WQ-285).
        #       If VerificationCollector populated source with a system identifier
        #       rather than a true org_id, all scores for that org will be
        #       grouped under that system identifier instead of the real org.
        #   (b) The correct resolution path when an ImmutableEventLog is injected
        #       is to query the log by decision_id — exactly as WQ-285's
        #       VerificationCollector does — to retrieve the canonical org_id and
        #       workflow_name associated with that governance decision. Until an
        #       event_log dependency is wired into FeedbackLoop, this proxy remains
        #       a known approximation.

        # If we have an event_log injected (via configure), we could resolve properly.
        # For now, the OutcomeStore records are self-contained and include
        # what the VerificationCollector knew at emit time.
        return org_id, workflow_name

    # -------------------------------------------------------------------------
    # Public query API
    # -------------------------------------------------------------------------

    def get_score(self, org_id: str, workflow_name: str) -> Optional[RiskScore]:
        """Return the current RiskScore for a given (org, workflow) pair.

        Returns None if no score has been recorded for this (org, workflow) pair.
        """
        key = self._score_key(org_id, workflow_name)
        with self._lock:
            return self._scores.get(key)

    def get_all_scores(self) -> List[RiskScore]:
        """Return all current risk scores."""
        with self._lock:
            return list(self._scores.values())

    def get_feedback_events(
        self,
        org_id: Optional[str] = None,
        decision_id: Optional[str] = None,
    ) -> List[GovernanceFeedbackEvent]:
        """
        Return feedback events, optionally filtered.

        Args:
            org_id:      If provided, only return events for this org.
            decision_id: If provided, only return events for this decision.
        """
        if decision_id is not None:
            return self._feedback_store.get_by_decision(decision_id)
        if org_id is not None:
            return self._feedback_store.get_by_org(org_id)
        return self._feedback_store.list_all()

    def get_triggered_events(self) -> List[GovernanceFeedbackEvent]:
        """Return all feedback events that triggered re-evaluation."""
        return self._feedback_store.get_triggered()