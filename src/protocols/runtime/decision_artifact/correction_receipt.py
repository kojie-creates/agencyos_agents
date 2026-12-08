"""WQ-UNI-3355: Claim Retraction and Correction Receipt.

CorrectionReceipt extends TrustReceipt to record when a public, audit, or
product claim is corrected or withdrawn. Downstream consumers may inspect
the receipt's propagation_status to see whether the correction has been
published to each known surface.

Design summary (per cluster_4b_claim_honesty_unified_architect_design.md §4.2):

  CorrectionReceipt(TrustReceipt)
    corrects_claim_id: str
    correction_kind: Literal['clarify','replace','withdraw','partial_retract']
    prior_claim_hash: str
    new_claim_hash: str | None        # None iff correction_kind == 'withdraw'
    rationale: str                    # non-empty
    issued_by: str
    issued_at: datetime (ISO-8601 str)
    propagation_status: dict[Surface, PropagationState]
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional, Protocol, runtime_checkable


class CorrectionKind(str, Enum):
    clarify = "clarify"
    replace = "replace"
    withdraw = "withdraw"
    partial_retract = "partial_retract"


class PropagationState(str, Enum):
    pending = "pending"
    published = "published"
    failed = "failed"
    not_applicable = "not_applicable"


class ValidationError(ValueError):
    """Raised when a CorrectionReceipt fails schema validation."""


_REQUIRED_FIELDS = (
    "receipt_id",
    "corrects_claim_id",
    "correction_kind",
    "prior_claim_hash",
    "rationale",
    "issued_by",
    "issued_at",
)


@dataclass
class CorrectionReceipt:
    """Receipt recording a correction or withdrawal of a prior claim.

    Conceptually extends TrustReceipt (the design spec uses inheritance
    notation). Implemented as a standalone dataclass because TrustReceipt
    is frozen and demands a substantial set of governance fields unrelated
    to the claim-honesty substrate. The two records are joined at query
    time via ReceiptIndex.
    """

    receipt_id: str
    corrects_claim_id: str
    correction_kind: CorrectionKind
    prior_claim_hash: str
    new_claim_hash: Optional[str]
    rationale: str
    issued_by: str
    issued_at: str
    propagation_status: dict[str, PropagationState] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Coerce string enum values into proper enum instances for ergonomics.
        if not isinstance(self.correction_kind, CorrectionKind):
            try:
                self.correction_kind = CorrectionKind(self.correction_kind)
            except ValueError as exc:
                raise ValidationError(f"invalid correction_kind: {self.correction_kind!r}") from exc

        for name in _REQUIRED_FIELDS:
            value = getattr(self, name)
            if value is None or (isinstance(value, str) and not value):
                raise ValidationError(f"{name} must be non-empty")

        if self.correction_kind == CorrectionKind.withdraw:
            if self.new_claim_hash is not None:
                raise ValidationError(
                    "withdraw correction must not specify new_claim_hash"
                )
        else:
            if not self.new_claim_hash:
                raise ValidationError(
                    f"correction_kind={self.correction_kind.value} requires non-empty new_claim_hash"
                )

        # Coerce propagation_status entries to PropagationState.
        coerced: dict[str, PropagationState] = {}
        for surface, state in self.propagation_status.items():
            if not isinstance(surface, str) or not surface:
                raise ValidationError("propagation_status surface keys must be non-empty strings")
            coerced[surface] = _coerce_state(state)
        self.propagation_status = coerced

    # ------------------------------------------------------------------
    # Propagation map operations (REQ-2)
    # ------------------------------------------------------------------

    def set_propagation(self, surface: str, state: PropagationState | str) -> None:
        """Update the propagation status for one surface.

        Other surface entries are left untouched. Concurrent updates against
        the same receipt are serialized via the per-instance lock.
        """
        if not surface:
            raise ValidationError("surface must be non-empty")
        coerced = _coerce_state(state)
        with self._lock:
            self.propagation_status[surface] = coerced

    def propagation_for(self, surface: str) -> Optional[PropagationState]:
        with self._lock:
            return self.propagation_status.get(surface)

    # ------------------------------------------------------------------
    # Serialization (REQ-1)
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            propagation = {k: v.value for k, v in self.propagation_status.items()}
        return {
            "receipt_id": self.receipt_id,
            "corrects_claim_id": self.corrects_claim_id,
            "correction_kind": self.correction_kind.value,
            "prior_claim_hash": self.prior_claim_hash,
            "new_claim_hash": self.new_claim_hash,
            "rationale": self.rationale,
            "issued_by": self.issued_by,
            "issued_at": self.issued_at,
            "propagation_status": propagation,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CorrectionReceipt":
        missing = [name for name in _REQUIRED_FIELDS if name not in data]
        if missing:
            raise ValidationError(f"missing required fields: {sorted(missing)}")
        propagation_raw = data.get("propagation_status") or {}
        if not isinstance(propagation_raw, Mapping):
            raise ValidationError("propagation_status must be a mapping")
        return cls(
            receipt_id=data["receipt_id"],
            corrects_claim_id=data["corrects_claim_id"],
            correction_kind=data["correction_kind"],
            prior_claim_hash=data["prior_claim_hash"],
            new_claim_hash=data.get("new_claim_hash"),
            rationale=data["rationale"],
            issued_by=data["issued_by"],
            issued_at=data["issued_at"],
            propagation_status=dict(propagation_raw),
        )

    def has_open_correction(self) -> bool:
        """A correction is open if any surface is pending or failed.

        An empty propagation map is treated as open (no surface has confirmed
        publication of the correction yet).
        """
        with self._lock:
            if not self.propagation_status:
                return True
            return any(
                s in (PropagationState.pending, PropagationState.failed)
                for s in self.propagation_status.values()
            )


# ---------------------------------------------------------------------------
# WQ-UNI-3370: Runtime decision correction extensions
# ---------------------------------------------------------------------------


class DecisionKind(str, Enum):
    approval = "approval"
    denial = "denial"
    evidence_admit = "evidence_admit"
    evidence_reject = "evidence_reject"
    reviewer_assignment = "reviewer_assignment"


class DecisionPropagationState(str, Enum):
    pending = "pending"
    re_evaluated = "re_evaluated"
    unchanged = "unchanged"
    failed = "failed"


class SelfSupersessionError(ValueError):
    """Raised when a runtime correction tries to supersede its own corrects_decision_id."""


class ImmutableReceiptError(RuntimeError):
    """Raised when a caller attempts to delete or mutate an immutable runtime receipt."""


@runtime_checkable
class DecisionStoreProtocol(Protocol):
    """Minimal protocol for the decision artifact store needed by REQ-2.

    Any object exposing ``get(decision_id) -> object | None`` satisfies this.
    """

    def get(self, decision_id: str) -> Any: ...  # pragma: no cover - protocol stub


_RUNTIME_REQUIRED_FIELDS = (
    "corrects_decision_id",
    "decision_kind",
    "prior_outcome",
)


@dataclass
class RuntimeCorrectionReceipt(CorrectionReceipt):
    """Runtime governance decision correction receipt (WQ-UNI-3370).

    Extends :class:`CorrectionReceipt` (3355) via dataclass inheritance so the
    base claim-correction fields remain available unchanged. Adds the runtime
    decision dimension (which decision was corrected, what the prior/new
    outcome were, and a per-downstream propagation map at decision
    granularity).
    """

    corrects_decision_id: str = ""
    decision_kind: DecisionKind = DecisionKind.approval
    prior_outcome: Any = None
    new_outcome: Any = None
    superseded_by_decision_id: Optional[str] = None
    affected_downstream_decisions: dict[str, DecisionPropagationState] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        super().__post_init__()

        if not isinstance(self.decision_kind, DecisionKind):
            try:
                self.decision_kind = DecisionKind(self.decision_kind)
            except ValueError as exc:
                raise ValidationError(
                    f"invalid decision_kind: {self.decision_kind!r}"
                ) from exc

        if not self.corrects_decision_id:
            raise ValidationError("corrects_decision_id must be non-empty")
        if self.prior_outcome is None:
            raise ValidationError("prior_outcome must be provided")

        if (
            self.superseded_by_decision_id is not None
            and self.superseded_by_decision_id == self.corrects_decision_id
        ):
            raise SelfSupersessionError(
                f"decision {self.corrects_decision_id!r} cannot supersede itself"
            )

        coerced_downstream: dict[str, DecisionPropagationState] = {}
        for did, state in self.affected_downstream_decisions.items():
            if not isinstance(did, str) or not did:
                raise ValidationError(
                    "affected_downstream_decisions keys must be non-empty strings"
                )
            coerced_downstream[did] = _coerce_decision_state(state)
        self.affected_downstream_decisions = coerced_downstream

    # ------------------------------------------------------------------
    # REQ-2: per-decision propagation map
    # ------------------------------------------------------------------

    def set_downstream(
        self,
        decision_id: str,
        state: DecisionPropagationState | str,
    ) -> None:
        if not decision_id:
            raise ValidationError("decision_id must be non-empty")
        coerced = _coerce_decision_state(state)
        with self._lock:
            self.affected_downstream_decisions[decision_id] = coerced

    def downstream_for(
        self, decision_id: str
    ) -> Optional[DecisionPropagationState]:
        with self._lock:
            return self.affected_downstream_decisions.get(decision_id)

    def validate_downstream_against_store(
        self, store: DecisionStoreProtocol
    ) -> None:
        """REQ-2: every downstream decision_id must exist in the store.

        Raises :class:`ValidationError` listing missing ids.
        """
        missing: list[str] = []
        with self._lock:
            ids = list(self.affected_downstream_decisions.keys())
        for did in ids:
            if store.get(did) is None:
                missing.append(did)
        if missing:
            raise ValidationError(
                f"affected downstream decisions not present in store: {sorted(missing)}"
            )

    def apply_withdraw_cascade(self) -> None:
        """REQ-3: when an approval is withdrawn, mark every downstream pending.

        Idempotent. No-op when conditions are not met.
        """
        if (
            self.decision_kind != DecisionKind.approval
            or self.correction_kind != CorrectionKind.withdraw
        ):
            return
        with self._lock:
            for did in list(self.affected_downstream_decisions.keys()):
                self.affected_downstream_decisions[did] = (
                    DecisionPropagationState.pending
                )

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        with self._lock:
            downstream = {
                k: v.value for k, v in self.affected_downstream_decisions.items()
            }
        base.update(
            {
                "corrects_decision_id": self.corrects_decision_id,
                "decision_kind": self.decision_kind.value,
                "prior_outcome": self.prior_outcome,
                "new_outcome": self.new_outcome,
                "superseded_by_decision_id": self.superseded_by_decision_id,
                "affected_downstream_decisions": downstream,
            }
        )
        return base

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RuntimeCorrectionReceipt":
        missing = [name for name in _REQUIRED_FIELDS if name not in data]
        if missing:
            raise ValidationError(f"missing required fields: {sorted(missing)}")
        runtime_missing = [n for n in _RUNTIME_REQUIRED_FIELDS if n not in data]
        if runtime_missing:
            raise ValidationError(
                f"missing runtime correction fields: {sorted(runtime_missing)}"
            )
        propagation_raw = data.get("propagation_status") or {}
        if not isinstance(propagation_raw, Mapping):
            raise ValidationError("propagation_status must be a mapping")
        downstream_raw = data.get("affected_downstream_decisions") or {}
        if not isinstance(downstream_raw, Mapping):
            raise ValidationError("affected_downstream_decisions must be a mapping")
        return cls(
            receipt_id=data["receipt_id"],
            corrects_claim_id=data["corrects_claim_id"],
            correction_kind=data["correction_kind"],
            prior_claim_hash=data["prior_claim_hash"],
            new_claim_hash=data.get("new_claim_hash"),
            rationale=data["rationale"],
            issued_by=data["issued_by"],
            issued_at=data["issued_at"],
            propagation_status=dict(propagation_raw),
            corrects_decision_id=data["corrects_decision_id"],
            decision_kind=data["decision_kind"],
            prior_outcome=data["prior_outcome"],
            new_outcome=data.get("new_outcome"),
            superseded_by_decision_id=data.get("superseded_by_decision_id"),
            affected_downstream_decisions=dict(downstream_raw),
        )


def _coerce_decision_state(
    state: DecisionPropagationState | str,
) -> DecisionPropagationState:
    if isinstance(state, DecisionPropagationState):
        return state
    if isinstance(state, str):
        try:
            return DecisionPropagationState(state)
        except ValueError as exc:
            raise ValidationError(
                f"invalid decision propagation state: {state!r}"
            ) from exc
    raise ValidationError(
        f"decision propagation state must be str or DecisionPropagationState, got {type(state).__name__}"
    )


def _coerce_state(state: PropagationState | str) -> PropagationState:
    if isinstance(state, PropagationState):
        return state
    if isinstance(state, str):
        try:
            return PropagationState(state)
        except ValueError as exc:
            raise ValidationError(f"invalid propagation state: {state!r}") from exc
    raise ValidationError(f"propagation state must be str or PropagationState, got {type(state).__name__}")
