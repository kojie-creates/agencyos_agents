"""
WQ-UNI-3375 — Reviewer Calibration and Competence Currency.

Tracks whether human reviewers are currently calibrated for the decision
class they are approving or reviewing. Distinguishes review_occurred from
review_calibrated — a review may have happened but the reviewer may be
stale, out of scope, or lack current competence for that decision class.

Design:
  - Calibration is per (actor_id, decision_class) pair.
  - States capture both calibration status and epistemic honesty.
  - Integrates with HumanDecisionQualityMonitor for theater detection.
  - Does not prevent review — only makes calibration status visible.
  - Stale/out-of-scope reviewers produce signals, not blocks.

States:
  - current:            Reviewer is calibrated and current for this class.
  - stale:              Reviewer was once calibrated but is no longer current.
  - unknown:            Calibration status has not been established.
  - disputed:           Calibration claim is contested.
  - out_of_scope:       Reviewer has never been authorized for this class.
  - recalibration_required: Reviewer was flagged for recalibration.

Dependencies:
  - runtime/governance/human_decision_quality.py (theater detection)
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DEFAULT_STALE_DAYS = 365       # 1 year without activity → stale
_DEFAULT_RECERT_DAYS = 180      # 6 months → recertification recommended


# ---------------------------------------------------------------------------
# Calibration State
# ---------------------------------------------------------------------------

class CalibrationState(str, Enum):
    """Epistemic state of a reviewer's calibration for a decision class."""
    CURRENT = "current"
    STALE = "stale"
    UNKNOWN = "unknown"
    DISPUTED = "disputed"
    OUT_OF_SCOPE = "out_of_scope"
    RECALIBRATION_REQUIRED = "recalibration_required"


# ---------------------------------------------------------------------------
# Decision Class Taxonomy (illustrative — extend per deployment)
# ---------------------------------------------------------------------------

class DecisionClass(str, Enum):
    """Decision classes a reviewer may be calibrated for."""
    HIGH_RISK_AUTOMATED = "high_risk_automated"
    RIGHTS_IMPACTING = "rights_impacting"
    REGULATORY_EXCEPTION = "regulatory_exception"
    CONSUMER_FACING = "consumer_facing"
    INTERNAL_GOVERNANCE = "internal_governance"
    OVERRIDE_APPROVAL = "override_approval"
    APPEAL_REVIEW = "appeal_review"
    EVIDENCE_VERIFICATION = "evidence_verification"
    PUBLIC_CONTENT = "public_content"


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

@dataclass
class CalibrationRecord:
    """A single calibration event for a reviewer on a decision class."""
    actor_id: str
    decision_class: str
    calibrated_at: str           # ISO8601 UTC
    calibrated_by: str           # Who performed the calibration
    method: str                  # "exam" | "audit" | "supervised_review" | "self_declared" | "system_assigned"
    notes: str = ""
    expiry: Optional[str] = None  # ISO8601 UTC — when calibration expires

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "decision_class": self.decision_class,
            "calibrated_at": self.calibrated_at,
            "calibrated_by": self.calibrated_by,
            "method": self.method,
            "notes": self.notes,
            "expiry": self.expiry,
        }


@dataclass
class ReviewerCalibrationProfile:
    """Calibration profile for one reviewer on one decision class."""
    actor_id: str
    decision_class: str
    state: CalibrationState = CalibrationState.UNKNOWN
    last_calibrated_at: Optional[str] = None
    last_activity_at: Optional[str] = None
    records: list[CalibrationRecord] = field(default_factory=list)
    expiration: Optional[str] = None
    notes: str = ""

    @property
    def is_current(self) -> bool:
        return self.state == CalibrationState.CURRENT

    @property
    def can_review(self) -> bool:
        """Whether this reviewer can proceed with review (advisory)."""
        return self.state not in (
            CalibrationState.OUT_OF_SCOPE,
            CalibrationState.DISPUTED,
        )

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "decision_class": self.decision_class,
            "state": self.state.value,
            "last_calibrated_at": self.last_calibrated_at,
            "last_activity_at": self.last_activity_at,
            "record_count": len(self.records),
            "expiration": self.expiration,
            "can_review": self.can_review,
            "notes": self.notes,
        }


@dataclass
class CalibrationCheckResult:
    """Result of checking whether a reviewer is calibrated for a decision."""
    actor_id: str
    decision_class: str
    state: CalibrationState
    is_current: bool
    can_review: bool
    checked_at: str
    details: str = ""

    def to_dict(self) -> dict:
        return {
            "actor_id": self.actor_id,
            "decision_class": self.decision_class,
            "state": self.state.value,
            "is_current": self.is_current,
            "can_review": self.can_review,
            "checked_at": self.checked_at,
            "details": self.details,
        }


# ---------------------------------------------------------------------------
# Evidence origin integration helper
# ---------------------------------------------------------------------------

def calibration_state_to_evidence_origin(state: CalibrationState) -> str:
    """Map CalibrationState to EvidenceOrigin-compatible string.

    When reviewer calibration cannot be confirmed, the evidence origin
    of their review decision should reflect that uncertainty.
    """
    mapping = {
        CalibrationState.CURRENT: "human_attested",
        CalibrationState.STALE: "unknown",
        CalibrationState.UNKNOWN: "unknown",
        CalibrationState.DISPUTED: "disputed",
        CalibrationState.OUT_OF_SCOPE: "disputed",
        CalibrationState.RECALIBRATION_REQUIRED: "unknown",
    }
    return mapping.get(state, "unknown")


# ---------------------------------------------------------------------------
# Calibration Store
# ---------------------------------------------------------------------------

class ReviewerCalibrationStore:
    """
    Thread-safe in-memory store for reviewer calibration profiles.

    Usage::

        store = ReviewerCalibrationStore()
        store.record_calibration("user-1", DecisionClass.HIGH_RISK_AUTOMATED,
                                 calibrated_by="admin-1", method="exam")
        result = store.check_calibration("user-1", DecisionClass.HIGH_RISK_AUTOMATED)
    """

    def __init__(self) -> None:
        self._profiles: dict[tuple[str, str], ReviewerCalibrationProfile] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Calibration recording
    # ------------------------------------------------------------------ #

    def record_calibration(
        self,
        actor_id: str,
        decision_class: str,
        calibrated_by: str,
        method: str,
        notes: str = "",
        expiry_days: Optional[int] = None,
        *,
        now_fn=None,
    ) -> ReviewerCalibrationProfile:
        """Record a calibration event for an actor on a decision class.

        Parameters:
            actor_id:       Reviewer identifier.
            decision_class: Decision class string.
            calibrated_by:  Who performed the calibration.
            method:         Calibration method.
            notes:          Optional notes.
            expiry_days:    Days until calibration expires. Defaults to
                            _DEFAULT_STALE_DAYS if None.
            now_fn:         Optional time source for deterministic testing.

        Returns:
            Updated ReviewerCalibrationProfile.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        now_iso = _now().isoformat()
        expiry = expiry_days if expiry_days is not None else _DEFAULT_STALE_DAYS
        expiry_iso = _now().isoformat()  # placeholder, compute below
        from datetime import timedelta
        expiry_dt = _now() + timedelta(days=expiry)
        expiry_iso = expiry_dt.isoformat()

        record = CalibrationRecord(
            actor_id=actor_id,
            decision_class=decision_class,
            calibrated_at=now_iso,
            calibrated_by=calibrated_by,
            method=method,
            notes=notes,
            expiry=expiry_iso,
        )

        with self._lock:
            key = (actor_id, decision_class)
            if key not in self._profiles:
                self._profiles[key] = ReviewerCalibrationProfile(
                    actor_id=actor_id,
                    decision_class=decision_class,
                )
            profile = self._profiles[key]
            profile.records.append(record)
            profile.last_calibrated_at = now_iso
            profile.last_activity_at = now_iso
            profile.expiration = expiry_iso
            profile.state = CalibrationState.CURRENT
            profile.notes = notes

        return profile

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #

    def mark_stale(self, actor_id: str, decision_class: str, notes: str = "") -> Optional[ReviewerCalibrationProfile]:
        """Mark a reviewer as stale for a decision class."""
        with self._lock:
            profile = self._get_profile(actor_id, decision_class)
            if profile is None:
                return None
            profile.state = CalibrationState.STALE
            if notes:
                profile.notes = notes
            return profile

    def mark_disputed(self, actor_id: str, decision_class: str, notes: str = "") -> Optional[ReviewerCalibrationProfile]:
        """Mark a reviewer's calibration as disputed."""
        with self._lock:
            profile = self._get_profile(actor_id, decision_class)
            if profile is None:
                return None
            profile.state = CalibrationState.DISPUTED
            if notes:
                profile.notes = notes
            return profile

    def mark_out_of_scope(self, actor_id: str, decision_class: str, notes: str = "") -> Optional[ReviewerCalibrationProfile]:
        """Mark a reviewer as out of scope for a decision class."""
        with self._lock:
            profile = self._get_profile(actor_id, decision_class)
            if profile is None:
                return None
            profile.state = CalibrationState.OUT_OF_SCOPE
            if notes:
                profile.notes = notes
            return profile

    def mark_recalibration_required(
        self, actor_id: str, decision_class: str, notes: str = ""
    ) -> Optional[ReviewerCalibrationProfile]:
        """Flag that a reviewer needs recalibration for a decision class."""
        with self._lock:
            profile = self._get_profile(actor_id, decision_class)
            if profile is None:
                return None
            profile.state = CalibrationState.RECALIBRATION_REQUIRED
            if notes:
                profile.notes = notes
            return profile

    def _get_profile(self, actor_id: str, decision_class: str) -> Optional[ReviewerCalibrationProfile]:
        """Get profile without creating (internal, must be called under lock)."""
        return self._profiles.get((actor_id, decision_class))

    # ------------------------------------------------------------------ #
    # Calibration checks
    # ------------------------------------------------------------------ #

    def check_calibration(
        self,
        actor_id: str,
        decision_class: str,
        *,
        now_fn=None,
    ) -> CalibrationCheckResult:
        """Check whether a reviewer is currently calibrated for a decision class.

        Evaluates expiry and staleness automatically. If the profile's
        expiration has passed, the state is degraded to STALE regardless
        of what it was set to.

        Parameters:
            actor_id:       Reviewer identifier.
            decision_class: Decision class to check.
            now_fn:         Optional time source for deterministic testing.

        Returns:
            CalibrationCheckResult with current state, is_current, can_review.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        now_iso = _now().isoformat()

        with self._lock:
            profile = self._get_profile(actor_id, decision_class)

        if profile is None:
            return CalibrationCheckResult(
                actor_id=actor_id,
                decision_class=decision_class,
                state=CalibrationState.UNKNOWN,
                is_current=False,
                can_review=False,
                checked_at=now_iso,
                details="No calibration record found for this actor and decision class.",
            )

        # Check expiry automatically
        resolved_state = profile.state
        details_parts = []

        if profile.expiration:
            try:
                expiry_dt = datetime.fromisoformat(profile.expiration.replace("Z", "+00:00"))
                if _now() > expiry_dt and resolved_state == CalibrationState.CURRENT:
                    resolved_state = CalibrationState.STALE
                    details_parts.append("Calibration expired.")
            except (ValueError, AttributeError):
                details_parts.append("Could not parse expiration date.")

        if resolved_state == CalibrationState.CURRENT:
            details_parts.append("Reviewer is current for this decision class.")
        elif resolved_state == CalibrationState.STALE:
            details_parts.append("Reviewer calibration has expired or gone stale.")
        elif resolved_state == CalibrationState.UNKNOWN:
            details_parts.append("Calibration status has not been established.")
        elif resolved_state == CalibrationState.DISPUTED:
            details_parts.append("Calibration claim is contested.")
        elif resolved_state == CalibrationState.OUT_OF_SCOPE:
            details_parts.append("Reviewer is not authorized for this decision class.")
        elif resolved_state == CalibrationState.RECALIBRATION_REQUIRED:
            details_parts.append("Reviewer has been flagged for recalibration.")

        can_review = resolved_state not in (
            CalibrationState.OUT_OF_SCOPE,
            CalibrationState.DISPUTED,
        )

        return CalibrationCheckResult(
            actor_id=actor_id,
            decision_class=decision_class,
            state=resolved_state,
            is_current=(resolved_state == CalibrationState.CURRENT),
            can_review=can_review,
            checked_at=now_iso,
            details=" ".join(details_parts),
        )

    # ------------------------------------------------------------------ #
    # Query API
    # ------------------------------------------------------------------ #

    def get_profile(self, actor_id: str, decision_class: str) -> Optional[ReviewerCalibrationProfile]:
        """Return the calibration profile for an actor on a decision class."""
        with self._lock:
            profile = self._get_profile(actor_id, decision_class)
            if profile is None:
                return None
            return ReviewerCalibrationProfile(
                actor_id=profile.actor_id,
                decision_class=profile.decision_class,
                state=profile.state,
                last_calibrated_at=profile.last_calibrated_at,
                last_activity_at=profile.last_activity_at,
                records=list(profile.records),
                expiration=profile.expiration,
                notes=profile.notes,
            )

    def get_profiles_for_actor(self, actor_id: str) -> list[ReviewerCalibrationProfile]:
        """Return all calibration profiles for an actor."""
        with self._lock:
            return [
                ReviewerCalibrationProfile(
                    actor_id=p.actor_id,
                    decision_class=p.decision_class,
                    state=p.state,
                    last_calibrated_at=p.last_calibrated_at,
                    last_activity_at=p.last_activity_at,
                    records=list(p.records),
                    expiration=p.expiration,
                    notes=p.notes,
                )
                for key, p in self._profiles.items()
                if key[0] == actor_id
            ]

    def get_stale_reviewers(self) -> list[ReviewerCalibrationProfile]:
        """Return all profiles with stale, unknown, or disputed calibration."""
        with self._lock:
            return [
                ReviewerCalibrationProfile(
                    actor_id=p.actor_id,
                    decision_class=p.decision_class,
                    state=p.state,
                    last_calibrated_at=p.last_calibrated_at,
                    last_activity_at=p.last_activity_at,
                    records=list(p.records),
                    expiration=p.expiration,
                    notes=p.notes,
                )
                for p in self._profiles.values()
                if p.state in (
                    CalibrationState.STALE,
                    CalibrationState.UNKNOWN,
                    CalibrationState.DISPUTED,
                    CalibrationState.RECALIBRATION_REQUIRED,
                )
            ]

    def tick_staleness(self, *, now_fn=None) -> list[tuple[str, str, CalibrationState]]:
        """Evaluate all profiles and mark expired calibrations as stale.

        Returns list of (actor_id, decision_class, previous_state) for
        profiles that were transitioned from CURRENT to STALE.
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(timezone.utc))
        transitioned: list[tuple[str, str, CalibrationState]] = []

        with self._lock:
            for key, profile in self._profiles.items():
                if profile.state != CalibrationState.CURRENT:
                    continue
                if not profile.expiration:
                    continue
                try:
                    expiry_dt = datetime.fromisoformat(profile.expiration.replace("Z", "+00:00"))
                    if _now() > expiry_dt:
                        prev = profile.state
                        profile.state = CalibrationState.STALE
                        transitioned.append((key[0], key[1], prev))
                except (ValueError, AttributeError):
                    pass

        return transitioned

    def list_all_profiles(self) -> list[ReviewerCalibrationProfile]:
        """Return all calibration profiles."""
        with self._lock:
            return [
                ReviewerCalibrationProfile(
                    actor_id=p.actor_id,
                    decision_class=p.decision_class,
                    state=p.state,
                    last_calibrated_at=p.last_calibrated_at,
                    last_activity_at=p.last_activity_at,
                    records=list(p.records),
                    expiration=p.expiration,
                    notes=p.notes,
                )
                for p in self._profiles.values()
            ]
