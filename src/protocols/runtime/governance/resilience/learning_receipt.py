"""Learning lifecycle schema (WQ-UNI-3295).

See docs/architecture/cluster_5b_governance_resilience.md section 3.3.

Module owns:
- `LearningState` enum (7 values, terminal set `{applied, withdrawn, rejected}`).
- `LearningReceipt` frozen dataclass with deterministic `payload_hash`
  (sha256 of `json.dumps(payload, sort_keys=True)`).
- `LearningProposal` frozen dataclass with immutable `history` tuple.
- Exception hierarchy rooted at `LearningLifecycleError`.

Pure schema module: no I/O, no store coupling. Transitions live in
`learning_lifecycle.py`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class LearningState(str, Enum):
    """REQ 3295-R1 — 7-state lifecycle enum."""

    observation = "observation"
    recommendation = "recommendation"
    proposal = "proposal"
    approved = "approved"
    applied = "applied"
    withdrawn = "withdrawn"
    rejected = "rejected"


TERMINAL_STATES: frozenset[LearningState] = frozenset(
    {LearningState.applied, LearningState.withdrawn, LearningState.rejected}
)


# ---------------------------------------------------------------- exceptions
class LearningLifecycleError(Exception):
    """REQ 3295-R11 — base of all learning lifecycle errors."""


class IllegalTransitionError(LearningLifecycleError):
    """Raised when a transition is not in the legal table."""


class AuthorityConflictError(LearningLifecycleError):
    """Raised when approver_id == observation_author (Witness tetrad)."""


class PayloadMutationError(LearningLifecycleError):
    """Raised when proposed_policy_delta hash drifts mid-lifecycle."""


class ProposalNotFoundError(LearningLifecycleError):
    """Raised when ledger.replay cannot locate the proposal_id."""


# ---------------------------------------------------------------- helpers
def compute_payload_hash(payload: Mapping[str, Any]) -> str:
    """REQ 3295-R3 / R8 — deterministic sha256 over JSON-canonical payload."""
    canonical = json.dumps(dict(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- receipt
@dataclass(frozen=True)
class LearningReceipt:
    """REQ 3295-R3 — immutable lifecycle receipt."""

    receipt_id: str
    proposal_id: str
    from_state: LearningState | None
    to_state: LearningState
    actor_id: str
    actor_role: str
    reason: str
    recorded_at: str
    payload_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "receipt_id": self.receipt_id,
            "proposal_id": self.proposal_id,
            "from_state": self.from_state.value if self.from_state is not None else None,
            "to_state": self.to_state.value,
            "actor_id": self.actor_id,
            "actor_role": self.actor_role,
            "reason": self.reason,
            "recorded_at": self.recorded_at,
            "payload_hash": self.payload_hash,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LearningReceipt":
        from_state_raw = data.get("from_state")
        from_state = LearningState(from_state_raw) if from_state_raw is not None else None
        return cls(
            receipt_id=data["receipt_id"],
            proposal_id=data["proposal_id"],
            from_state=from_state,
            to_state=LearningState(data["to_state"]),
            actor_id=data["actor_id"],
            actor_role=data["actor_role"],
            reason=data["reason"],
            recorded_at=data["recorded_at"],
            payload_hash=data["payload_hash"],
        )


# ---------------------------------------------------------------- proposal
@dataclass(frozen=True)
class LearningProposal:
    """REQ 3295-R2 — proposal aggregate with immutable history.

    The dataclass is frozen and `history` is a tuple — both immutability
    contracts are structural, not advisory.

    REQ 3295-R6 — `__post_init__` rejects direct construction of a proposal
    whose `current_state` is `applied`. The only legal path to `applied`
    is through `apply_approved(...)` in `learning_lifecycle.py`, which
    constructs the new proposal from an existing `approved` instance via
    `_with_state` after appending the receipt to history.
    """

    proposal_id: str
    created_at: str
    observation_author: str
    pattern_source: str
    proposed_policy_delta: Mapping[str, Any]
    current_state: LearningState
    history: tuple[LearningReceipt, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        # REQ 3295-R6 — no constructor may produce an `applied` proposal
        # without a history that ends in an `applied` receipt produced via
        # the lifecycle. We approximate that contract structurally: if the
        # state is `applied`, the last receipt MUST have `to_state == applied`
        # AND `from_state == approved`. Empty history -> reject outright.
        if self.current_state is LearningState.applied:
            if not self.history:
                raise PayloadMutationError(
                    "cannot construct LearningProposal directly in 'applied' state"
                )
            last = self.history[-1]
            if last.to_state is not LearningState.applied or last.from_state is not LearningState.approved:
                raise PayloadMutationError(
                    "applied state requires last receipt approved->applied"
                )
