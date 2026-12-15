"""
INVARIANT Decision-Appeal Contract — WQ-UNI-199
================================================
Governed artifact — do not modify without architectural review.

Implements the formal appeal contract for enforcement gate decisions.
An appeal is a separate, independently-audited governance transaction that
produces a new EnforcementDecision — it does not retroactively mutate the
original blocked decision.

Design constraints:
  - Appeals do not bypass the gate — they produce a new decision, separately audited
  - Tier-1 appeals require explicit Architect + Product Steward joint authority
    for any non-uphold resolution
  - No appeal can retroactively mutate prior blocked decisions
  - Appeal resolution does not silently mutate the registry — any registry change
    goes through WQ-UNI-192 authorization
  - Repeated appeals on the same control trigger WQ-UNI-186 escalation ratchet
  - Appeals are auditable events (WQ-UNI-191 signed)

Architecture:
  - AppealResolutionState   — closed enum of resolution outcomes
  - AppealRequest          — frozen request record
  - AppealDecision         — frozen decision record
  - AppealRegistry         — thread-safe in-memory store with escalation wiring
  - appeal_condition_evaluator — one-shot temporal constraint evaluator for approve-once

Module boundaries:
  - enforcement_gate.py  → emits AppealRequest on BLOCKED_WITH_PATH / BLOCKED_EXCEPTION
  - appeal_registry.py   → AppealRegistry, AppealRequest, AppealDecision
  - criticality_review_queue.py → WQ-UNI-186 escalation trigger
  - immutable_event_log.py → EventType.appeal_filed / EventType.appeal_decided
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, Optional

from src.protocols.runtime.state.immutable_event_log import EventType, ImmutableEventLog


# ---------------------------------------------------------------------------
# AppealResolutionState — closed resolution outcome taxonomy
# ---------------------------------------------------------------------------

class AppealResolutionState(str, Enum):
    """
    Closed taxonomy of appeal resolution outcomes.

    uphold-block         — appeal denied; original block stands; no change to enforcement
    approve-once         — one-shot approval for this specific violation instance;
                            re-blocks on next occurrence
    promote-to-exception — escalate to full exception flow (WQ-UNI-192 registry write
                            is a separate authorized step; this decision is the signal only)
    re-tier-control      — trigger WQ-UNI-186 criticality review for tier escalation;
                            does not automatically change tier (advisory only)
    """
    UPHOLD_BLOCK = "uphold_block"
    APPROVE_ONCE = "approve_once"
    PROMOTE_TO_EXCEPTION = "promote_to_exception"
    RE_TIER_CONTROL = "re_tier_control"


# ---------------------------------------------------------------------------
# AppealRequest — frozen request record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AppealRequest:
    """
    Frozen request record for appealing an enforcement decision.

    Created by EnforcementGate when a BLOCKED_WITH_PATH or BLOCKED_EXCEPTION
    decision is reached, and emitted to the ImmutableEventLog as an
    AppealRequest event.

    Fields:
      appeal_id           — CSPRNG-generated unique identifier
      enforcement_decision_id — ID of the original EnforcementDecision being appealed
      violation_id         — from the original enforcement decision
      control_id           — from the original enforcement decision
      tier                 — ViolationTier at time of appeal
      resolution_type      — ResolutionType at time of appeal
      appealed_at          — ISO8601 UTC timestamp
      appeal_reason        — free-text justification from appellant
      repeated_appeal      — True if this is >=3rd appeal on same control_id
      escalated_to_186     — True if repeated-appeal threshold exceeded (WQ-UNI-186)
    """
    appeal_id: str
    enforcement_decision_id: str
    violation_id: str
    control_id: str
    tier: str                     # ViolationTier value string (T1/T2/T3)
    resolution_type: str           # ResolutionType value string
    appealed_at: str              # ISO8601
    appeal_reason: str
    repeated_appeal: bool
    escalated_to_186: bool


# ---------------------------------------------------------------------------
# AppealDecision — frozen decision record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AppealDecision:
    """
    Frozen decision record for an appeal.

    Produced by an authorized role after reviewing the AppealRequest.
    This is an independent governance decision — it does not mutate the
    original EnforcementDecision, but may produce a new one as a downstream
    effect (via the separate enforcement re-evaluation flow).

    Fields:
      decision_id          — CSPRNG-generated unique identifier
      appeal_id             — links to the AppealRequest
      resolution            — AppealResolutionState outcome
      decided_at            — ISO8601 UTC timestamp
      decided_by            — role identifier of the deciding authority
      authority_basis       — non-speculative citation of authorization
      temporal_constraint   — for APPROVE_ONCE: ISO8601 expiry; None otherwise
      requires_joint_authority — True when T1 + non-uphold requires Architect+PS
      tier                  — ViolationTier at time of decision
    """
    decision_id: str
    appeal_id: str
    resolution: AppealResolutionState
    decided_at: str              # ISO8601
    decided_by: str
    authority_basis: str
    temporal_constraint: Optional[str]  # ISO8601 — only for APPROVE_ONCE
    requires_joint_authority: bool      # T1 + non-uphold
    tier: str                            # ViolationTier value string


# ---------------------------------------------------------------------------
# AppealConditionEvaluator — one-shot temporal constraint for approve-once
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AppealConditionContext:
    """
    Runtime dependencies for appeal condition evaluation.

    current_time overrides wall-clock for deterministic testing.
    event_log enables audit tracing.
    """
    current_time: Optional[str] = None   # ISO8601 — if None, use datetime.now(utc)
    event_log: Optional["ImmutableEventLog"] = None


def _now_iso(ctx: AppealConditionContext) -> str:
    """Return current time as ISO8601, using ctx.current_time when set."""
    if ctx.current_time is not None:
        return ctx.current_time
    return datetime.now(timezone.utc).isoformat()


def _parse_time(iso: str) -> datetime:
    """Parse an ISO8601 string to a timezone-aware datetime."""
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class AppealConditionEvaluator:
    """
    Evaluates one-shot temporal constraints on APPROVE_ONCE appeal decisions.

    The only temporal constraint supported is a fixed expiry window:
      - APPROVE_ONCE decisions carry a temporal_constraint (ISO8601 expiry time)
      - If current_time > expiry → the approval has lapsed → re-block

    This evaluator is a seam for WQ-UNI-199; the actual re-blocking logic
    lives in the enforcement re-evaluation flow that consumes AppealDecision.
    """

    def evaluate_approve_once(
        self,
        decision: AppealDecision,
        context: AppealConditionContext,
    ) -> tuple[bool, str]:
        """
        Evaluate whether an APPROVE_ONCE decision is still valid.

        Parameters
        ----------
        decision:
            The AppealDecision with resolution=APPROVE_ONCE.
        context:
            Runtime dependencies (current_time, event_log).

        Returns
        -------
        tuple[bool, str]
            (is_valid, reason) — is_valid is True while the approval has not expired.

        Raises
        -----
        ValueError
            If decision.resolution is not APPROVE_ONCE.
        """
        if decision.resolution != AppealResolutionState.APPROVE_ONCE:
            raise ValueError(
                f"appeal_condition_evaluator.evaluate_approve_once requires "
                f"APPROVE_ONCE decision; got {decision.resolution}"
            )

        if decision.temporal_constraint is None:
            return (True, "approve_once has no temporal constraint; valid until revoked")

        now = _now_iso(context)
        now_dt = _parse_time(now)
        expiry_dt = _parse_time(decision.temporal_constraint)

        if now_dt <= expiry_dt:
            return (
                True,
                f"approve_once approval valid until {decision.temporal_constraint}",
            )
        else:
            return (
                False,
                f"approve_once approval expired at {decision.temporal_constraint}",
            )


# ---------------------------------------------------------------------------
# AppealRegistry — thread-safe in-memory store with WQ-UNI-186 escalation
# ---------------------------------------------------------------------------

# Repeated-appeal threshold for WQ-UNI-186 escalation
_REPEATED_APPEAL_THRESHOLD: int = 3


class AppealRegistry:
    """
    Thread-safe in-memory registry for appeal requests and decisions.

    Maintains:
      - _requests:   list of AppealRequest (all appeals filed)
      - _decisions:  dict of appeal_id → AppealDecision (decided appeals)
      - _appeal_counts: dict of control_id → int (repeated-appeal counter)

    WQ-UNI-186 escalation:
      When a new appeal request brings the count for a control_id to >= 3,
      the request is flagged with escalated_to_186=True and the caller
      should emit a CriticalityReviewRequest to the CriticalityReviewQueue.
      The AppealRegistry itself does NOT write to the review queue — that
      is the responsibility of the caller that consumes the escalated flag.

    Thread safety: all mutations and reads are protected by a Lock.
    """

    def __init__(self) -> None:
        self._requests: list[AppealRequest] = []
        self._decisions: dict[str, AppealDecision] = {}  # appeal_id → decision
        self._appeal_counts: dict[str, int] = {}          # control_id → count
        self._lock: threading.Lock = threading.Lock()

    # ------------------------------------------------------------------
    # Appeal request management
    # ------------------------------------------------------------------

    def add_request(
        self,
        enforcement_decision_id: str,
        violation_id: str,
        control_id: str,
        tier: str,
        resolution_type: str,
        appeal_reason: str,
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> AppealRequest:
        """
        Register an appeal request for an enforcement decision.

        Parameters
        ----------
        enforcement_decision_id:
            ID of the original EnforcementDecision being appealed.
        violation_id:
            Violation identifier from the original decision.
        control_id:
            UCL control identifier.
        tier:
            ViolationTier value string (T1/T2/T3) at time of appeal.
        resolution_type:
            ResolutionType value string at time of appeal.
        appeal_reason:
            Free-text justification from the appellant.
        now_fn:
            Optional time source for deterministic testing.

        Returns
        -------
        AppealRequest
            The created appeal request (frozen).
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc))

        with self._lock:
            # Increment repeated-appeal counter
            count = self._appeal_counts.get(control_id, 0) + 1
            self._appeal_counts[control_id] = count

            repeated_appeal = count >= 2        # 2nd or more = repeated
            escalated_to_186 = count >= _REPEATED_APPEAL_THRESHOLD

            appeal_id = uuid.uuid4().hex
            appealed_at = _now().isoformat()

            request = AppealRequest(
                appeal_id=appeal_id,
                enforcement_decision_id=enforcement_decision_id,
                violation_id=violation_id,
                control_id=control_id,
                tier=tier,
                resolution_type=resolution_type,
                appealed_at=appealed_at,
                appeal_reason=appeal_reason,
                repeated_appeal=repeated_appeal,
                escalated_to_186=escalated_to_186,
            )

            self._requests.append(request)
            return request

    def get_request(self, appeal_id: str) -> Optional[AppealRequest]:
        """Return an appeal request by ID, or None if not found."""
        with self._lock:
            for req in self._requests:
                if req.appeal_id == appeal_id:
                    return req
            return None

    def get_requests_for_control(self, control_id: str) -> tuple:
        """Return all appeal requests for a control_id (pending and decided)."""
        with self._lock:
            return tuple(req for req in self._requests if req.control_id == control_id)

    def get_pending_requests(self) -> tuple:
        """Return all appeal requests that have not yet been decided."""
        with self._lock:
            decided_ids = set(self._decisions.keys())
            return tuple(req for req in self._requests if req.appeal_id not in decided_ids)

    def get_appeal_count(self, control_id: str) -> int:
        """Return the number of appeals filed for this control_id."""
        with self._lock:
            return self._appeal_counts.get(control_id, 0)

    # ------------------------------------------------------------------
    # Appeal decision management
    # ------------------------------------------------------------------

    def record_decision(
        self,
        appeal_id: str,
        resolution: AppealResolutionState,
        decided_by: str,
        authority_basis: str,
        temporal_constraint: Optional[str],
        event_log: Optional["ImmutableEventLog"] = None,
        trace_id: str = "manual",
        turn_number: int = 0,
        sequence: int = 0,
        *,
        now_fn: Optional[Callable[[], datetime]] = None,
    ) -> AppealDecision:
        """
        Record the decision for an appeal.

        Parameters
        ----------
        appeal_id:
            ID of the AppealRequest being decided.
        resolution:
            AppealResolutionState outcome.
        decided_by:
            Role identifier of the deciding authority.
        authority_basis:
            Non-speculative citation of why this actor is authorized.
        temporal_constraint:
            For APPROVE_ONCE: ISO8601 expiry time. None for other resolutions.
        now_fn:
            Optional time source for deterministic testing.

        Returns
        -------
        AppealDecision
            The frozen decision record.

        Raises
        ------
        ValueError
            If appeal_id is not found in the registry.
        ValueError
            If a decision has already been recorded for this appeal_id.
        ValueError
            If tier is T1 and resolution is non-uphold but decided_by is not
            Architect + Product Steward (joint authority required).
        """
        _now = now_fn if now_fn is not None else (lambda: datetime.now(tz=timezone.utc))

        with self._lock:
            # Locate the request
            request: Optional[AppealRequest] = None
            for req in self._requests:
                if req.appeal_id == appeal_id:
                    request = req
                    break

            if request is None:
                raise ValueError(
                    f"AppealRequest '{appeal_id}' not found in registry. "
                    f"Cannot record decision for unknown appeal."
                )

            if appeal_id in self._decisions:
                raise ValueError(
                    f"AppealDecision already recorded for appeal_id '{appeal_id}'. "
                    f"Appeal decisions are immutable once recorded."
                )

            # Tier-1 joint authority check: non-uphold requires Architect + Product Steward
            if request.tier == ViolationTier.T1.value and resolution != AppealResolutionState.UPHOLD_BLOCK:
                # Parse decided_by for joint authority indication
                # Joint authority is indicated by decided_by containing both roles
                # or a compound role identifier
                _joint_markers = {"architect", "product steward"}
                decided_roles = {r.strip().lower() for r in decided_by.split("+")}
                if decided_roles & _joint_markers != _joint_markers:
                    raise ValueError(
                        f"Tier-1 appeals require Architect + Product Steward joint authority "
                        f"for non-uphold resolutions. Received: '{decided_by}'"
                    )

            decision_id = uuid.uuid4().hex
            decided_at = _now().isoformat()

            decision = AppealDecision(
                decision_id=decision_id,
                appeal_id=appeal_id,
                resolution=resolution,
                decided_at=decided_at,
                decided_by=decided_by,
                authority_basis=authority_basis,
                temporal_constraint=temporal_constraint,
                requires_joint_authority=(request.tier == ViolationTier.T1.value and
                                          resolution != AppealResolutionState.UPHOLD_BLOCK),
                tier=request.tier,
            )

            self._decisions[appeal_id] = decision

            # Emit appeal_decided event — non-blocking (mirrors appeal_filed pattern)
            try:
                if event_log is not None:
                    event_log.append_event(
                        trace_id=trace_id,
                        turn_number=turn_number,
                        sequence=sequence,
                        event_type=EventType.appeal_decided.value,
                        payload={
                            "appeal_id": appeal_id,
                            "decision_id": decision_id,
                            "resolution": resolution.value,
                            "authority": decided_by,
                            "decided_at": decided_at,
                        },
                        ai_system_id="obexgate",
                    )
            except Exception:
                # Non-blocking — event emission failure must not break appeal recording
                pass

            return decision

    def get_decision(self, appeal_id: str) -> Optional[AppealDecision]:
        """Return the AppealDecision for an appeal_id, or None if not decided."""
        with self._lock:
            return self._decisions.get(appeal_id)

    def get_all_decisions(self) -> tuple:
        """Return all appeal decisions."""
        with self._lock:
            return tuple(self._decisions.values())


# ---------------------------------------------------------------------------
# Import ViolationTier for type check (avoid circular import)
# ---------------------------------------------------------------------------

from src.protocols.runtime.compliance.invariant.enforcement_gate import ViolationTier
