"""WQ-UNI-3293 — Pressure signal schema.

REQs 3293-R2..R4.

Frozen dataclasses, deterministic to_dict/from_dict round-trips. The
``Severity`` enum is reused from cluster 5a (no duplicate enum).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity


class PressureSignalKind(str, Enum):
    """Seven canonical pressure-signal kinds (REQ 3293-R2)."""

    REQUEST_LATENCY = "request_latency"
    RECEIPT_BACKLOG = "receipt_backlog"
    REVIEWER_QUEUE_SATURATION = "reviewer_queue_saturation"
    SYNC_STALENESS = "sync_staleness"
    OPERATOR_OVERLOAD = "operator_overload"
    ANOMALY_BURST = "anomaly_burst"
    EMERGENCY_OVERRIDE = "emergency_override"


@dataclass(frozen=True)
class PressureSignal:
    """REQ 3293-R3 — one observed pressure signal."""

    kind: PressureSignalKind
    level: Severity
    observed_at: str
    detail: str
    source_ref: str

    def __post_init__(self) -> None:
        if not self.observed_at:
            raise ValueError("observed_at required")
        if not isinstance(self.kind, PressureSignalKind):
            raise TypeError(f"kind must be PressureSignalKind, got {type(self.kind).__name__}")
        if not isinstance(self.level, Severity):
            raise TypeError(f"level must be Severity, got {type(self.level).__name__}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "level": self.level.value,
            "observed_at": self.observed_at,
            "detail": self.detail,
            "source_ref": self.source_ref,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PressureSignal":
        return cls(
            kind=PressureSignalKind(data["kind"]),
            level=Severity(data["level"]),
            observed_at=data["observed_at"],
            detail=data["detail"],
            source_ref=data["source_ref"],
        )


@dataclass(frozen=True)
class RelaxationToken:
    """REQ 3293-R6 — explicit relaxation grant."""

    operator_id: str
    reason: str
    issued_at: str

    def __post_init__(self) -> None:
        if not self.operator_id:
            raise ValueError("operator_id required")
        if not self.reason:
            raise ValueError("reason required")
        if not self.issued_at:
            raise ValueError("issued_at required")

    def to_dict(self) -> dict[str, Any]:
        return {
            "operator_id": self.operator_id,
            "reason": self.reason,
            "issued_at": self.issued_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RelaxationToken":
        return cls(
            operator_id=data["operator_id"],
            reason=data["reason"],
            issued_at=data["issued_at"],
        )


@dataclass(frozen=True)
class PressureSignalSet:
    """REQ 3293-R4 — at most one signal per kind. Use ``with_signal`` to
    insert/replace; later observations replace earlier of the same kind.
    """

    signals: tuple[PressureSignal, ...] = field(default_factory=tuple)
    evaluated_at: str = ""
    relaxation_token: RelaxationToken | None = None

    def __post_init__(self) -> None:
        # Enforce unique-kind invariant on construction.
        seen: set[PressureSignalKind] = set()
        for sig in self.signals:
            if sig.kind in seen:
                raise ValueError(f"duplicate signal kind in set: {sig.kind.value}")
            seen.add(sig.kind)

    def with_signal(self, signal: PressureSignal) -> "PressureSignalSet":
        """Return new set with ``signal`` inserted; replaces same-kind entry."""
        filtered = tuple(s for s in self.signals if s.kind != signal.kind)
        return PressureSignalSet(
            signals=filtered + (signal,),
            evaluated_at=self.evaluated_at,
            relaxation_token=self.relaxation_token,
        )

    def with_relaxation(self, token: RelaxationToken | None) -> "PressureSignalSet":
        return PressureSignalSet(
            signals=self.signals,
            evaluated_at=self.evaluated_at,
            relaxation_token=token,
        )

    def with_evaluated_at(self, evaluated_at: str) -> "PressureSignalSet":
        return PressureSignalSet(
            signals=self.signals,
            evaluated_at=evaluated_at,
            relaxation_token=self.relaxation_token,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "signals": [s.to_dict() for s in self.signals],
            "evaluated_at": self.evaluated_at,
            "relaxation_token": None if self.relaxation_token is None else self.relaxation_token.to_dict(),
        }
