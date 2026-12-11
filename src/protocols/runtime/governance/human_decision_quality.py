"""
WQ-315 — Human Decision Quality & Reliability Monitoring.

Monitors the quality of human approvals and overrides to ensure they are
meaningful, not rubber-stamped. Tracks per-actor override patterns, detects
low-quality decision behavior, and computes a reliability score.

Also detects approval theater — patterns suggesting human approval did not
add independent judgment (WQ-UNI-3341).

Design:
  - Pure analytics layer; does not modify override records or governance rules.
  - Ingests from OverrideStore (approved + applied + rejected records).
  - Scores are advisory: 0.0 (low reliability) to 1.0 (high reliability).
  - Rubber-stamping is flagged when approval rate is too high and justifications
    are consistently brief.
  - Scores degrade when the same actor approves many overrides in a short window.

Depends on:
  - runtime/governance/override_store.py  (WQ-237)
  - runtime/governance/override_request.py (WQ-237, WQ-296)
"""

from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MIN_REASON_LENGTH = 20           # characters — below this counts as brief
_RUBBER_STAMP_APPROVAL_RATE = 0.9  # fraction — above triggers rubber-stamp flag
_RUBBER_STAMP_MIN_DECISIONS = 5    # minimum decisions before rate check applies
_HIGH_FREQ_WINDOW_HOURS = 1        # rolling window for frequency check
_HIGH_FREQ_THRESHOLD = 10          # approvals within window → high-frequency flag
_SCORE_BRIEF_REASON_PENALTY = 0.1  # per brief-reason approval
_SCORE_FLOOR = 0.0
_SCORE_CAP = 1.0
_SCORE_INITIAL = 1.0               # actors start with full reliability


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

class QualityFlag(str, Enum):
    """Flags applied to a human actor's decision record."""
    RUBBER_STAMPING = "rubber_stamping"   # approval rate too high + brief reasons
    HIGH_FREQUENCY = "high_frequency"     # too many approvals in a short window
    BRIEF_REASON = "brief_reason"         # justification consistently too short


@dataclass
class DecisionRecord:
    """A single tracked human decision (approve or reject)."""
    override_id: str
    actor_id: str
    action: str                  # "approved" | "rejected"
    reason: str
    decided_at: str              # ISO8601 UTC
    brief_reason: bool           # reason length < _MIN_REASON_LENGTH
    classification: Optional[str] = None


@dataclass
class ActorQualityProfile:
    """Aggregated reliability profile for a single human actor."""
    actor_id: str
    total_decisions: int = 0
    approvals: int = 0
    rejections: int = 0
    brief_reason_count: int = 0
    reliability_score: float = _SCORE_INITIAL
    flags: List[QualityFlag] = field(default_factory=list)
    decision_history: List[DecisionRecord] = field(default_factory=list)

    @property
    def approval_rate(self) -> float:
        if self.total_decisions == 0:
            return 0.0
        return self.approvals / self.total_decisions

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "total_decisions": self.total_decisions,
            "approvals": self.approvals,
            "rejections": self.rejections,
            "brief_reason_count": self.brief_reason_count,
            "approval_rate": round(self.approval_rate, 4),
            "reliability_score": round(self.reliability_score, 4),
            "flags": [f.value for f in self.flags],
        }


@dataclass
class QualityReport:
    """Snapshot report of all flagged actors and system-wide quality state."""
    generated_at: str
    total_actors: int
    flagged_actors: List[str]
    low_reliability_actors: List[str]    # score < 0.5
    actor_profiles: List[dict]

    def to_dict(self) -> dict:
        return {
            "generated_at": self.generated_at,
            "total_actors": self.total_actors,
            "flagged_actors": self.flagged_actors,
            "low_reliability_actors": self.low_reliability_actors,
            "actor_profiles": self.actor_profiles,
        }


# ---------------------------------------------------------------------------
# Monitor
# ---------------------------------------------------------------------------

class HumanDecisionQualityMonitor:
    """
    Monitors human override and approval decisions for quality and reliability.

    Usage::

        from src.protocols.runtime.governance.override_store import OverrideStore
        from src.protocols.runtime.governance.override_request import OverrideStatus

        store = OverrideStore()
        monitor = HumanDecisionQualityMonitor(override_store=store)
        monitor.ingest_all()

        profile = monitor.get_actor_profile("actor-123")
        report = monitor.generate_report()
    """

    def __init__(self, override_store) -> None:
        self._store = override_store
        self._profiles: Dict[str, ActorQualityProfile] = {}
        self._seen_override_ids: set = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Ingestion
    # ------------------------------------------------------------------ #

    def ingest_all(self) -> List[DecisionRecord]:
        """
        Ingest all override records from the store that have received a
        human decision (approved, rejected, applied).

        Returns list of newly ingested DecisionRecord objects.
        """
        from src.protocols.runtime.governance.override_request import OverrideStatus

        all_overrides = self._store.list_all()
        ingested = []

        for override in all_overrides:
            with self._lock:
                if override.override_id in self._seen_override_ids:
                    continue
                # Only ingest decided overrides that carry approver context
                if override.status not in (
                    OverrideStatus.APPROVED,
                    OverrideStatus.APPLIED,
                    OverrideStatus.REJECTED,
                ):
                    continue
                if not override.approver_context:
                    continue

                self._seen_override_ids.add(override.override_id)

            record = self._build_record(override)
            with self._lock:
                self._update_profile(record)
            ingested.append(record)

        return ingested

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _build_record(self, override) -> DecisionRecord:
        """Build a DecisionRecord from an OverrideRequest."""
        from src.protocols.runtime.governance.override_request import OverrideStatus

        actor_id = (
            override.approver_context.actor_id
            if override.approver_context
            else override.requesting_actor_id
        )
        action = (
            "rejected"
            if override.status == OverrideStatus.REJECTED
            else "approved"
        )
        reason = override.reason or ""
        decided_at = (
            override.decided_at
            or override.applied_at
            or override.requested_at
        )
        classification = (
            override.classification.value
            if override.classification
            else None
        )
        return DecisionRecord(
            override_id=override.override_id,
            actor_id=actor_id,
            action=action,
            reason=reason,
            decided_at=decided_at,
            brief_reason=len(reason.strip()) < _MIN_REASON_LENGTH,
            classification=classification,
        )

    def _update_profile(self, record: DecisionRecord) -> None:
        """Update the actor's quality profile with a new decision. Must be called under lock."""
        actor_id = record.actor_id
        if actor_id not in self._profiles:
            self._profiles[actor_id] = ActorQualityProfile(actor_id=actor_id)

        profile = self._profiles[actor_id]
        profile.decision_history.append(record)
        profile.total_decisions += 1

        if record.action == "approved":
            profile.approvals += 1
        else:
            profile.rejections += 1

        if record.brief_reason:
            profile.brief_reason_count += 1
            profile.reliability_score = max(
                _SCORE_FLOOR,
                profile.reliability_score - _SCORE_BRIEF_REASON_PENALTY,
            )

        self._recompute_flags(profile)

    def _recompute_flags(self, profile: ActorQualityProfile) -> None:
        """Recompute flags for the actor profile. Must be called under lock."""
        flags = []

        # Rubber-stamping: high approval rate + many brief reasons
        if (
            profile.total_decisions >= _RUBBER_STAMP_MIN_DECISIONS
            and profile.approval_rate >= _RUBBER_STAMP_APPROVAL_RATE
            and profile.brief_reason_count >= max(1, profile.approvals // 2)
        ):
            flags.append(QualityFlag.RUBBER_STAMPING)

        # High-frequency: many approvals within rolling window
        if self._count_recent_approvals(profile) >= _HIGH_FREQ_THRESHOLD:
            flags.append(QualityFlag.HIGH_FREQUENCY)

        # Brief-reason: majority of reasons are brief
        if (
            profile.total_decisions >= 3
            and profile.brief_reason_count > profile.total_decisions // 2
        ):
            flags.append(QualityFlag.BRIEF_REASON)

        profile.flags = flags

    def _count_recent_approvals(self, profile: ActorQualityProfile) -> int:
        """Count approvals within the rolling frequency window."""
        now = datetime.now(timezone.utc)
        count = 0
        for record in profile.decision_history:
            if record.action != "approved":
                continue
            try:
                decided_dt = datetime.fromisoformat(
                    record.decided_at.replace("Z", "+00:00")
                )
                delta_hours = (now - decided_dt).total_seconds() / 3600
                if delta_hours <= _HIGH_FREQ_WINDOW_HOURS:
                    count += 1
            except (ValueError, AttributeError):
                pass
        return count

    # ------------------------------------------------------------------ #
    # Public query API
    # ------------------------------------------------------------------ #

    def get_actor_profile(self, actor_id: str) -> Optional[ActorQualityProfile]:
        """Return the quality profile for a given actor, or None if not seen."""
        with self._lock:
            return self._profiles.get(actor_id)

    def get_all_profiles(self) -> List[ActorQualityProfile]:
        """Return all actor quality profiles."""
        with self._lock:
            return list(self._profiles.values())

    def get_flagged_actors(self) -> List[ActorQualityProfile]:
        """Return profiles that have at least one active quality flag."""
        with self._lock:
            return [p for p in self._profiles.values() if p.flags]

    def get_low_reliability_actors(self, threshold: float = 0.5) -> List[ActorQualityProfile]:
        """Return profiles whose reliability score is below the threshold."""
        with self._lock:
            return [
                p for p in self._profiles.values()
                if p.reliability_score < threshold
            ]

    def generate_report(self) -> QualityReport:
        """Generate a snapshot report of all tracked actors."""
        with self._lock:
            profiles = list(self._profiles.values())

        flagged = [p.actor_id for p in profiles if p.flags]
        low_rel = [p.actor_id for p in profiles if p.reliability_score < 0.5]

        return QualityReport(
            generated_at=datetime.now(timezone.utc).isoformat(),
            total_actors=len(profiles),
            flagged_actors=flagged,
            low_reliability_actors=low_rel,
            actor_profiles=[p.to_dict() for p in profiles],
        )


# ---------------------------------------------------------------------------
# WQ-UNI-3341: Approval Theater Detection
# ---------------------------------------------------------------------------

_FAST_APPROVAL_THRESHOLD_SECONDS = 30
_PATTERN_APPROVAL_RATE = 0.9
_PATTERN_MIN_BRIEF_REASONS = 3

HIGH_RISK_CLASSIFICATIONS = frozenset({
    "high_risk", "critical", "rights_impacting",
})


class ApprovalTheaterCategory(str, Enum):
    """Category of approval theater signal."""
    SUSPECTED = "suspected"
    PATTERN = "pattern"
    NO_EVIDENCE_REVIEW = "no_evidence_review"
    IDENTITY_OVERLAP = "identity_overlap"
    CALIBRATION_UNKNOWN = "calibration_unknown"
    CALIBRATION_STALE = "calibration_stale"
    CALIBRATION_DISPUTED = "calibration_disputed"


@dataclass
class ApprovalTheaterSignal:
    """Signal that a human approval may not have added independent judgment."""
    category: ApprovalTheaterCategory
    actor_id: str
    decision_id: str
    details: str
    evidence_origin_degraded: bool = False

    def to_dict(self) -> dict:
        return {
            "category": self.category.value,
            "actor_id": self.actor_id,
            "decision_id": self.decision_id,
            "details": self.details,
            "evidence_origin_degraded": self.evidence_origin_degraded,
        }


class ApprovalTheaterDetector:
    """Detects patterns suggesting human approval did not add independent judgment.

    Usage::

        detector = ApprovalTheaterDetector()
        signals = detector.check_approval(
            decision_id="dec-001",
            actor_id="user-1",
            decided_at="2026-05-11T10:00:05Z",
            model_recommended_at="2026-05-11T10:00:00Z",
            evidence_viewed_at=None,
        )
    """

    def check_approval(
        self,
        decision_id: str,
        actor_id: str,
        decided_at: str | None = None,
        *,
        model_recommended_at: str | None = None,
        evidence_viewed_at: str | None = None,
        classification: str | None = None,
        requesting_actor_id: str | None = None,
        calibration_state: str | None = None,
    ) -> list[ApprovalTheaterSignal]:
        """Check a single approval for theater signals.

        Parameters:
            decision_id: Unique decision identifier.
            actor_id: Approving actor identifier.
            decided_at: ISO8601 UTC when decision was made.
            model_recommended_at: ISO8601 UTC when model made its
                recommendation (if available). When None, timing check
                is skipped (graceful degradation).
            evidence_viewed_at: ISO8601 UTC when evidence was last
                viewed by the approver (if available). When None, an
                evidence-review check runs only for high-risk decisions.
            classification: Risk classification string. Used to
                determine whether evidence-review check applies.
            requesting_actor_id: Actor who requested the override.
                Compared against actor_id for identity overlap detection.
            calibration_state: Reviewer calibration state string
                (``"current"``, ``"stale"``, ``"unknown"``, ``"disputed"``,
                ``"out_of_scope"``, or None). When not ``"current"``, a
                calibration signal is added to the theater check.

        Returns:
            List of ApprovalTheaterSignal, empty if no theater detected.
        """
        signals: list[ApprovalTheaterSignal] = []

        # 0. Reviewer calibration check — review_calibrated ≠ review_occurred
        if calibration_state is not None and calibration_state != "current":
            if calibration_state == "disputed":
                signals.append(ApprovalTheaterSignal(
                    category=ApprovalTheaterCategory.CALIBRATION_DISPUTED,
                    actor_id=actor_id,
                    decision_id=decision_id,
                    details=(
                        f"Reviewer {actor_id} calibration is disputed. "
                        "Review occurred but calibration claim is contested."
                    ),
                ))
            elif calibration_state == "stale":
                signals.append(ApprovalTheaterSignal(
                    category=ApprovalTheaterCategory.CALIBRATION_STALE,
                    actor_id=actor_id,
                    decision_id=decision_id,
                    details=(
                        f"Reviewer {actor_id} calibration is stale. "
                        "Review occurred but calibration has expired."
                    ),
                ))
            elif calibration_state in ("unknown", "out_of_scope", "recalibration_required"):
                signals.append(ApprovalTheaterSignal(
                    category=ApprovalTheaterCategory.CALIBRATION_UNKNOWN,
                    actor_id=actor_id,
                    decision_id=decision_id,
                    details=(
                        f"Reviewer {actor_id} calibration is '{calibration_state}'. "
                        "Review occurred but calibration cannot be confirmed."
                    ),
                ))

        # 1. Too-fast approval after model recommendation
        if model_recommended_at and decided_at:
            try:
                rec_dt = datetime.fromisoformat(
                    model_recommended_at.replace("Z", "+00:00")
                )
                dec_dt = datetime.fromisoformat(
                    decided_at.replace("Z", "+00:00")
                )
                delta = (dec_dt - rec_dt).total_seconds()
                if 0 <= delta < _FAST_APPROVAL_THRESHOLD_SECONDS:
                    signals.append(ApprovalTheaterSignal(
                        category=ApprovalTheaterCategory.SUSPECTED,
                        actor_id=actor_id,
                        decision_id=decision_id,
                        details=(
                            f"Approval {delta:.0f}s after model recommendation "
                            f"(threshold: {_FAST_APPROVAL_THRESHOLD_SECONDS}s)"
                        ),
                    ))
            except (ValueError, TypeError):
                pass  # Graceful degradation — skip timing check

        # 2. No evidence review (high-risk decisions only)
        if evidence_viewed_at is None:
            is_high_risk = (
                classification and classification.lower() in HIGH_RISK_CLASSIFICATIONS
            )
            if is_high_risk:
                signals.append(ApprovalTheaterSignal(
                    category=ApprovalTheaterCategory.NO_EVIDENCE_REVIEW,
                    actor_id=actor_id,
                    decision_id=decision_id,
                    details=(
                        "High-risk decision approved without evidence review. "
                        "evidence_viewed_at is None."
                    ),
                ))

        # 3. Identity overlap (actor == requester)
        if requesting_actor_id and requesting_actor_id == actor_id:
            signals.append(ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.IDENTITY_OVERLAP,
                actor_id=actor_id,
                decision_id=decision_id,
                details=(
                    f"Approving actor {actor_id} matches requesting actor "
                    f"{requesting_actor_id}."
                ),
            ))

        return signals

    def check_actor_pattern(
        self,
        actor_id: str,
        profile: ActorQualityProfile,
    ) -> list[ApprovalTheaterSignal]:
        """Check for systemic theater patterns across an actor's history.

        Delegates to existing HumanDecisionQualityMonitor data for
        approval rates and brief-reason tracking.

        Parameters:
            actor_id: Actor identifier.
            profile: Aggregated ActorQualityProfile from the monitor.

        Returns:
            List of ApprovalTheaterSignal, empty if no pattern detected.
        """
        signals: list[ApprovalTheaterSignal] = []

        if (
            profile.total_decisions >= 5
            and profile.approval_rate >= _PATTERN_APPROVAL_RATE
            and profile.brief_reason_count >= _PATTERN_MIN_BRIEF_REASONS
        ):
            signals.append(ApprovalTheaterSignal(
                category=ApprovalTheaterCategory.PATTERN,
                actor_id=actor_id,
                decision_id="*",
                details=(
                    f"Pattern detected: approval_rate={profile.approval_rate:.1%}, "
                    f"brief_reasons={profile.brief_reason_count}/{profile.total_decisions}"
                ),
            ))

        return signals


def degrade_origin_for_theater(
    origin: str,
    signals: list[ApprovalTheaterSignal],
) -> str:
    """Degrade EvidenceOrigin when approval theater signals are present.

    Rules:
      - PATTERN or IDENTITY_OVERLAP → ``disputed``
      - NO_EVIDENCE_REVIEW → ``unknown``
      - CALIBRATION_DISPUTED → ``disputed``
      - CALIBRATION_STALE or CALIBRATION_UNKNOWN → ``unknown``
      - SUSPECTED → origin unchanged (flag only, no degradation)

    Parameters:
        origin: Current EvidenceOrigin string value.
        signals: Theater signals from ApprovalTheaterDetector.

    Returns:
        Degraded EvidenceOrigin string, or original if no degradation
        applies.
    """
    categories = {s.category for s in signals}

    if ApprovalTheaterCategory.PATTERN in categories or \
       ApprovalTheaterCategory.IDENTITY_OVERLAP in categories or \
       ApprovalTheaterCategory.CALIBRATION_DISPUTED in categories:
        return "disputed"

    if ApprovalTheaterCategory.NO_EVIDENCE_REVIEW in categories or \
       ApprovalTheaterCategory.CALIBRATION_STALE in categories or \
       ApprovalTheaterCategory.CALIBRATION_UNKNOWN in categories:
        return "unknown"

    return origin
