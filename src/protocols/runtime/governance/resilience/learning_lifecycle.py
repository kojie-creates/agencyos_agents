"""Learning lifecycle state machine (WQ-UNI-3295).

See docs/architecture/cluster_5b_governance_resilience.md section 3.3.

Public surface:
- `submit_observation`        — None -> observation
- `promote_to_recommendation` — observation -> recommendation
- `promote_to_proposal`       — recommendation -> proposal
- `approve_proposal`          — proposal -> approved (named approver != author)
- `apply_approved`            — approved -> applied (REQ 3295-R6 sole path)
- `withdraw`                  — observation|recommendation|proposal -> withdrawn
- `reject`                    — proposal -> rejected
- `LearningReceiptLedger.replay(proposal_id)` — REQ 3295-R9 idempotent rebuild
- `export_ledger(*, since=None)` — REQ 3295-R10 deterministic audit export

Every transition returns `(new_proposal, receipt)` and appends the receipt
to the JSONL store via `store.append_learning_receipt`. Transition logic
is pure; the store is the only side-effect surface.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Mapping

from .learning_receipt import (
    AuthorityConflictError,
    IllegalTransitionError,
    LearningLifecycleError,  # noqa: F401  (re-exported for callers)
    LearningProposal,
    LearningReceipt,
    LearningState,
    PayloadMutationError,
    ProposalNotFoundError,
    TERMINAL_STATES,  # noqa: F401  (re-exported for callers)
    compute_payload_hash,
)
from .store import ResilienceStore, get_default_store


# REQ 3295-R4 — Legal transition table.
# Keyed by (from_state, to_state). None denotes the bootstrap transition
# (submit_observation).
_LEGAL_TRANSITIONS: frozenset[tuple[LearningState | None, LearningState]] = frozenset(
    {
        (None, LearningState.observation),
        (LearningState.observation, LearningState.recommendation),
        (LearningState.recommendation, LearningState.proposal),
        (LearningState.proposal, LearningState.approved),
        (LearningState.approved, LearningState.applied),
        (LearningState.observation, LearningState.withdrawn),
        (LearningState.recommendation, LearningState.withdrawn),
        (LearningState.proposal, LearningState.withdrawn),
        (LearningState.proposal, LearningState.rejected),
    }
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_receipt_id() -> str:
    return str(uuid.uuid4())


def _assert_legal(from_state: LearningState | None, to_state: LearningState) -> None:
    if (from_state, to_state) not in _LEGAL_TRANSITIONS:
        raise IllegalTransitionError(
            f"illegal transition {from_state} -> {to_state}"
        )


def _build_receipt(
    *,
    proposal_id: str,
    from_state: LearningState | None,
    to_state: LearningState,
    actor_id: str,
    actor_role: str,
    reason: str,
    payload_hash: str,
) -> LearningReceipt:
    return LearningReceipt(
        receipt_id=_new_receipt_id(),
        proposal_id=proposal_id,
        from_state=from_state,
        to_state=to_state,
        actor_id=actor_id,
        actor_role=actor_role,
        reason=reason,
        recorded_at=_utc_now_iso(),
        payload_hash=payload_hash,
    )


def _append(store: ResilienceStore | None, receipt: LearningReceipt) -> None:
    target = store if store is not None else get_default_store()
    target.append_learning_receipt(receipt.to_dict())


def _check_hash_invariant(proposal: LearningProposal) -> str:
    """REQ 3295-R8 — payload hash must match the last receipt's hash."""
    current_hash = compute_payload_hash(proposal.proposed_policy_delta)
    if proposal.history:
        last_hash = proposal.history[-1].payload_hash
        if current_hash != last_hash:
            raise PayloadMutationError(
                "proposed_policy_delta hash drifted mid-lifecycle"
            )
    return current_hash


# ----------------------------------------------------------------- submit
def submit_observation(
    *,
    proposal_id: str,
    observation_author: str,
    pattern_source: str,
    proposed_policy_delta: Mapping[str, Any],
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    """REQ 3295-R4 — bootstrap a proposal in `observation` state."""
    _assert_legal(None, LearningState.observation)
    payload_hash = compute_payload_hash(proposed_policy_delta)
    receipt = _build_receipt(
        proposal_id=proposal_id,
        from_state=None,
        to_state=LearningState.observation,
        actor_id=observation_author,
        actor_role="observer",
        reason=reason,
        payload_hash=payload_hash,
    )
    proposal = LearningProposal(
        proposal_id=proposal_id,
        created_at=receipt.recorded_at,
        observation_author=observation_author,
        pattern_source=pattern_source,
        proposed_policy_delta=dict(proposed_policy_delta),
        current_state=LearningState.observation,
        history=(receipt,),
    )
    _append(store, receipt)
    return proposal, receipt


# ----------------------------------------------------------------- internal advance
def _advance(
    proposal: LearningProposal,
    *,
    to_state: LearningState,
    actor_id: str,
    actor_role: str,
    reason: str,
    store: ResilienceStore | None,
) -> tuple[LearningProposal, LearningReceipt]:
    _assert_legal(proposal.current_state, to_state)
    payload_hash = _check_hash_invariant(proposal)
    receipt = _build_receipt(
        proposal_id=proposal.proposal_id,
        from_state=proposal.current_state,
        to_state=to_state,
        actor_id=actor_id,
        actor_role=actor_role,
        reason=reason,
        payload_hash=payload_hash,
    )
    new_proposal = LearningProposal(
        proposal_id=proposal.proposal_id,
        created_at=proposal.created_at,
        observation_author=proposal.observation_author,
        pattern_source=proposal.pattern_source,
        proposed_policy_delta=proposal.proposed_policy_delta,
        current_state=to_state,
        history=proposal.history + (receipt,),
    )
    _append(store, receipt)
    return new_proposal, receipt


# ----------------------------------------------------------------- promotions
def promote_to_recommendation(
    proposal: LearningProposal,
    *,
    actor_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    return _advance(
        proposal,
        to_state=LearningState.recommendation,
        actor_id=actor_id,
        actor_role="reviewer",
        reason=reason,
        store=store,
    )


def promote_to_proposal(
    proposal: LearningProposal,
    *,
    actor_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    return _advance(
        proposal,
        to_state=LearningState.proposal,
        actor_id=actor_id,
        actor_role="reviewer",
        reason=reason,
        store=store,
    )


def approve_proposal(
    proposal: LearningProposal,
    *,
    approver_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    """REQ 3295-R5 — Witness tetrad: approver MUST differ from author."""
    if approver_id == proposal.observation_author:
        raise AuthorityConflictError(
            "approver_id must differ from observation_author"
        )
    return _advance(
        proposal,
        to_state=LearningState.approved,
        actor_id=approver_id,
        actor_role="approver",
        reason=reason,
        store=store,
    )


def apply_approved(
    proposal: LearningProposal,
    *,
    applier_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    """REQ 3295-R6 — the SOLE path that sets `current_state == applied`."""
    return _advance(
        proposal,
        to_state=LearningState.applied,
        actor_id=applier_id,
        actor_role="applier",
        reason=reason,
        store=store,
    )


def withdraw(
    proposal: LearningProposal,
    *,
    actor_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    return _advance(
        proposal,
        to_state=LearningState.withdrawn,
        actor_id=actor_id,
        actor_role="observer",
        reason=reason,
        store=store,
    )


def reject(
    proposal: LearningProposal,
    *,
    actor_id: str,
    reason: str,
    store: ResilienceStore | None = None,
) -> tuple[LearningProposal, LearningReceipt]:
    return _advance(
        proposal,
        to_state=LearningState.rejected,
        actor_id=actor_id,
        actor_role="approver",
        reason=reason,
        store=store,
    )


# ----------------------------------------------------------------- ledger
class LearningReceiptLedger:
    """REQ 3295-R9 — replay proposals from append-only JSONL store."""

    def __init__(self, store: ResilienceStore | None = None) -> None:
        self._store = store if store is not None else get_default_store()

    def _all_receipts(self) -> list[LearningReceipt]:
        return [LearningReceipt.from_dict(d) for d in self._store.iter_learning_receipts()]

    def replay(self, proposal_id: str) -> LearningProposal:
        receipts = [r for r in self._all_receipts() if r.proposal_id == proposal_id]
        if not receipts:
            raise ProposalNotFoundError(f"no receipts for proposal_id={proposal_id!r}")
        # Order by recorded_at to be deterministic regardless of file order.
        receipts.sort(key=lambda r: r.recorded_at)
        first = receipts[0]
        if first.from_state is not None or first.to_state is not LearningState.observation:
            raise LearningLifecycleError(
                f"ledger for {proposal_id!r} does not start with submit_observation"
            )
        # Reconstruct proposal incrementally to validate each transition.
        history: tuple[LearningReceipt, ...] = ()
        current_state: LearningState | None = None
        for r in receipts:
            _assert_legal(current_state, r.to_state)
            history = history + (r,)
            current_state = r.to_state
        assert current_state is not None  # pragma: no cover  (loop guarantees set)
        # Payload is opaque on replay; we surface the last known hash via history.
        # The reconstructed proposal carries an empty delta marker because the
        # delta is not stored in receipts (only its hash). Callers needing the
        # original delta must consult external persistence.
        return LearningProposal(
            proposal_id=proposal_id,
            created_at=first.recorded_at,
            observation_author=first.actor_id,
            pattern_source="<replayed>",
            proposed_policy_delta={"__payload_hash__": first.payload_hash},
            current_state=current_state,
            history=history,
        )


def export_ledger(
    *,
    since: str | None = None,
    store: ResilienceStore | None = None,
) -> dict[str, Any]:
    """REQ 3295-R10 — deterministic audit export sorted by recorded_at."""
    target = store if store is not None else get_default_store()
    receipts = [LearningReceipt.from_dict(d) for d in target.iter_learning_receipts()]
    if since is not None:
        receipts = [r for r in receipts if r.recorded_at >= since]
    receipts.sort(key=lambda r: (r.recorded_at, r.receipt_id))
    return {
        "schema_version": "1",
        "generated_at": _utc_now_iso(),
        "receipts": [r.to_dict() for r in receipts],
    }
