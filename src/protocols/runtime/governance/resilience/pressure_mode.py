"""WQ-UNI-3293 — Pressure-aware governance mode evaluator.

REQs 3293-R1, R5..R10.

``evaluate_mode`` is a pure function over its input signal set. Persistence
is performed by an explicit orchestrator (``record_transition``) that calls
``ResilienceStore.append_transition`` only when ``from_mode != to_mode``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

from src.protocols.runtime.governance.intelligence.consequence_classifier import Severity

from .pressure_signal import (
    PressureSignal,
    PressureSignalKind,
    PressureSignalSet,
    RelaxationToken,
)
from .store import ResilienceStore


# ---------------------------------------------------------------------------
# REQ 3293-R1 — GovernanceMode (ordered)
# ---------------------------------------------------------------------------

_MODE_ORDER = ("nominal", "cautious", "conservative", "lockdown")
_MODE_INDEX = {name: i for i, name in enumerate(_MODE_ORDER)}


class GovernanceMode(str, Enum):
    NOMINAL = "nominal"
    CAUTIOUS = "cautious"
    CONSERVATIVE = "conservative"
    LOCKDOWN = "lockdown"

    @property
    def ordinal(self) -> int:
        return _MODE_INDEX[self.value]

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, GovernanceMode):
            return NotImplemented
        return self.ordinal < other.ordinal

    def __le__(self, other: object) -> bool:
        if not isinstance(other, GovernanceMode):
            return NotImplemented
        return self.ordinal <= other.ordinal

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, GovernanceMode):
            return NotImplemented
        return self.ordinal > other.ordinal

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, GovernanceMode):
            return NotImplemented
        return self.ordinal >= other.ordinal


# ---------------------------------------------------------------------------
# REQ 3293-R5 — ModePolicy default thresholds (Appendix A)
# ---------------------------------------------------------------------------

_DEFAULT_TABLE: dict[PressureSignalKind, dict[Severity, GovernanceMode]] = {
    PressureSignalKind.REQUEST_LATENCY: {
        Severity.LOW: GovernanceMode.NOMINAL,
        Severity.MODERATE: GovernanceMode.CAUTIOUS,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.RECEIPT_BACKLOG: {
        Severity.LOW: GovernanceMode.NOMINAL,
        Severity.MODERATE: GovernanceMode.CAUTIOUS,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.REVIEWER_QUEUE_SATURATION: {
        Severity.LOW: GovernanceMode.NOMINAL,
        Severity.MODERATE: GovernanceMode.CAUTIOUS,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.SYNC_STALENESS: {
        Severity.LOW: GovernanceMode.CAUTIOUS,
        Severity.MODERATE: GovernanceMode.CAUTIOUS,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.OPERATOR_OVERLOAD: {
        Severity.LOW: GovernanceMode.NOMINAL,
        Severity.MODERATE: GovernanceMode.CAUTIOUS,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.ANOMALY_BURST: {
        Severity.LOW: GovernanceMode.CAUTIOUS,
        Severity.MODERATE: GovernanceMode.CONSERVATIVE,
        Severity.ELEVATED: GovernanceMode.CONSERVATIVE,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
    PressureSignalKind.EMERGENCY_OVERRIDE: {
        Severity.LOW: GovernanceMode.LOCKDOWN,
        Severity.MODERATE: GovernanceMode.LOCKDOWN,
        Severity.ELEVATED: GovernanceMode.LOCKDOWN,
        Severity.SEVERE: GovernanceMode.LOCKDOWN,
    },
}


@dataclass(frozen=True)
class ModePolicy:
    """REQ 3293-R5 — per-kind severity -> minimum mode lookup table."""

    table: Mapping[PressureSignalKind, Mapping[Severity, GovernanceMode]] = field(
        default_factory=lambda: _DEFAULT_TABLE
    )

    def required_mode(self, signal: PressureSignal) -> GovernanceMode:
        kind_map = self.table.get(signal.kind)
        if kind_map is None:
            return GovernanceMode.NOMINAL
        return kind_map.get(signal.level, GovernanceMode.NOMINAL)


# ---------------------------------------------------------------------------
# REQ 3293-R9 — advisory mode_policy_deltas (NOT interpreted in-module)
# ---------------------------------------------------------------------------

_MODE_POLICY_DELTAS: dict[GovernanceMode, dict[str, str]] = {
    GovernanceMode.NOMINAL: {
        "require_named_approver_for": "delete",
        "audit_verbosity": "normal",
    },
    GovernanceMode.CAUTIOUS: {
        "require_named_approver_for": "decide|delete",
        "audit_verbosity": "elevated",
    },
    GovernanceMode.CONSERVATIVE: {
        "require_named_approver_for": "write|decide|delete",
        "audit_verbosity": "high",
        "rate_limit_writes": "true",
    },
    GovernanceMode.LOCKDOWN: {
        "require_named_approver_for": "read|write|decide|delete",
        "audit_verbosity": "max",
        "rate_limit_writes": "true",
        "freeze_policy_mutations": "true",
    },
}


def mode_policy_deltas(mode: GovernanceMode) -> Mapping[str, str]:
    """REQ 3293-R9 — advisory string descriptions per mode."""
    return dict(_MODE_POLICY_DELTAS[mode])


# ---------------------------------------------------------------------------
# REQ 3293-R7 — ModeTransition
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModeTransition:
    from_mode: GovernanceMode
    to_mode: GovernanceMode
    evaluated_at: str
    firing_signals: tuple[PressureSignal, ...] = field(default_factory=tuple)
    relaxation_token: RelaxationToken | None = None
    audit_summary: str = ""

    def is_change(self) -> bool:
        return self.from_mode != self.to_mode

    def is_relaxation(self) -> bool:
        return self.to_mode < self.from_mode

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_mode": self.from_mode.value,
            "to_mode": self.to_mode.value,
            "evaluated_at": self.evaluated_at,
            "firing_signals": [s.to_dict() for s in self.firing_signals],
            "relaxation_token": None if self.relaxation_token is None else self.relaxation_token.to_dict(),
            "audit_summary": self.audit_summary,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModeTransition":
        return cls(
            from_mode=GovernanceMode(data["from_mode"]),
            to_mode=GovernanceMode(data["to_mode"]),
            evaluated_at=data["evaluated_at"],
            firing_signals=tuple(PressureSignal.from_dict(s) for s in data.get("firing_signals", [])),
            relaxation_token=None if data.get("relaxation_token") is None else RelaxationToken.from_dict(data["relaxation_token"]),
            audit_summary=data.get("audit_summary", ""),
        )


# ---------------------------------------------------------------------------
# REQ 3293-R5/R6 — evaluate_mode (pure)
# ---------------------------------------------------------------------------


def evaluate_mode(
    signals: PressureSignalSet,
    *,
    current: GovernanceMode,
    policy: ModePolicy | None = None,
) -> ModeTransition:
    """Compute the next mode from a set of pressure signals.

    Tighten freely; relax only when ``signals.relaxation_token`` is present.
    """
    policy = policy or ModePolicy()

    if signals.signals:
        computed = max(
            (policy.required_mode(s) for s in signals.signals),
            key=lambda m: m.ordinal,
        )
    else:
        computed = GovernanceMode.NOMINAL

    token = signals.relaxation_token
    if computed < current and token is None:
        # REQ 3293-R6 — suppress relaxation without explicit token.
        to_mode = current
        firing: tuple[PressureSignal, ...] = ()
        summary = (
            f"relaxation suppressed: computed={computed.value} < current={current.value}; "
            f"no relaxation token provided"
        )
        token_out: RelaxationToken | None = None
    else:
        to_mode = computed
        # Firing signals = those whose required_mode equals the chosen mode.
        firing = tuple(
            s for s in signals.signals if policy.required_mode(s) == to_mode
        )
        if to_mode == current:
            summary = f"mode held at {current.value}"
            token_out = None
        elif to_mode > current:
            summary = f"tighten {current.value} -> {to_mode.value}"
            token_out = None
        else:
            summary = (
                f"relax {current.value} -> {to_mode.value} by {token.operator_id}: "
                f"{token.reason}"
            )
            token_out = token

    return ModeTransition(
        from_mode=current,
        to_mode=to_mode,
        evaluated_at=signals.evaluated_at,
        firing_signals=firing,
        relaxation_token=token_out,
        audit_summary=summary,
    )


# ---------------------------------------------------------------------------
# REQ 3293-R8 — record_transition (store side-effect)
# ---------------------------------------------------------------------------


def record_transition(
    transition: ModeTransition,
    *,
    store: ResilienceStore,
) -> bool:
    """Append the transition to the JSONL store iff mode changed.

    Returns True if a row was written, False if same-mode no-op.
    """
    if not transition.is_change():
        return False
    store.append_transition(transition.to_dict())
    return True


# ---------------------------------------------------------------------------
# REQ 3293-R10 — format_disclosure
# ---------------------------------------------------------------------------


def format_disclosure(transition: ModeTransition) -> dict[str, Any]:
    """Operator-renderable disclosure structure. No PII; pass-through detail."""
    relaxer = (
        transition.relaxation_token.operator_id
        if transition.relaxation_token is not None
        else None
    )
    return {
        "mode": transition.to_mode.value,
        "since": transition.evaluated_at,
        "firing_kinds": [s.kind.value for s in transition.firing_signals],
        "is_relaxation": transition.is_relaxation(),
        "relaxer": relaxer,
        "human_summary": transition.audit_summary,
    }
