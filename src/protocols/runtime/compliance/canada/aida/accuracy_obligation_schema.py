# WQ-UNI-390
"""
runtime/compliance/canada/aida/accuracy_obligation_schema.py -- WQ-UNI-390

AIDA (AI and Data Act) Accuracy Obligation — Schema Definitions.

AIDA §11 accuracy/bias obligations: high-impact AI must not produce materially
biased outcomes. Includes bias assessment result types.

Design constraints:
    - All outputs strictly derived from validated inputs (no inference)
    - Deterministic and reproducible outputs for identical inputs
    - All timestamps ISO8601 UTC
    - Dataclasses are frozen (immutable once constructed)

Regulatory basis:
    - Bill C-27 (3rd Session, 44th Parliament), AI and Data Act §11
    - Accuracy obligation: high-impact AI must not produce materially biased outcomes
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Accuracy Obligation Status
# ---------------------------------------------------------------------------

class AIDAAccuracyStatus(str, Enum):
    """
    Status of AIDA accuracy/bias assessment.

    Values:
        COMPLIANT        — System meets accuracy obligations
        NON_COMPLIANT   — System produces materially biased outcomes
        PENDING         — AIDA not yet in force; assessment is pending
    """
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    PENDING = "pending"  # AIDA not yet in force


# ---------------------------------------------------------------------------
# Accuracy Threshold
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDAAccuracyThreshold:
    """
    Immutable record of AIDA accuracy threshold for an AI system.

    Fields:
        system_id:         Unique identifier of the AI system.
        tier:              Impact tier (high_impact or standard).
        accuracy_threshold: Minimum required accuracy rate (0.0 to 1.0).
        bias_threshold:     Maximum acceptable bias rate (0.0 to 1.0).
        evaluated_at:       ISO8601 UTC timestamp.

    Admissibility rules:
        - accuracy_threshold and bias_threshold in [0.0, 1.0]
        - evaluated_at must be ISO8601 UTC
    """
    system_id: str
    tier: str
    accuracy_threshold: float
    bias_threshold: float
    evaluated_at: str

    def __post_init__(self) -> None:
        if not (0.0 <= self.accuracy_threshold <= 1.0):
            raise ValueError(
                f"accuracy_threshold must be in [0.0, 1.0], got {self.accuracy_threshold}"
            )
        if not (0.0 <= self.bias_threshold <= 1.0):
            raise ValueError(
                f"bias_threshold must be in [0.0, 1.0], got {self.bias_threshold}"
            )


# ---------------------------------------------------------------------------
# Bias Assessment Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AIDABiasAssessmentResult:
    """
    Immutable record of AIDA bias/accuracy assessment result.

    Fields:
        system_id:          Unique identifier of the AI system assessed.
        bias_detected:      True if materially biased outcomes detected.
        bias_rate:          Measured bias rate (0.0 to 1.0); None if not measured.
        accuracy_rate:      Measured accuracy rate (0.0 to 1.0); None if not measured.
        status:             AIDAAccuracyStatus determination.
        assessed_at:        ISO8601 UTC timestamp.
        confidence:         "high" | "medium" | "low" confidence in assessment.

    Admissibility rules:
        - bias_detected=True implies bias_rate is not None and bias_rate > threshold
        - bias_detected=False implies accuracy_rate >= accuracy_threshold
        - assessed_at must be ISO8601 UTC
    """
    system_id: str
    bias_detected: bool
    bias_rate: Optional[float]
    accuracy_rate: Optional[float]
    status: AIDAAccuracyStatus
    assessed_at: str
    confidence: str

    def __post_init__(self) -> None:
        if self.confidence not in ("high", "medium", "low"):
            raise ValueError(
                f"confidence must be 'high', 'medium', or 'low', got {self.confidence!r}"
            )
        if self.bias_detected and self.bias_rate is None:
            raise ValueError(
                "bias_rate is required when bias_detected=True"
            )
        if not self.bias_detected and self.accuracy_rate is None:
            raise ValueError(
                "accuracy_rate is required when bias_detected=False"
            )

    def to_dict(self) -> dict:
        return {
            "system_id": self.system_id,
            "bias_detected": self.bias_detected,
            "bias_rate": self.bias_rate,
            "accuracy_rate": self.accuracy_rate,
            "status": self.status.value,
            "assessed_at": self.assessed_at,
            "confidence": self.confidence,
        }
