"""
Canonical epistemic state enum (WQ-UNI-3369 REQ-3369-1).

Single source of truth for uncertainty vocabulary across runtime, dashboard,
exports, and reports. The TypeScript mirror lives at
``dashboard/src/lib/uncertainty/states.ts`` and parity is enforced by
``tests/uncertainty/test_state_enum_parity.py``.

Labels are load-bearing text — they MUST survive any rendering surface
(HTML, PDF, receipt, deck) as readable text, not as color alone.
"""

from __future__ import annotations

from enum import Enum


class EpistemicState(str, Enum):
    """Canonical epistemic states. Values are the wire/string form."""

    VERIFIED = "verified"
    INFERRED = "inferred"
    UNKNOWN = "unknown"
    MISSING = "missing"
    STALE = "stale"
    DISPUTED = "disputed"
    PARTIAL = "partial"
    MODEL_DERIVED = "model-derived"
    DISCOURSE_DERIVED = "discourse-derived"
    UNSUPPORTED = "unsupported"


EPISTEMIC_STATE_LABELS: dict[EpistemicState, str] = {
    EpistemicState.VERIFIED: "Verified",
    EpistemicState.INFERRED: "Inferred",
    EpistemicState.UNKNOWN: "Unknown",
    EpistemicState.MISSING: "Missing",
    EpistemicState.STALE: "Stale",
    EpistemicState.DISPUTED: "Disputed",
    EpistemicState.PARTIAL: "Partial",
    EpistemicState.MODEL_DERIVED: "Model-derived",
    EpistemicState.DISCOURSE_DERIVED: "Discourse-derived",
    EpistemicState.UNSUPPORTED: "Unsupported",
}


def label_for(state: EpistemicState | str) -> str:
    """Return the human-readable label for an epistemic state.

    Accepts an :class:`EpistemicState` or its string value. Raises
    ``ValueError`` for unknown strings — silent fallback would erode the
    truth guarantee.
    """
    if isinstance(state, EpistemicState):
        return EPISTEMIC_STATE_LABELS[state]
    try:
        return EPISTEMIC_STATE_LABELS[EpistemicState(state)]
    except ValueError as exc:
        raise ValueError(f"Unknown epistemic state: {state!r}") from exc


def all_state_values() -> list[str]:
    """Return the canonical string values in declared order."""
    return [s.value for s in EpistemicState]
