"""Conflict envelope per WQ-UNI-3274 design §6.

Default semantics: never silently drop. Both sides of a conflict are
preserved. Quarantine is a first-class state, not deletion.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ConflictClass(str, Enum):
    """§6 decision matrix rows."""
    SAME_LAYER_SAME_EMITTER_SAME_TIMESTAMP = "same_layer_same_emitter_same_timestamp"
    SAME_LAYER_DIFFERENT_EMITTERS = "same_layer_different_emitters"
    CROSS_LAYER_UPPER_DISAGREES = "cross_layer_upper_disagrees"
    CROSS_LAYER_LOWER_STRONGER = "cross_layer_lower_stronger"
    SIGNATURE_MISMATCH = "signature_mismatch"


class QuarantineState(str, Enum):
    """Quarantine is a first-class state; envelopes remain queryable."""
    NONE = "none"
    PENDING_REVIEW = "pending_review"
    HELD = "held"
    RELEASED = "released"
    RETAINED_FOR_AUDIT = "retained_for_audit"


@dataclass(frozen=True)
class ConflictEnvelope:
    """Both sides preserved verbatim by envelope_id reference.

    Per §6: never silently drop. A conflict envelope is itself emitted
    with event_kind=conflict and references both originals via the
    `side_a_envelope_id` and `side_b_envelope_id` back-pointers.
    """
    conflict_id: str
    correlation_id: str
    conflict_class: ConflictClass
    side_a_envelope_id: str
    side_b_envelope_id: str
    quarantine_state: QuarantineState
    side_a_quarantined: bool
    side_b_quarantined: bool
    cause: str = ""  # e.g. "signature_invalid", "decision_mismatch"
    resolution_loser_id: Optional[str] = None  # envelope marked superseded_by
    resolution_winner_id: Optional[str] = None
    escalated_to_layer: Optional[str] = None
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.conflict_id or not self.correlation_id:
            raise ValueError("conflict_id and correlation_id required")
        if self.side_a_envelope_id == self.side_b_envelope_id:
            raise ValueError("side_a and side_b must reference distinct envelopes")
        if not self.side_a_envelope_id or not self.side_b_envelope_id:
            raise ValueError("both sides must reference an envelope_id")
        # Last-writer-wins permits loser-side-retained-but-superseded. All
        # other classes default to BOTH sides retained.
        if self.conflict_class != ConflictClass.SAME_LAYER_SAME_EMITTER_SAME_TIMESTAMP:
            if self.resolution_loser_id is not None:
                raise ValueError(
                    "only last-writer-wins class may declare a loser; "
                    "other classes preserve both sides"
                )

    @property
    def both_sides_preserved(self) -> bool:
        """Always true — design §6 invariant."""
        return True
