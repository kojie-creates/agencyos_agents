"""ExplanationReceipt + DimensionCounterfactual schemas (WQ-UNI-3292).

REQ 3292-R3: ``DimensionCounterfactual`` frozen dataclass with honesty invariant.
REQ 3292-R6: Honesty invariant — no fabricated delta on no_flip/unknowable.
REQ 3292-R8: ``ExplanationReceipt`` frozen dataclass — exactly 6 dimension-ordered
counterfactuals, evaluator_set_hash, source decision linkage.
REQ 3292-R12: Custom exceptions subclass ``CounterfactualReviewError``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Tuple

from .dimension import Dimension, FlipDirection


class CounterfactualReviewError(Exception):
    """Base class for counterfactual review errors (REQ 3292-R12)."""


class FabricatedDeltaError(CounterfactualReviewError):
    """Raised when a DimensionCounterfactual carries a delta it cannot honestly own."""


class EvaluatorCoverageError(CounterfactualReviewError):
    """Raised when a DimensionEvaluatorSet is missing one or more dimensions."""


class SourceDecisionMissingError(CounterfactualReviewError):
    """Raised when review() is called without a source decision id."""


_HONESTY_DIRECTIONS = frozenset({FlipDirection.no_flip, FlipDirection.unknowable})


@dataclass(frozen=True)
class DimensionCounterfactual:
    """Per-dimension counterfactual result (REQ 3292-R3, R6)."""

    dimension: Dimension
    direction: FlipDirection
    minimal_delta: dict
    confidence: Literal["low", "medium", "high"]
    reason: str

    def __post_init__(self) -> None:
        if self.direction in _HONESTY_DIRECTIONS and self.minimal_delta != {}:
            raise FabricatedDeltaError(
                f"direction={self.direction.value} requires empty minimal_delta; "
                f"got {self.minimal_delta!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension.value,
            "direction": self.direction.value,
            "minimal_delta": dict(self.minimal_delta),
            "confidence": self.confidence,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DimensionCounterfactual":
        return cls(
            dimension=Dimension(payload["dimension"]),
            direction=FlipDirection(payload["direction"]),
            minimal_delta=dict(payload.get("minimal_delta") or {}),
            confidence=payload["confidence"],
            reason=payload["reason"],
        )


@dataclass(frozen=True)
class ExplanationReceipt:
    """Receipt linking a source decision to its 6-dimension counterfactual review.

    REQ 3292-R8: exactly 6, dimension-ordered; evaluator_set_hash sha256 hex.
    """

    explanation_id: str
    source_decision_id: str
    source_decision_outcome: Literal["admitted", "blocked"]
    counterfactuals: Tuple[DimensionCounterfactual, ...]
    generated_at: str
    evaluator_set_hash: str

    def __post_init__(self) -> None:
        if len(self.counterfactuals) != 6:
            raise ValueError(
                f"counterfactuals must contain exactly 6 entries; got {len(self.counterfactuals)}"
            )
        expected = list(Dimension)
        actual = [cf.dimension for cf in self.counterfactuals]
        if actual != expected:
            raise ValueError(
                f"counterfactuals must be dimension-ordered {[d.value for d in expected]}; "
                f"got {[d.value for d in actual]}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "explanation_id": self.explanation_id,
            "source_decision_id": self.source_decision_id,
            "source_decision_outcome": self.source_decision_outcome,
            "counterfactuals": [cf.to_dict() for cf in self.counterfactuals],
            "generated_at": self.generated_at,
            "evaluator_set_hash": self.evaluator_set_hash,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ExplanationReceipt":
        return cls(
            explanation_id=payload["explanation_id"],
            source_decision_id=payload["source_decision_id"],
            source_decision_outcome=payload["source_decision_outcome"],
            counterfactuals=tuple(
                DimensionCounterfactual.from_dict(cf) for cf in payload["counterfactuals"]
            ),
            generated_at=payload["generated_at"],
            evaluator_set_hash=payload["evaluator_set_hash"],
        )
