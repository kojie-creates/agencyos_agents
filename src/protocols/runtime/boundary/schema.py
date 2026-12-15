"""
Boundary enforcement schema — WQ-268.

Defines BoundaryVerdict enum and BoundaryCheckRecord frozen dataclass.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class BoundaryVerdict(str, Enum):
    """Classification of a boundary check outcome."""

    enforced = "enforced"
    violated = "violated"
    not_applicable = "not_applicable"


@dataclass(frozen=True)
class BoundaryCheckRecord:
    """
    Immutable record of a single boundary check.

    Fields:
        decision_id:    str           — identifies the decision being checked
        boundary_type:  str           — e.g. "execution", "scope", "authorization"
        verdict:        BoundaryVerdict
        detail:         str | None    — human-readable detail; None when not relevant
        checked_at:     datetime      — UTC timestamp of the check
    """

    decision_id: str
    boundary_type: str
    verdict: BoundaryVerdict
    detail: Optional[str]
    checked_at: datetime

    def to_dict(self) -> dict:
        """Return a JSON-safe dict representation of this record."""
        checked_at_val = self.checked_at
        if isinstance(checked_at_val, datetime):
            checked_at_str = checked_at_val.isoformat()
        else:
            checked_at_str = str(checked_at_val)
        return {
            "decision_id": self.decision_id,
            "boundary_type": self.boundary_type,
            "verdict": self.verdict.value,
            "detail": self.detail,
            "checked_at": checked_at_str,
        }
