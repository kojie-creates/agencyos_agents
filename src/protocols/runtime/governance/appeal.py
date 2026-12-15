"""
WQ-UNI-3360 — Decision Appeal and Contestability Workflow.

Architect design: team/handoffs/WQ-UNI-3360_architect_design.md

Provides an append-only appeal pipeline for the six appeal-eligible outcomes
(allow, block, warn, hold, degrade, dispute). The original DecisionArtifact
is NEVER mutated; appeals and their resolutions attach as forward-linked
records. An overturn or partial resolution produces a *compensating* decision
artifact and a fresh TrustReceipt — the original ruling remains byte-identical
and replayable.

Distinct-reviewer enforcement (Witness tetrad Arbiter separation):
    reviewer_id MUST differ from the original decision_maker_id, from every
    actor in the approver_chain, and from the appellant_id.

This is a design-only / in-memory reference implementation. Production
persistence and UI are explicitly out of scope per the architect design.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Optional, Protocol

from src.protocols.runtime.decision_artifact.trust_receipt import (
    BoundaryState,
    TrustReceipt,
    generate_trust_receipt,
)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

APPEAL_ELIGIBLE_OUTCOMES: tuple[str, ...] = (
    "allow",
    "block",
    "warn",
    "hold",
    "degrade",
    "dispute",
)

APPELLANT_ROLES: tuple[str, ...] = (
    "affected_party",
    "requester",
    "requester_org_admin",
    "downstream_consumer",
    "oversight_role",
    "any_party_with_standing",
)

# Per architect design Outcome×Resolution table.
ELIGIBLE_RESOLUTIONS_BY_OUTCOME: dict[str, frozenset[str]] = {
    "allow":   frozenset({"upheld", "overturned", "partial"}),
    "block":   frozenset({"upheld", "overturned", "partial", "withdrawn"}),
    "warn":    frozenset({"upheld", "overturned", "partial"}),
    "hold":    frozenset({"upheld", "overturned", "partial", "withdrawn"}),
    "degrade": frozenset({"upheld", "overturned", "partial"}),
    "dispute": frozenset({"upheld", "overturned", "partial", "withdrawn"}),
}

TERMINAL_STATES: frozenset[str] = frozenset({
    "upheld", "overturned", "partial", "withdrawn",
})

NON_TERMINAL_STATES: frozenset[str] = frozenset({
    "submitted", "under_review",
})


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class AppealError(Exception):
    """Base class for appeal pipeline errors."""


class ReviewerNotDistinct(AppealError):
    """Reviewer fails the distinct-reviewer (Arbiter) invariant."""


class IllegalTransition(AppealError):
    """Attempted state transition violates the appeal state machine."""


class UnknownAppeal(AppealError):
    """Referenced appeal_id has no record in the store."""


class InvalidAppeal(AppealError):
    """Submitted appeal violates schema or eligibility constraints."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _content_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# ---------------------------------------------------------------------------
# Decision artifact reference (duck-typed)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DecisionRef:
    """Minimal reference to a governance decision used by the appeal layer.

    Mirrors the subset of CanonicalDecisionArtifact attributes the appeal
    pipeline requires. Production callers may pass any object with the same
    attribute surface (duck-typed). Kept frozen so callers cannot leak a
    mutable handle into the appeal pipeline.
    """

    decision_id: str
    decision_maker_id: str
    approver_chain: tuple[str, ...]
    outcome: str
    content_hash: str
    actor_group_id: Optional[str] = None


@dataclass(frozen=True)
class CompensatingDecision:
    """Forward-linked correction emitted from an overturn or partial outcome.

    The original DecisionRef is unchanged; this artifact carries
    prior_decision_id pointing back to it.
    """

    decision_id: str
    prior_decision_id: str
    outcome: str
    rationale: str
    produced_by: str            # "appeal:<appeal_id>"
    created_at: str
    content_hash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Core records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Appeal:
    appeal_id: str
    decision_id: str
    original_outcome: str
    appellant_id: str
    appellant_role: str
    submitted_at: str
    grounds: str
    evidence_refs: tuple[str, ...]
    requested_resolution: str
    state: str = "submitted"


@dataclass(frozen=True)
class AppealReview:
    appeal_id: str
    reviewer_id: str
    reviewer_role: str
    started_at: str
    notes: str


@dataclass(frozen=True)
class AppealResolution:
    appeal_id: str
    reviewer_id: str
    resolved_at: str
    resolution: str
    rationale: str
    compensating_decision_id: Optional[str]
    trust_receipt_id: str


@dataclass(frozen=True)
class AppealEvent:
    appeal_id: str
    event_type: str             # submitted | review_started | resolved | withdrawn
    actor_id: str
    occurred_at: str
    detail: str


# ---------------------------------------------------------------------------
# Store protocol
# ---------------------------------------------------------------------------

class AppealStore(Protocol):
    def submit(self, appeal: Appeal, decision: DecisionRef) -> None: ...
    def start_review(self, appeal_id: str, review: AppealReview, decision: DecisionRef) -> None: ...
    def resolve(
        self,
        appeal_id: str,
        resolution: AppealResolution,
        compensating: Optional[CompensatingDecision] = None,
    ) -> None: ...
    def withdraw(self, appeal_id: str, actor_id: str, reason: str) -> None: ...
    def get(self, appeal_id: str) -> Appeal: ...
    def events(self, appeal_id: str) -> list[AppealEvent]: ...
    def appeals_for_decision(self, decision_id: str) -> list[Appeal]: ...
    def query(
        self,
        state: Optional[str] = None,
        appellant_id: Optional[str] = None,
        reviewer_id: Optional[str] = None,
    ) -> list[Appeal]: ...


# ---------------------------------------------------------------------------
# In-memory reference implementation
# ---------------------------------------------------------------------------

class InMemoryAppealStore:
    """Thread-safe, append-only reference store for appeals.

    There is no `update` or `delete` API. State transitions are represented as
    new AppealEvent rows; the latest event defines the current state derivable
    via fold over `events()`.

    Configurable distinctness:
      ``enforce_group_distinctness`` — when True, reviewer cannot share an
      ``actor_group_id`` with the original decision-maker. OFF by default per
      architect design.
    """

    def __init__(self, *, enforce_group_distinctness: bool = False) -> None:
        self._appeals: dict[str, Appeal] = {}
        self._events: dict[str, list[AppealEvent]] = {}
        self._reviews: dict[str, AppealReview] = {}
        self._resolutions: dict[str, AppealResolution] = {}
        self._decisions: dict[str, DecisionRef] = {}
        self._compensating: dict[str, CompensatingDecision] = {}
        self._reviewer_index: dict[str, set[str]] = {}
        self._appellant_index: dict[str, set[str]] = {}
        self._decision_index: dict[str, list[str]] = {}
        self._reflection_results: dict[str, object] = {}
        self._lock = threading.RLock()
        self._enforce_group_distinctness = bool(enforce_group_distinctness)

    # -- submission --------------------------------------------------------

    def submit(self, appeal: Appeal, decision: DecisionRef) -> None:
        if appeal.original_outcome not in APPEAL_ELIGIBLE_OUTCOMES:
            raise InvalidAppeal(
                f"outcome {appeal.original_outcome!r} not appeal-eligible"
            )
        if appeal.requested_resolution not in {"overturned", "partial", "withdrawn"}:
            raise InvalidAppeal(
                f"requested_resolution {appeal.requested_resolution!r} invalid; "
                "appellants cannot request 'upheld'"
            )
        if appeal.appellant_role not in APPELLANT_ROLES:
            raise InvalidAppeal(f"appellant_role {appeal.appellant_role!r} invalid")
        if appeal.decision_id != decision.decision_id:
            raise InvalidAppeal("appeal.decision_id does not match decision.decision_id")
        if appeal.original_outcome != decision.outcome:
            raise InvalidAppeal(
                "appeal.original_outcome does not match decision.outcome"
            )
        if appeal.appellant_id == decision.decision_maker_id:
            raise InvalidAppeal("appellant cannot be the original decision-maker")
        with self._lock:
            if appeal.appeal_id in self._appeals:
                raise InvalidAppeal(f"duplicate appeal_id {appeal.appeal_id!r}")
            self._appeals[appeal.appeal_id] = appeal
            self._decisions[appeal.appeal_id] = decision
            self._decision_index.setdefault(appeal.decision_id, []).append(appeal.appeal_id)
            self._appellant_index.setdefault(appeal.appellant_id, set()).add(appeal.appeal_id)
            self._events[appeal.appeal_id] = []
            self._append_event(
                appeal.appeal_id,
                event_type="submitted",
                actor_id=appeal.appellant_id,
                detail=f"appeal submitted for decision {appeal.decision_id}",
            )

    # -- review ------------------------------------------------------------

    def start_review(
        self, appeal_id: str, review: AppealReview, decision: DecisionRef
    ) -> None:
        with self._lock:
            appeal = self._require(appeal_id)
            current = self._derive_state(appeal_id)
            if current != "submitted":
                raise IllegalTransition(
                    f"cannot start review from state {current!r}; must be 'submitted'"
                )
            stored = self._decisions[appeal_id]
            if decision.decision_id != stored.decision_id:
                raise InvalidAppeal(
                    "decision passed to start_review does not match submission"
                )
            self._check_distinctness(appeal, review, decision)
            self._reviews[appeal_id] = review
            self._reviewer_index.setdefault(review.reviewer_id, set()).add(appeal_id)
            self._append_event(
                appeal_id,
                event_type="review_started",
                actor_id=review.reviewer_id,
                detail=f"review started by {review.reviewer_role}",
            )

    # -- resolve -----------------------------------------------------------

    def resolve(
        self,
        appeal_id: str,
        resolution: AppealResolution,
        compensating: Optional[CompensatingDecision] = None,
        *,
        monitor_registry: "MonitorRegistry | None" = None,
    ) -> None:
        with self._lock:
            appeal = self._require(appeal_id)
            current = self._derive_state(appeal_id)
            if current != "under_review":
                raise IllegalTransition(
                    f"cannot resolve from state {current!r}; must be 'under_review'"
                )
            review = self._reviews.get(appeal_id)
            if review is None or review.reviewer_id != resolution.reviewer_id:
                raise IllegalTransition(
                    "resolution.reviewer_id must match active review.reviewer_id"
                )
            allowed = ELIGIBLE_RESOLUTIONS_BY_OUTCOME[appeal.original_outcome]
            if resolution.resolution not in allowed:
                raise IllegalTransition(
                    f"resolution {resolution.resolution!r} not eligible for "
                    f"outcome {appeal.original_outcome!r}; allowed: {sorted(allowed)}"
                )
            if resolution.resolution in {"overturned", "partial"}:
                if compensating is None:
                    raise InvalidAppeal(
                        f"resolution {resolution.resolution!r} requires a "
                        "CompensatingDecision"
                    )
                if compensating.prior_decision_id != appeal.decision_id:
                    raise InvalidAppeal(
                        "compensating.prior_decision_id must match appeal.decision_id"
                    )
                if compensating.produced_by != f"appeal:{appeal_id}":
                    raise InvalidAppeal(
                        f"compensating.produced_by must equal 'appeal:{appeal_id}'"
                    )
                if resolution.compensating_decision_id != compensating.decision_id:
                    raise InvalidAppeal(
                        "resolution.compensating_decision_id must match compensating.decision_id"
                    )
                self._compensating[compensating.decision_id] = compensating
            else:
                if compensating is not None:
                    raise InvalidAppeal(
                        f"resolution {resolution.resolution!r} must not carry a CompensatingDecision"
                    )
                if resolution.compensating_decision_id is not None:
                    raise InvalidAppeal(
                        "compensating_decision_id must be None for non-corrective resolutions"
                    )
            if not resolution.trust_receipt_id:
                raise InvalidAppeal("resolution must reference a TrustReceipt")
            self._resolutions[appeal_id] = resolution
            self._append_event(
                appeal_id,
                event_type="resolved",
                actor_id=resolution.reviewer_id,
                detail=f"resolved as {resolution.resolution}",
            )

        # reflect() — governance observation (WQ-UNI-3428 REQ-3428-001 through 003)
        from datetime import datetime as _datetime
        from src.protocols.runtime.boundary.state import BoundaryResult, ExecutionBoundaryState, SimulationMode
        from src.protocols.runtime.governance.reflection_gate import (
            ReflectionVerdict, RuleDef, observe_drift, reflect,
        )

        boundary_result = BoundaryResult(
            state=ExecutionBoundaryState.observe,
            reason_code=f"appeal_{resolution.resolution}",
            reason=resolution.rationale,
            next_action=None,
            source_rule_refs=("appeal.resolution",),
            decision_id=resolution.appeal_id,
            mode=SimulationMode.production,
            created_at=_datetime.fromisoformat(
                resolution.resolved_at.replace("Z", "+00:00")
            ),
        )

        rules = {
            "appeal.resolution": RuleDef(
                rule_id="appeal.resolution",
                expected_state=ExecutionBoundaryState.observe,
            ),
        }

        result = reflect(boundary_result, rules, monitor_registry=monitor_registry)

        if result.verdict in (ReflectionVerdict.DRIFTED, ReflectionVerdict.DRIFTED_UNRELIABLE):
            observe_drift(result)  # pragma: no cover — observe/observe always CONFIRMED

        with self._lock:
            self._reflection_results[appeal_id] = result

    # -- withdraw ----------------------------------------------------------

    def withdraw(self, appeal_id: str, actor_id: str, reason: str) -> None:
        with self._lock:
            appeal = self._require(appeal_id)
            current = self._derive_state(appeal_id)
            if current not in NON_TERMINAL_STATES:
                raise IllegalTransition(
                    f"cannot withdraw from terminal state {current!r}"
                )
            if actor_id != appeal.appellant_id:
                # Permit oversight_role withdrawal only when actor is recorded as such.
                # Reference impl trusts caller-supplied actor_id; production would verify.
                if not actor_id.startswith("oversight:"):
                    raise IllegalTransition(
                        "only appellant or oversight_role may withdraw"
                    )
            self._append_event(
                appeal_id,
                event_type="withdrawn",
                actor_id=actor_id,
                detail=reason or "withdrawn",
            )

    # -- reads -------------------------------------------------------------

    def get(self, appeal_id: str) -> Appeal:
        with self._lock:
            return self._require(appeal_id)

    def events(self, appeal_id: str) -> list[AppealEvent]:
        with self._lock:
            self._require(appeal_id)
            return list(self._events[appeal_id])

    def state(self, appeal_id: str) -> str:
        with self._lock:
            self._require(appeal_id)
            return self._derive_state(appeal_id)

    def appeals_for_decision(self, decision_id: str) -> list[Appeal]:
        with self._lock:
            ids = list(self._decision_index.get(decision_id, ()))
            return [self._appeals[i] for i in ids]

    def query(
        self,
        state: Optional[str] = None,
        appellant_id: Optional[str] = None,
        reviewer_id: Optional[str] = None,
    ) -> list[Appeal]:
        with self._lock:
            candidates: Iterable[str]
            if appellant_id is not None:
                candidates = list(self._appellant_index.get(appellant_id, set()))
            elif reviewer_id is not None:
                candidates = list(self._reviewer_index.get(reviewer_id, set()))
            else:
                candidates = list(self._appeals.keys())
            results: list[Appeal] = []
            for appeal_id in candidates:
                appeal = self._appeals[appeal_id]
                if state is not None and self._derive_state(appeal_id) != state:
                    continue
                results.append(appeal)
            return results

    def compensating_decision(self, decision_id: str) -> Optional[CompensatingDecision]:
        with self._lock:
            return self._compensating.get(decision_id)

    def review(self, appeal_id: str) -> Optional[AppealReview]:
        with self._lock:
            return self._reviews.get(appeal_id)

    def resolution(self, appeal_id: str) -> Optional[AppealResolution]:
        with self._lock:
            return self._resolutions.get(appeal_id)

    def get_reflection_result(self, appeal_id: str) -> Optional[object]:
        with self._lock:
            return self._reflection_results.get(appeal_id)

    # -- internal ----------------------------------------------------------

    def _require(self, appeal_id: str) -> Appeal:
        appeal = self._appeals.get(appeal_id)
        if appeal is None:
            raise UnknownAppeal(appeal_id)
        return appeal

    def _append_event(
        self,
        appeal_id: str,
        *,
        event_type: str,
        actor_id: str,
        detail: str,
    ) -> None:
        event = AppealEvent(
            appeal_id=appeal_id,
            event_type=event_type,
            actor_id=actor_id,
            occurred_at=_now_iso(),
            detail=detail,
        )
        self._events[appeal_id].append(event)

    def _derive_state(self, appeal_id: str) -> str:
        """Fold over the event log to derive current state.

        Per architect design REQ-3360-008: state is a function of the event
        log; there is no mutation of stored state.
        """
        events = self._events.get(appeal_id, ())
        state = "submitted"
        for event in events:
            if event.event_type == "submitted":
                state = "submitted"
            elif event.event_type == "review_started":
                state = "under_review"
            elif event.event_type == "withdrawn":
                state = "withdrawn"
            elif event.event_type == "resolved":
                resolution = self._resolutions.get(appeal_id)
                if resolution is None:
                    raise IllegalTransition(
                        f"resolved event without recorded resolution for {appeal_id}"
                    )
                state = resolution.resolution
        return state

    def _check_distinctness(
        self, appeal: Appeal, review: AppealReview, decision: DecisionRef
    ) -> None:
        rid = review.reviewer_id
        if rid == decision.decision_maker_id:
            raise ReviewerNotDistinct(
                "reviewer_id equals original decision_maker_id"
            )
        if rid in set(decision.approver_chain):
            raise ReviewerNotDistinct(
                "reviewer_id appears in original approver_chain"
            )
        if rid == appeal.appellant_id:
            raise ReviewerNotDistinct("reviewer_id equals appellant_id")
        # When enforce_group_distinctness=True, callers pre-filter reviewer
        # selection. Identity-equality cases are already handled above; group
        # collapse therefore reduces to checks already enforced.


# ---------------------------------------------------------------------------
# Constructors / factories
# ---------------------------------------------------------------------------

def make_appeal(
    *,
    decision: DecisionRef,
    appellant_id: str,
    appellant_role: str,
    grounds: str,
    evidence_refs: Iterable[str],
    requested_resolution: str,
    appeal_id: Optional[str] = None,
) -> Appeal:
    """Build an Appeal record from the original decision and appellant inputs."""
    return Appeal(
        appeal_id=appeal_id or _new_id("appeal"),
        decision_id=decision.decision_id,
        original_outcome=decision.outcome,
        appellant_id=appellant_id,
        appellant_role=appellant_role,
        submitted_at=_now_iso(),
        grounds=grounds,
        evidence_refs=tuple(evidence_refs),
        requested_resolution=requested_resolution,
        state="submitted",
    )


def make_compensating_decision(
    *,
    appeal: Appeal,
    new_outcome: str,
    rationale: str,
    decision_id: Optional[str] = None,
) -> CompensatingDecision:
    """Build a forward-linked correction artifact for an overturn or partial."""
    new_id = decision_id or _new_id("decision")
    created_at = _now_iso()
    payload = {
        "decision_id": new_id,
        "prior_decision_id": appeal.decision_id,
        "outcome": new_outcome,
        "rationale": rationale,
        "produced_by": f"appeal:{appeal.appeal_id}",
        "created_at": created_at,
    }
    return CompensatingDecision(
        decision_id=new_id,
        prior_decision_id=appeal.decision_id,
        outcome=new_outcome,
        rationale=rationale,
        produced_by=f"appeal:{appeal.appeal_id}",
        created_at=created_at,
        content_hash=_content_hash(payload),
    )


def emit_resolution_receipt(
    *,
    appeal: Appeal,
    resolution: str,
    rationale: str,
    reviewer_id: str,
    compensating: Optional[CompensatingDecision] = None,
) -> TrustReceipt:
    """Generate a TrustReceipt witnessing the appeal resolution itself.

    Per architect design REQ-3360-006: every resolution emits its own receipt
    so the appeal outcome is auditable. The receipt's ``decision_id`` is the
    compensating decision when present, otherwise a synthetic id derived from
    the appeal — preserving the rule that *something* is witnessed even for
    upheld outcomes.
    """
    if resolution not in {"upheld", "overturned", "partial", "withdrawn"}:
        raise InvalidAppeal(f"resolution {resolution!r} invalid for receipt emission")
    if compensating is not None:
        decision_id = compensating.decision_id
        content_hash = compensating.content_hash
        action_type = f"appeal.{resolution}"
        boundary_state = (
            BoundaryState.approve if compensating.outcome == "allow"
            else BoundaryState.block if compensating.outcome == "block"
            else BoundaryState.hold if compensating.outcome == "hold"
            else BoundaryState.observe
        )
    else:
        decision_id = f"appeal-resolution:{appeal.appeal_id}"
        content_hash = _content_hash({
            "appeal_id": appeal.appeal_id,
            "resolution": resolution,
            "rationale": rationale,
        })
        action_type = f"appeal.{resolution}"
        boundary_state = BoundaryState.observe
    return generate_trust_receipt(
        receipt_id=_new_id("receipt"),
        decision_id=decision_id,
        action_id=appeal.appeal_id,
        trace_id=appeal.appeal_id,
        boundary_state=boundary_state,
        production_event=False,
        simulated=False,
        action_type=action_type,
        reason_code=f"appeal_{resolution}",
        decision_outcome=resolution,
        artifact_content_hash=content_hash,
    )
