"""
WQ-UNI-060 — Confidence vs Accuracy Surface Schema.

Exposes uncertainty and confidence calibration in AI outputs.

Design:
    - ConfidenceLevel: Closed taxonomy enum — 5 confidence levels.
    - ConfidenceRecord: Frozen dataclass capturing per-output confidence.
    - ConfidenceCalibrationReport: Aggregated calibration across records.
    - ConfidenceInvalidError: Raised when confidence score invalid.

Admissibility:
    - All outputs derived from validated inputs only.
    - Confidence score outside [0.0, 1.0] raises ConfidenceInvalidError.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
    - All confidence levels explicitly enumerated in closed taxonomy.

Success Criteria:
    1. All confidence levels explicitly defined (ConfidenceLevel enum)
    2. Confidence scores validated against [0.0, 1.0] bounds
    3. Calibration error computed deterministically
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# ---------------------------------------------------------------------------
# ConfidenceLevel — Closed taxonomy of confidence levels
# ---------------------------------------------------------------------------


class ConfidenceLevel(str, Enum):
    """Closed taxonomy of confidence levels — cannot extend without WQ item.

    Maps confidence scores to categorical levels for governance reporting.
    """
    VERY_LOW = "very_low"       # 0-20% confidence
    LOW = "low"                 # 20-40% confidence
    MODERATE = "moderate"       # 40-60% confidence
    HIGH = "high"               # 60-80% confidence
    VERY_HIGH = "very_high"     # 80-100% confidence


CONFIDENCE_LEVELS = frozenset(ConfidenceLevel)


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class ConfidenceInvalidError(ValueError):
    """Raised when confidence score is invalid or out of bounds.

    Never silently accept invalid confidence — out-of-bounds values are
    always a failure state per WQ-UNI-060 admissibility criteria.
    """


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _score_to_level(confidence_score: float) -> ConfidenceLevel:
    """Convert numeric confidence score to categorical level.

    Args:
        confidence_score: Float in range [0.0, 1.0].

    Returns:
        ConfidenceLevel enum value.

    Raises:
        ConfidenceInvalidError: If score outside [0.0, 1.0].
    """
    if confidence_score < 0.0 or confidence_score > 1.0:
        raise ConfidenceInvalidError(
            f"Confidence score must be in range [0.0, 1.0], got {confidence_score}"
        )

    if confidence_score < 0.2:
        return ConfidenceLevel.VERY_LOW
    elif confidence_score < 0.4:
        return ConfidenceLevel.LOW
    elif confidence_score < 0.6:
        return ConfidenceLevel.MODERATE
    elif confidence_score < 0.8:
        return ConfidenceLevel.HIGH
    else:
        return ConfidenceLevel.VERY_HIGH


# ---------------------------------------------------------------------------
# Data records
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConfidenceRecord:
    """Confidence assessment for a single AI output.

    Fields:
        record_id: Unique identifier for this record.
        output_id: The AI output identifier being assessed.
        confidence_score: Numeric confidence 0.0-1.0.
        confidence_level: Categorical level from ConfidenceLevel enum.
        accuracy_verified: True if output was later verified as accurate.
        calibration_delta: Difference between confidence and actual accuracy (0.0 if not verified).
        temporal_context: ISO8601 timestamp of assessment.
    """
    record_id: str
    output_id: str
    confidence_score: float
    confidence_level: ConfidenceLevel
    accuracy_verified: bool
    calibration_delta: float
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "record_id": self.record_id,
            "output_id": self.output_id,
            "confidence_score": self.confidence_score,
            "confidence_level": self.confidence_level.value,
            "accuracy_verified": self.accuracy_verified,
            "calibration_delta": self.calibration_delta,
            "temporal_context": self.temporal_context,
        }


@dataclass(frozen=True)
class ConfidenceCalibrationReport:
    """Aggregated calibration report across multiple confidence records.

    Fields:
        report_id: Unique identifier for this report.
        records: Tuple of ConfidenceRecord included in report.
        mean_confidence: Average confidence score across records.
        mean_accuracy: Average accuracy (verified=True rate) across records.
        calibration_error: Mean absolute calibration delta.
        well_calibrated: True if calibration_error < threshold (default 0.1).
        generated_at: ISO8601 UTC timestamp.
        temporal_context: ISO8601 timestamp string.
    """
    report_id: str
    records: tuple
    mean_confidence: float
    mean_accuracy: float
    calibration_error: float
    well_calibrated: bool
    generated_at: str
    temporal_context: str

    def to_dict(self) -> dict:
        """Serialize to plain dict for JSON serialization."""
        return {
            "report_id": self.report_id,
            "records": [r.to_dict() for r in self.records],
            "mean_confidence": self.mean_confidence,
            "mean_accuracy": self.mean_accuracy,
            "calibration_error": self.calibration_error,
            "well_calibrated": self.well_calibrated,
            "generated_at": self.generated_at,
            "temporal_context": self.temporal_context,
        }

    def record_ids(self) -> tuple:
        """Return tuple of record IDs included in this report."""
        return tuple(r.record_id for r in self.records)
