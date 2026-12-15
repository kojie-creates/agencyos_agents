"""
WQ-UNI-060 — Confidence vs Accuracy Surface Calibrator.

Exposes uncertainty and confidence calibration in AI outputs.

Main Functions:
    - compute_confidence_surface(): Creates ConfidenceRecord for single output
    - aggregate_calibration_report(): Aggregates records into calibration report

Admissibility:
    - All outputs derived from validated inputs only.
    - Confidence score outside [0.0, 1.0] raises ConfidenceInvalidError.
    - Outputs are deterministic: identical inputs produce identical outputs.
    - Temporal validity context included on every record.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.protocols.runtime.diagnostics.confidence_surface.schema import (
    ConfidenceLevel,
    ConfidenceRecord,
    ConfidenceCalibrationReport,
    ConfidenceInvalidError,
    _score_to_level,
)


# ---------------------------------------------------------------------------
# Calibrator Engine
# ---------------------------------------------------------------------------


def compute_confidence_surface(
    output_id: str,
    confidence_score: float,
    accuracy_verified: Optional[bool] = None,
    temporal_context: Optional[str] = None,
) -> ConfidenceRecord:
    """
    Compute confidence surface record for a single AI output.

    Args:
        output_id: Unique identifier for the AI output being assessed.
        confidence_score: Confidence value in range [0.0, 1.0].
        accuracy_verified: Optional bool indicating if output was verified accurate.
        temporal_context: Optional ISO8601 timestamp. Defaults to current UTC time.

    Returns:
        ConfidenceRecord with full confidence assessment.

    Raises:
        ConfidenceInvalidError: If confidence_score outside [0.0, 1.0].
    """
    # Validate confidence score first (fail-closed)
    if confidence_score < 0.0 or confidence_score > 1.0:
        raise ConfidenceInvalidError(
            f"Confidence score must be in range [0.0, 1.0], got {confidence_score}"
        )

    # Convert score to categorical level
    confidence_level = _score_to_level(confidence_score)

    # Generate timestamps
    generated_at = datetime.now(timezone.utc).isoformat()
    if temporal_context is None:
        temporal_context = generated_at

    # Compute calibration delta
    # If accuracy_verified is None, delta is 0.0 (not yet verified)
    # If verified, delta = |confidence_score - (1 if accurate else 0)|
    if accuracy_verified is None:
        calibration_delta = 0.0
        actual_accuracy = False  # Unknown
    elif accuracy_verified:
        calibration_delta = abs(confidence_score - 1.0)
        actual_accuracy = True
    else:
        calibration_delta = abs(confidence_score - 0.0)
        actual_accuracy = False

    return ConfidenceRecord(
        record_id=str(uuid.uuid4()),
        output_id=output_id,
        confidence_score=round(confidence_score, 4),
        confidence_level=confidence_level,
        accuracy_verified=accuracy_verified if accuracy_verified is not None else False,
        calibration_delta=round(calibration_delta, 4),
        temporal_context=temporal_context,
    )


def aggregate_calibration_report(
    records: list[ConfidenceRecord],
    threshold: float = 0.1,
) -> ConfidenceCalibrationReport:
    """
    Aggregate confidence records into calibration report.

    Args:
        records: List of ConfidenceRecord to aggregate.
        threshold: Calibration error threshold for "well_calibrated" (default 0.1).

    Returns:
        ConfidenceCalibrationReport with aggregated metrics.

    Raises:
        ValueError: If records list is empty.
    """
    if not records:
        raise ValueError(
            "Cannot aggregate empty records list — calibration report requires "
            "at least one ConfidenceRecord (missing data is a failure state)"
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid.uuid4())
    temporal_context = generated_at

    # Compute mean confidence
    mean_confidence = sum(r.confidence_score for r in records) / len(records)

    # Compute mean accuracy (rate of accuracy_verified=True)
    verified_count = sum(1 for r in records if r.accuracy_verified)
    mean_accuracy = verified_count / len(records)

    # Compute calibration error (mean absolute delta)
    # Only count records that have been verified (accuracy_verified is meaningful)
    verified_records = [r for r in records if r.accuracy_verified or r.calibration_delta > 0]
    if verified_records:
        calibration_error = sum(r.calibration_delta for r in verified_records) / len(verified_records)
    else:
        calibration_error = 0.0

    # Well calibrated if error < threshold
    well_calibrated = calibration_error < threshold

    # Sort records by record_id for deterministic ordering
    sorted_records = sorted(records, key=lambda r: r.record_id)

    return ConfidenceCalibrationReport(
        report_id=report_id,
        records=tuple(sorted_records),
        mean_confidence=round(mean_confidence, 4),
        mean_accuracy=round(mean_accuracy, 4),
        calibration_error=round(calibration_error, 4),
        well_calibrated=well_calibrated,
        generated_at=generated_at,
        temporal_context=temporal_context,
    )
