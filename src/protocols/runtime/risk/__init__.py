"""Risk measurement and persistence package.

REQ IDs: 001, 002, 003, 004, 013, 014, 015, 022

Core domain types:
  - RiskLevel enum: LOW / MEDIUM / HIGH / CRITICAL
  - RiskScore frozen dataclass with explainable attribution
  - RiskSnapshotStore — SQLite persistence layer

Calculators:
  - ResidualRiskCalculator — combined residual risk computation
  - DriftDetector — drift detection across risk snapshots
  - RegulatoryLandscapeMonitor — regulatory landscape monitoring

Factory:
  - get_calculator() — module-level singleton for ResidualRiskCalculator
  - configure_calculator() — dependency injection for test isolation
  - reset_calculator() — clear singleton for test isolation
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import Enum
from typing import Any


# ---------------------------------------------------------------------------
# RiskLevel
# ---------------------------------------------------------------------------


class RiskLevel(str, Enum):
    """Composite risk level for a control-framework pair.

    Threshold mapping (based on composite_risk value):
        0.0  .. 0.25 -> LOW
        0.25 .. 0.50 -> MEDIUM
        0.50 .. 0.75 -> HIGH
        0.75 .. 1.0  -> CRITICAL
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def from_composite(cls, composite: float) -> RiskLevel:
        """Derive RiskLevel from a 0.0–1.0 composite risk score."""
        if composite < 0.25:
            return cls.LOW
        if composite < 0.50:
            return cls.MEDIUM
        if composite < 0.75:
            return cls.HIGH
        return cls.CRITICAL


# ---------------------------------------------------------------------------
# RiskScore
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RiskScore:
    """Residual risk score for a single control within a framework.

    All score dimensions are 0.0–1.0 where 0.0 = best (no risk) and
    1.0 = worst (maximum risk), except effectiveness_score where
    1.0 = fully effective (inverted in composite calculation).

    Fields
    ------
    control_id:
        Unique identifier for the control (e.g. ``CTRL-001``).
    framework_id:
        Compliance framework identifier (e.g. ``SOC2_TSC``).
    effectiveness_score:
        0.0 (ineffective) to 1.0 (fully effective).  Inverted from gap_score.
    coverage_gap_risk:
        Risk contributed by uncovered requirements.  0.0–1.0.
    violation_severity:
        Risk contributed by compliance violations.  0.0–1.0.
    attestation_freshness:
        0.0 (stale / out of window) to 1.0 (fresh attestation within window).
    composite_risk:
        Weighted aggregation of all four dimensions.  0.0–1.0.
    risk_level:
        RiskLevel derived from composite_risk.
    computed_at:
        ISO8601 UTC timestamp of computation.
    shadow_mode:
        True when computed under shadow mode (informational only).
    explanation:
        Human-readable trace of how the composite score was derived.
    """

    control_id: str
    framework_id: str
    effectiveness_score: float
    coverage_gap_risk: float
    violation_severity: float
    attestation_freshness: float
    composite_risk: float
    risk_level: RiskLevel
    computed_at: str
    shadow_mode: bool = False
    explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dict with all fields."""
        return {
            "control_id": self.control_id,
            "framework_id": self.framework_id,
            "effectiveness_score": self.effectiveness_score,
            "coverage_gap_risk": self.coverage_gap_risk,
            "violation_severity": self.violation_severity,
            "attestation_freshness": self.attestation_freshness,
            "composite_risk": self.composite_risk,
            "risk_level": self.risk_level.value,
            "computed_at": self.computed_at,
            "shadow_mode": self.shadow_mode,
            "explanation": self.explanation,
        }


# ---------------------------------------------------------------------------
# Module-level singleton factory for ResidualRiskCalculator
# ---------------------------------------------------------------------------

_calculator: ResidualRiskCalculator | None = None
_calculator_lock = threading.Lock()


def get_calculator() -> ResidualRiskCalculator:
    """Return the module-level ResidualRiskCalculator singleton.

    Raises
    ------
    NotImplementedError
        If ``configure_calculator()`` has not been called yet.
    """
    global _calculator
    if _calculator is None:
        with _calculator_lock:
            if _calculator is None:
                raise NotImplementedError(
                    "ResidualRiskCalculator not yet configured. "
                    "Use configure_calculator() to set an instance."
                )
    return _calculator


def configure_calculator(calculator: ResidualRiskCalculator) -> None:
    """Set the module-level ResidualRiskCalculator (dependency injection).

    Use this in tests or production setup to provide a configured instance
    before calling ``get_calculator()``.
    """
    global _calculator
    with _calculator_lock:
        _calculator = calculator


def reset_calculator() -> None:
    """Clear the module-level singleton (test isolation).

    Must be called in test teardown to avoid cross-test contamination.
    """
    global _calculator
    with _calculator_lock:
        _calculator = None


# ---------------------------------------------------------------------------
# Public exports
# ---------------------------------------------------------------------------

from .drift_detector import DriftAlert, DriftDetector, DriftType  # noqa: E402
from .persistence import RiskSnapshotStore  # noqa: E402
from .regulatory_monitor import LandscapeChangeEvent, LandscapeChangeType, RegulatoryLandscapeMonitor  # noqa: E402
from .residual_risk import ResidualRiskCalculator  # noqa: E402

__all__ = [
    "DriftAlert",
    "DriftDetector",
    "DriftType",
    "LandscapeChangeEvent",
    "LandscapeChangeType",
    "RiskLevel",
    "RiskScore",
    "ResidualRiskCalculator",
    "RegulatoryLandscapeMonitor",
    "RiskSnapshotStore",
    "get_calculator",
    "configure_calculator",
    "reset_calculator",
]
