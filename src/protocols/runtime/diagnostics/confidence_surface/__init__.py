"""
runtime/diagnostics/confidence_surface/__init__.py — WQ-UNI-060

Confidence vs Accuracy Surface.

Exposes uncertainty and confidence calibration in all AI outputs.
Prevents false trust in AI outputs by making confidence levels explicit and auditable.
"""

from src.protocols.runtime.diagnostics.confidence_surface.schema import (
    ConfidenceLevel,
    ConfidenceRecord,
    ConfidenceCalibrationReport,
    ConfidenceInvalidError,
)
from src.protocols.runtime.diagnostics.confidence_surface.calibrator import (
    compute_confidence_surface,
    aggregate_calibration_report,
)

__all__ = [
    "ConfidenceLevel",
    "ConfidenceRecord",
    "ConfidenceCalibrationReport",
    "ConfidenceInvalidError",
    "compute_confidence_surface",
    "aggregate_calibration_report",
]
