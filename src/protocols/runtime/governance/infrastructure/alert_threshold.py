"""AlertThreshold + AlertThresholdPolicy schema (WQ-UNI-3290).

REQ 3290-R7 — `AlertThreshold` frozen dataclass with stable `threshold_id`.
REQ 3290-R8 — `AlertThresholdPolicy` named-threshold registry with appendix A
              defaults; duplicate `threshold_id` raises `ValueError`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator, Literal, Mapping

from .pattern_signature import PatternKind, ThresholdConfigError


Confidence = Literal["low", "medium", "high"]

_CONFIDENCE_RANK: Mapping[str, int] = {"low": 0, "medium": 1, "high": 2}


def confidence_rank(level: Confidence) -> int:
    """Return ordinal rank for a confidence literal."""
    if level not in _CONFIDENCE_RANK:
        raise ThresholdConfigError(f"invalid confidence level: {level!r}")
    return _CONFIDENCE_RANK[level]


@dataclass(frozen=True)
class AlertThreshold:
    """REQ 3290-R7 — named, stable alert threshold."""

    threshold_id: str
    pattern_kind: PatternKind
    min_count: int
    min_confidence: Confidence
    cool_off: str  # ISO8601 duration, e.g. "P7D"

    def __post_init__(self) -> None:
        if not self.threshold_id:
            raise ThresholdConfigError("threshold_id must be non-empty")
        if self.min_count < 1:
            raise ThresholdConfigError("min_count must be >= 1")
        if self.min_confidence not in _CONFIDENCE_RANK:
            raise ThresholdConfigError(
                f"min_confidence must be one of low|medium|high: {self.min_confidence!r}"
            )


# --------------------------------------------------------------------- defaults (Appendix A)
DEFAULT_THRESHOLDS: tuple[AlertThreshold, ...] = (
    AlertThreshold("default.consent_gap", PatternKind.consent_gap, 3, "medium", "P7D"),
    AlertThreshold("default.adapter_evidence_gap", PatternKind.adapter_evidence_gap, 5, "medium", "P7D"),
    AlertThreshold("default.override_frequency", PatternKind.override_frequency, 5, "medium", "P3D"),
    AlertThreshold("default.stale_lan_receipt", PatternKind.stale_lan_receipt, 3, "low", "P1D"),
    AlertThreshold("default.policy_pack_hold", PatternKind.policy_pack_hold, 1, "low", "P1D"),
    AlertThreshold("default.model_derived_only_evidence", PatternKind.model_derived_only_evidence, 10, "high", "P14D"),
)


class AlertThresholdPolicy:
    """REQ 3290-R8 — named-threshold registry with defaults + override support."""

    def __init__(self, thresholds: Iterable[AlertThreshold] | None = None) -> None:
        source = tuple(thresholds) if thresholds is not None else DEFAULT_THRESHOLDS
        registry: dict[str, AlertThreshold] = {}
        for t in source:
            if t.threshold_id in registry:
                raise ValueError(f"duplicate threshold_id: {t.threshold_id!r}")
            registry[t.threshold_id] = t
        self._registry: dict[str, AlertThreshold] = registry

    def __iter__(self) -> Iterator[AlertThreshold]:
        return iter(self._registry.values())

    def __len__(self) -> int:
        return len(self._registry)

    def __contains__(self, threshold_id: object) -> bool:
        return threshold_id in self._registry

    def get(self, threshold_id: str) -> AlertThreshold:
        try:
            return self._registry[threshold_id]
        except KeyError as exc:
            raise ThresholdConfigError(
                f"unknown threshold_id: {threshold_id!r}"
            ) from exc

    def for_kind(self, kind: PatternKind) -> tuple[AlertThreshold, ...]:
        return tuple(t for t in self._registry.values() if t.pattern_kind is kind)
