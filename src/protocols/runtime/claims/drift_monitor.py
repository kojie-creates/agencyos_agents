"""WQ-UNI-3352: Public Claim Drift Monitor.

Resolves each registered claim's ``evidence_locator`` to a current
runtime value, compares it against the asserted value, and emits a
:class:`PublicClaimDriftEvent` when the values disagree or the claim has
not been verified within the tolerance window. Drift events flagged with
``auto_correct=True`` enqueue a :class:`CorrectionReceipt` draft for
human review (REQ-5 → 3355 workflow).

Design references:
    team/handoffs/cluster_4b_claim_honesty_unified_architect_design.md
    §3 WQ-UNI-3352 REQ-1..REQ-5, §4.2 CorrectionReceipt.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from src.protocols.runtime.claims.store import Claim, ClaimStore, claim_store as default_claim_store
from src.protocols.runtime.decision_artifact.correction_receipt import (
    CorrectionKind,
    CorrectionReceipt,
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class UnknownClaimKindError(KeyError):
    """Raised when no resolver is registered for a claim_kind."""


# ---------------------------------------------------------------------------
# Result and event dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvaluationResult:
    """Outcome of resolving one claim's evidence locator."""

    claim_id: str
    current_value: Any
    asserted_value: Any
    agreement: bool
    evaluated_at: datetime


# Severity ordering mirrors the project-wide convention used in
# governance modules (low < medium < high < critical).
_SEVERITY_BY_KIND: dict[str, str] = {
    "engine_count": "high",
    "coverage_percent": "medium",
    "pricing_tier": "high",
    "deployment_status": "critical",
}
_DEFAULT_SEVERITY = "medium"


def _severity_for(claim_kind: str) -> str:
    return _SEVERITY_BY_KIND.get(claim_kind, _DEFAULT_SEVERITY)


@dataclass(frozen=True)
class PublicClaimDriftEvent:
    """Drift event emitted when an evaluation disagrees or is stale."""

    claim_id: str
    claim_kind: str
    current_value: Any
    asserted_value: Any
    severity: str
    evaluated_at: datetime
    reason: str  # "disagreement" | "stale"
    auto_correct: bool = False


# ---------------------------------------------------------------------------
# Resolver registry (REQ-4)
# ---------------------------------------------------------------------------


Resolver = Callable[[Claim], Any]
_RESOLVERS: dict[str, Resolver] = {}
_RESOLVER_LOCK = threading.Lock()


def register_resolver(claim_kind: str, resolver: Resolver) -> None:
    """Register (or replace) a resolver for a claim_kind."""
    if not claim_kind:
        raise ValueError("claim_kind must be non-empty")
    if not callable(resolver):
        raise TypeError("resolver must be callable")
    with _RESOLVER_LOCK:
        _RESOLVERS[claim_kind] = resolver


def resolver_for(claim_kind: str) -> Resolver:
    """Look up a resolver. Raises :class:`UnknownClaimKindError` if absent."""
    with _RESOLVER_LOCK:
        try:
            return _RESOLVERS[claim_kind]
        except KeyError as exc:
            raise UnknownClaimKindError(claim_kind) from exc


# ----- Built-in resolvers --------------------------------------------------
#
# Each built-in treats the claim's ``evidence_locator`` as a zero-arg
# callable returning the current runtime value. This is the simplest
# locator shape (callable) named in REQ-2; richer shapes (file metric,
# SQL query, external probe) are wired by registering a custom resolver
# that interprets the locator accordingly. Keeping the built-ins uniform
# avoids speculative I/O coupling at the substrate layer.


def _callable_resolver(claim: Claim) -> Any:
    locator = claim.evidence_locator
    if not callable(locator):
        raise TypeError(
            f"built-in resolver for {claim.claim_kind!r} requires a callable "
            f"evidence_locator; got {type(locator).__name__}"
        )
    return locator()


def _register_builtins() -> None:
    for kind in ("engine_count", "coverage_percent", "pricing_tier", "deployment_status"):
        register_resolver(kind, _callable_resolver)


_register_builtins()


# ---------------------------------------------------------------------------
# Correction-receipt draft queue (REQ-5)
# ---------------------------------------------------------------------------


@dataclass
class CorrectionDraftQueue:
    """In-memory queue of CorrectionReceipt drafts awaiting review."""

    drafts: list[CorrectionReceipt] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def enqueue(self, receipt: CorrectionReceipt) -> None:
        with self._lock:
            self.drafts.append(receipt)

    def pending(self) -> list[CorrectionReceipt]:
        with self._lock:
            return list(self.drafts)

    def __len__(self) -> int:
        with self._lock:
            return len(self.drafts)


_default_queue = CorrectionDraftQueue()


def default_draft_queue() -> CorrectionDraftQueue:
    return _default_queue


# ---------------------------------------------------------------------------
# Evaluator
# ---------------------------------------------------------------------------


def _hash_for(value: Any) -> str:
    # Deterministic, dependency-free identifier for the prior/new claim
    # contents in the draft receipt. Stable for hashable + repr-stable
    # values; sufficient for an in-review draft (3355 owns the real
    # signing/serialization).
    return f"sha256-placeholder:{hash(repr(value)) & 0xFFFFFFFF:08x}"


class ClaimEvaluator:
    """Evaluates claims against current runtime values and emits drift events."""

    def __init__(
        self,
        store: Optional[ClaimStore] = None,
        tolerance_window: timedelta = timedelta(days=7),
        draft_queue: Optional[CorrectionDraftQueue] = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._store = store if store is not None else default_claim_store
        self._tolerance = tolerance_window
        self._queue = draft_queue if draft_queue is not None else _default_queue
        self._clock = clock

    # ----- REQ-2 ----------------------------------------------------------

    def evaluate(self, claim_id: str) -> EvaluationResult:
        claim = self._store.get(claim_id)
        resolver = resolver_for(claim.claim_kind)
        current = resolver(claim)
        evaluated_at = self._clock()
        return EvaluationResult(
            claim_id=claim.claim_id,
            current_value=current,
            asserted_value=claim.asserted_runtime_value,
            agreement=(current == claim.asserted_runtime_value),
            evaluated_at=evaluated_at,
        )

    # ----- REQ-3 ----------------------------------------------------------

    def detect_drift(
        self,
        claim_id: str,
        *,
        auto_correct: bool = False,
    ) -> Optional[PublicClaimDriftEvent]:
        """Evaluate the claim and, if it has drifted, return an event.

        Drift = the evaluation disagrees with the asserted value OR the
        time since ``last_verified_at`` exceeds ``tolerance_window``.
        When ``auto_correct`` is True, a CorrectionReceipt draft is
        enqueued for review (REQ-5).
        """
        result = self.evaluate(claim_id)
        claim = self._store.get(claim_id)
        stale = (result.evaluated_at - claim.last_verified_at) > self._tolerance

        if result.agreement and not stale:
            return None

        reason = "disagreement" if not result.agreement else "stale"
        event = PublicClaimDriftEvent(
            claim_id=claim.claim_id,
            claim_kind=claim.claim_kind,
            current_value=result.current_value,
            asserted_value=result.asserted_value,
            severity=_severity_for(claim.claim_kind),
            evaluated_at=result.evaluated_at,
            reason=reason,
            auto_correct=auto_correct,
        )

        if auto_correct:
            self._enqueue_correction(claim, event)

        return event

    # ----- REQ-5 ----------------------------------------------------------

    def _enqueue_correction(
        self,
        claim: Claim,
        event: PublicClaimDriftEvent,
    ) -> CorrectionReceipt:
        draft = CorrectionReceipt(
            receipt_id=f"draft:{claim.claim_id}:{event.evaluated_at.isoformat()}",
            corrects_claim_id=claim.claim_id,
            correction_kind=CorrectionKind.replace,
            prior_claim_hash=_hash_for(event.asserted_value),
            new_claim_hash=_hash_for(event.current_value),
            rationale=(
                f"Automated drift detection: claim {claim.claim_id!r} "
                f"({claim.claim_kind}) {event.reason}. "
                f"asserted={event.asserted_value!r} current={event.current_value!r}."
            ),
            issued_by="drift_monitor",
            issued_at=event.evaluated_at.isoformat(),
        )
        self._queue.enqueue(draft)
        return draft

    # Convenience: sweep the whole store.

    def sweep(
        self,
        *,
        auto_correct: bool = False,
    ) -> list[PublicClaimDriftEvent]:
        events: list[PublicClaimDriftEvent] = []
        for claim in list(self._store):
            event = self.detect_drift(claim.claim_id, auto_correct=auto_correct)
            if event is not None:
                events.append(event)
        return events


