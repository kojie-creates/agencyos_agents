"""Counterfactual review engine (WQ-UNI-3292).

REQ 3292-R4: ``DimensionEvaluator`` pure callable contract.
REQ 3292-R5: ``DimensionEvaluatorSet`` requires all 6 dimensions.
REQ 3292-R7: Evaluator exceptions captured as ``unknowable`` with reason.
REQ 3292-R9: No-action invariant — no mutate/retry/lifecycle calls.
REQ 3292-R10: Source-decision linkage required.
REQ 3292-R11: Audit export deterministic.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol

from .dimension import Dimension, FlipDirection
from .explanation_receipt import (
    CounterfactualReviewError,
    DimensionCounterfactual,
    EvaluatorCoverageError,
    ExplanationReceipt,
    FabricatedDeltaError,
    SourceDecisionMissingError,
)


class DimensionEvaluator(Protocol):
    """Pure callable: (decision) -> DimensionCounterfactual (REQ 3292-R4)."""

    def __call__(self, decision: Any) -> DimensionCounterfactual: ...


@dataclass(frozen=True)
class DimensionEvaluatorSet:
    """Immutable set of evaluators, one per Dimension (REQ 3292-R5)."""

    evaluators: Mapping[Dimension, DimensionEvaluator]

    def __post_init__(self) -> None:
        required = set(Dimension)
        provided = set(self.evaluators.keys())
        missing = required - provided
        if missing:
            missing_names = sorted(d.value for d in missing)
            raise EvaluatorCoverageError(
                f"DimensionEvaluatorSet missing evaluators for: {missing_names}"
            )
        extra = provided - required
        if extra:  # pragma: no cover - dict[Dimension, ...] keys cannot exceed enum
            raise EvaluatorCoverageError(f"unexpected evaluator keys: {extra}")

    def hash(self) -> str:
        """sha256 over the sorted list of evaluator ids.

        Each evaluator's id is its ``id`` attribute when present, else its
        ``__qualname__``/``__name__``, else ``repr``.
        """
        ids = [_evaluator_id(self.evaluators[d]) for d in Dimension]
        ids_sorted = sorted(ids)
        canonical = json.dumps(ids_sorted, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()


def _evaluator_id(ev: DimensionEvaluator) -> str:
    explicit = getattr(ev, "id", None)
    if isinstance(explicit, str) and explicit:
        return explicit
    qual = getattr(ev, "__qualname__", None)
    if isinstance(qual, str) and qual:
        return qual
    name = getattr(ev, "__name__", None)
    if isinstance(name, str) and name:
        return name
    return repr(ev)  # pragma: no cover - all callables have __qualname__ or __name__


def review(
    decision: Any,
    *,
    evaluators: DimensionEvaluatorSet,
    now: str,
) -> ExplanationReceipt:
    """Run all 6 evaluators and assemble an ExplanationReceipt.

    REQ 3292-R7: evaluator exceptions captured as unknowable + reason.
    REQ 3292-R10: empty/null decision_id raises SourceDecisionMissingError.
    """
    decision_id = getattr(decision, "decision_id", None)
    if not decision_id:
        raise SourceDecisionMissingError("decision.decision_id must be a non-empty string")

    outcome = getattr(decision, "outcome", None)
    if outcome not in ("admitted", "blocked"):
        raise SourceDecisionMissingError(
            f"decision.outcome must be 'admitted' or 'blocked'; got {outcome!r}"
        )

    results: list[DimensionCounterfactual] = []
    for dim in Dimension:
        evaluator = evaluators.evaluators[dim]
        try:
            cf = evaluator(decision)
        except Exception as exc:  # noqa: BLE001 - REQ 3292-R7 explicit capture
            cf = DimensionCounterfactual(
                dimension=dim,
                direction=FlipDirection.unknowable,
                minimal_delta={},
                confidence="low",
                reason=f"evaluator_error:{type(exc).__name__}: {exc}",
            )
        if cf.dimension != dim:
            cf = DimensionCounterfactual(
                dimension=dim,
                direction=FlipDirection.unknowable,
                minimal_delta={},
                confidence="low",
                reason=(
                    f"evaluator_error:DimensionMismatch: evaluator for {dim.value} "
                    f"returned {cf.dimension.value}"
                ),
            )
        results.append(cf)

    return ExplanationReceipt(
        explanation_id=str(uuid.uuid4()),
        source_decision_id=decision_id,
        source_decision_outcome=outcome,
        counterfactuals=tuple(results),
        generated_at=now,
        evaluator_set_hash=evaluators.hash(),
    )


def export_explanations(
    receipts: list[ExplanationReceipt],
    *,
    generated_at: str,
    since: str | None = None,
) -> dict[str, Any]:
    """Deterministic audit-export bundle (REQ 3292-R11).

    Sorts by ``generated_at`` ascending. ``since`` filters to receipts with
    ``generated_at > since``. ``json.dumps(..., sort_keys=True)`` callable on
    the returned dict yields stable output.
    """
    filtered = [r for r in receipts if since is None or r.generated_at > since]
    filtered.sort(key=lambda r: r.generated_at)
    return {
        "schema_version": "1",
        "generated_at": generated_at,
        "explanations": [r.to_dict() for r in filtered],
    }


__all__ = [
    "DimensionEvaluator",
    "DimensionEvaluatorSet",
    "review",
    "export_explanations",
    "DimensionCounterfactual",
    "ExplanationReceipt",
    "CounterfactualReviewError",
    "EvaluatorCoverageError",
    "FabricatedDeltaError",
    "SourceDecisionMissingError",
    "Dimension",
    "FlipDirection",
]
