# coding: utf-8
# WQ-UNI-3440
"""
EU AI Act complex-system / agentic-AI aggregation classifier.

Per Commission guidelines Section 2.3 (paras 75-76), where several AI systems
form a complex system whose combined purpose materially influences an
individual decision, the aggregate must be assessed as a single system rather
than per-component. This module provides a deterministic classifier that
detects three aggregation kinds:

* COMPLEX_SYSTEM - components share a purpose that materially influences a
  decision.
* SPLIT_ARCHITECTURE_CIRCUMVENTION - components individually below threshold
  combine to a high-risk purpose.
* AGENTIC_AGGREGATE - agentic AI systems coordinating linked actions toward a
  high-risk purpose.

The classifier is conservative: missing or tied evidence yields STANDALONE or
UNKNOWN. It performs no probabilistic inference.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Iterable, Sequence


class AggregationKind(str, Enum):
    """Aggregation taxonomy for multi-system assessments."""

    STANDALONE = "STANDALONE"
    COMPLEX_SYSTEM = "COMPLEX_SYSTEM"
    SPLIT_ARCHITECTURE_CIRCUMVENTION = "SPLIT_ARCHITECTURE_CIRCUMVENTION"
    AGENTIC_AGGREGATE = "AGENTIC_AGGREGATE"
    UNKNOWN = "UNKNOWN"


_AGGREGATE_KINDS: frozenset[AggregationKind] = frozenset(
    {
        AggregationKind.COMPLEX_SYSTEM,
        AggregationKind.SPLIT_ARCHITECTURE_CIRCUMVENTION,
        AggregationKind.AGENTIC_AGGREGATE,
    }
)


@dataclass(frozen=True)
class AggregationAssessment:
    """Immutable aggregation classification result."""

    aggregate_id: str
    component_system_ids: tuple[str, ...]
    kind: AggregationKind
    matched_signals: tuple[str, ...]
    reasoning: str
    assessed_at: datetime

    def __post_init__(self) -> None:
        if not self.aggregate_id or not self.aggregate_id.strip():
            raise ValueError("aggregate_id is required and must be non-empty")
        if not self.reasoning or not self.reasoning.strip():
            raise ValueError("reasoning is required and must be non-empty")
        if self.assessed_at.tzinfo is None:
            raise ValueError("assessed_at must be timezone-aware")
        if self.kind != AggregationKind.STANDALONE and len(self.component_system_ids) < 2:
            raise ValueError(
                f"{self.kind.value} requires at least two component_system_ids"
            )
        if self.kind in _AGGREGATE_KINDS and not self.matched_signals:
            raise ValueError(f"{self.kind.value} requires matched_signals")

    def to_dict(self) -> dict:
        return {
            "aggregate_id": self.aggregate_id,
            "component_system_ids": list(self.component_system_ids),
            "kind": self.kind.value,
            "matched_signals": list(self.matched_signals),
            "reasoning": self.reasoning,
            "assessed_at": self.assessed_at.isoformat(),
        }


class AggregationClassifier:
    """Deterministic aggregation classifier for multi-system assessments."""

    FRAMEWORK_ID = "EU-AI-ACT"

    _COMPLEX_PURPOSE_SIGNALS: tuple[str, ...] = (
        "shared purpose",
        "combined purpose",
        "common purpose",
        "joint decision",
        "feeds into decision",
        "feeds into the decision",
        "materially influences decision",
        "materially influences the decision",
        "combined output",
    )
    _SPLIT_SIGNALS: tuple[str, ...] = (
        "below threshold",
        "split across",
        "decomposed",
        "subdivided",
        "sharded",
        "fragmented",
    )
    _AGENTIC_SIGNALS: tuple[str, ...] = (
        "agentic",
        "autonomous agent",
        "coordinated actions",
        "linked actions",
        "multi-agent",
        "orchestrated",
        "orchestrates",
    )
    _HIGH_RISK_PURPOSE_SIGNALS: tuple[str, ...] = (
        "credit decision",
        "creditworthiness",
        "credit scoring",
        "hiring decision",
        "recruitment",
        "employment selection",
        "benefit eligibility",
        "law enforcement",
        "biometric identification",
        "education access",
        "essential services",
    )

    def classify(
        self,
        aggregate_id: str,
        component_system_ids: Sequence[str],
        combined_descriptor: str,
    ) -> AggregationAssessment:
        if not aggregate_id or not aggregate_id.strip():
            raise ValueError("aggregate_id is required and must be non-empty")
        if not combined_descriptor or not combined_descriptor.strip():
            raise ValueError("combined_descriptor is required and must be non-empty")
        normalized_ids: list[str] = []
        for cid in component_system_ids:
            if not cid or not cid.strip():
                raise ValueError("component_system_ids entries must be non-empty")
            normalized_ids.append(cid.strip())
        components = tuple(normalized_ids)
        aggregate_id = aggregate_id.strip()
        now = datetime.now(timezone.utc)

        if len(components) < 2:
            return AggregationAssessment(
                aggregate_id=aggregate_id,
                component_system_ids=components,
                kind=AggregationKind.STANDALONE,
                matched_signals=(),
                reasoning=(
                    "Fewer than two components supplied; classified as standalone."
                ),
                assessed_at=now,
            )

        normalized = self._normalize(combined_descriptor)
        complex_signals = self._matches(normalized, self._COMPLEX_PURPOSE_SIGNALS)
        split_signals = self._matches(normalized, self._SPLIT_SIGNALS)
        agentic_signals = self._matches(normalized, self._AGENTIC_SIGNALS)
        high_risk_signals = self._matches(normalized, self._HIGH_RISK_PURPOSE_SIGNALS)

        if agentic_signals and high_risk_signals:
            return AggregationAssessment(
                aggregate_id=aggregate_id,
                component_system_ids=components,
                kind=AggregationKind.AGENTIC_AGGREGATE,
                matched_signals=tuple(agentic_signals + high_risk_signals),
                reasoning=(
                    "Agentic coordination signals combined with a high-risk "
                    "purpose; classified as agentic aggregate."
                ),
                assessed_at=now,
            )

        if split_signals and high_risk_signals:
            return AggregationAssessment(
                aggregate_id=aggregate_id,
                component_system_ids=components,
                kind=AggregationKind.SPLIT_ARCHITECTURE_CIRCUMVENTION,
                matched_signals=tuple(split_signals + high_risk_signals),
                reasoning=(
                    "Components individually below threshold combined toward a "
                    "high-risk purpose; classified as split-architecture "
                    "circumvention."
                ),
                assessed_at=now,
            )

        if complex_signals:
            return AggregationAssessment(
                aggregate_id=aggregate_id,
                component_system_ids=components,
                kind=AggregationKind.COMPLEX_SYSTEM,
                matched_signals=tuple(complex_signals + high_risk_signals),
                reasoning=(
                    "Components share a purpose materially influencing a "
                    "decision; classified as complex system."
                ),
                assessed_at=now,
            )

        if split_signals or agentic_signals:
            return AggregationAssessment(
                aggregate_id=aggregate_id,
                component_system_ids=components,
                kind=AggregationKind.UNKNOWN,
                matched_signals=tuple(split_signals + agentic_signals),
                reasoning=(
                    "Insufficient evidence: aggregation-adjacent signals "
                    "present but no qualifying purpose detected."
                ),
                assessed_at=now,
            )

        return AggregationAssessment(
            aggregate_id=aggregate_id,
            component_system_ids=components,
            kind=AggregationKind.STANDALONE,
            matched_signals=(),
            reasoning=(
                "No complex-system, split-architecture, or agentic signals "
                "detected; classified as standalone."
            ),
            assessed_at=now,
        )

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.lower().split())

    @classmethod
    def _matches(cls, normalized: str, signals: Iterable[str]) -> list[str]:
        found: list[str] = []
        for signal in signals:
            normalized_signal = cls._normalize(signal)
            if normalized_signal in normalized:
                found.append(signal)
        return found


def classify_aggregation(
    aggregate_id: str,
    component_system_ids: Sequence[str],
    combined_descriptor: str,
) -> AggregationAssessment:
    """Convenience wrapper for AggregationClassifier.classify()."""

    return AggregationClassifier().classify(
        aggregate_id=aggregate_id,
        component_system_ids=component_system_ids,
        combined_descriptor=combined_descriptor,
    )
