"""
WQ-UNI-099 + WQ-UNI-100 — Shared Model Risk Profile Schema.

Cross-harness contract point for SR 11-7 (WQ-UNI-099/100) and
Harness B ISO 42001 (WQ-UNI-102).

Exports:
  - RiskLevel — shared 4-tier enum (HIGH, MEDIUM, LOW, UNDETERMINED)
  - ModelRiskProfile — frozen dataclass with model risk metadata

SR 11-7 Section II risk proportionality applies to all risk tiering.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Optional


class RiskLevel(str, enum.Enum):
    """
    Shared risk tier levels per SR 11-7 Section II.

    Values:
        high        — Models with high potential for adverse impact;
                      require most rigorous validation and monitoring.
        medium      — Models with moderate potential for adverse impact;
                      require standard validation and monitoring.
        low         — Models with low potential for adverse impact;
                      require minimal validation and monitoring.
        undetermined — Models not yet assigned a risk tier.
    """
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNDETERMINED = "undetermined"


@dataclass(frozen=True)
class ModelRiskProfile:
    """
    Immutable cross-harness risk profile for a model.

    This is the shared contract point between:
      - SR 11-7 harness (WQ-UNI-099/100): challenger validation + tiering
      - ISO 42001 harness (WQ-UNI-102): Harness B compliance

    Fields:
        model_id:              Unique identifier for the model.
        risk_tier:             Assigned RiskLevel (or UNDETERMINED if unassigned).
        validation_required:   Whether independent validation is required.
        last_validated_at:     ISO8601 UTC timestamp of last validation (or None).
        next_validation_due:   ISO8601 UTC timestamp when next validation is due (or None).
    """
    model_id: str
    risk_tier: RiskLevel
    validation_required: bool
    last_validated_at: Optional[str]
    next_validation_due: Optional[str]

    def to_dict(self) -> dict:
        return {
            "model_id": self.model_id,
            "risk_tier": self.risk_tier.value,
            "validation_required": self.validation_required,
            "last_validated_at": self.last_validated_at,
            "next_validation_due": self.next_validation_due,
        }


__all__ = [
    "RiskLevel",
    "ModelRiskProfile",
]
