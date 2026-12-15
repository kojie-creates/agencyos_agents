"""Tests for runtime/risk/__init__ — domain types and calculator singleton.

Covers:
  - RiskLevel.from_composite() thresholds and edge cases
  - RiskScore frozen dataclass fields and immutability
  - get_calculator() raises NotImplementedError before configure
  - configure_calculator() / reset_calculator() lifecycle
  - All public names importable from src.protocols.runtime.risk
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.risk import (
    DriftDetector,
    RegulatoryLandscapeMonitor,
    ResidualRiskCalculator,
    RiskLevel,
    RiskScore,
    RiskSnapshotStore,
    configure_calculator,
    get_calculator,
    reset_calculator,
)


# ---------------------------------------------------------------------------
# RiskLevel
# ---------------------------------------------------------------------------


class TestRiskLevelFromComposite:
    """RiskLevel.from_composite() threshold mapping."""

    @pytest.mark.parametrize(
        ("composite", "expected"),
        [
            # Below LOW threshold
            (0.0, RiskLevel.LOW),
            (0.1, RiskLevel.LOW),
            (0.24, RiskLevel.LOW),
            # Boundary: 0.25 is MEDIUM
            (0.25, RiskLevel.MEDIUM),
            (0.3, RiskLevel.MEDIUM),
            (0.49, RiskLevel.MEDIUM),
            # Boundary: 0.50 is HIGH
            (0.5, RiskLevel.HIGH),
            (0.6, RiskLevel.HIGH),
            (0.74, RiskLevel.HIGH),
            # Boundary: 0.75 is CRITICAL
            (0.75, RiskLevel.CRITICAL),
            (0.9, RiskLevel.CRITICAL),
            (1.0, RiskLevel.CRITICAL),
        ],
    )
    def test_maps_values_correctly(
        self, composite: float, expected: RiskLevel
    ) -> None:
        assert RiskLevel.from_composite(composite) == expected

    def test_negative_value_clamps_to_low(self) -> None:
        """Negative values fall through to LOW (< 0.25)."""
        assert RiskLevel.from_composite(-1.0) == RiskLevel.LOW

    def test_above_one_is_critical(self) -> None:
        """Values above 1.0 fall through to CRITICAL."""
        assert RiskLevel.from_composite(2.0) == RiskLevel.CRITICAL


# ---------------------------------------------------------------------------
# RiskScore
# ---------------------------------------------------------------------------


class TestRiskScore:
    """RiskScore frozen dataclass."""

    def test_all_fields_present(self) -> None:
        score = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.8,
            coverage_gap_risk=0.2,
            violation_severity=0.0,
            attestation_freshness=1.0,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-05-05T12:00:00+00:00",
        )
        assert score.control_id == "CTRL-001"
        assert score.framework_id == "SOC2_TSC"
        assert score.effectiveness_score == 0.8
        assert score.coverage_gap_risk == 0.2
        assert score.violation_severity == 0.0
        assert score.attestation_freshness == 1.0
        assert score.composite_risk == 0.15
        assert score.risk_level == RiskLevel.LOW
        assert score.computed_at == "2026-05-05T12:00:00+00:00"
        assert score.shadow_mode is False  # default
        assert score.explanation == ""  # default

    def test_shadow_mode_can_be_true(self) -> None:
        score = RiskScore(
            control_id="CTRL-002",
            framework_id="SOC2_TSC",
            effectiveness_score=0.5,
            coverage_gap_risk=0.3,
            violation_severity=0.1,
            attestation_freshness=0.9,
            composite_risk=0.35,
            risk_level=RiskLevel.MEDIUM,
            computed_at="2026-05-05T12:00:00+00:00",
            shadow_mode=True,
        )
        assert score.shadow_mode is True

    def test_is_frozen(self) -> None:
        score = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.8,
            coverage_gap_risk=0.2,
            violation_severity=0.0,
            attestation_freshness=1.0,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-05-05T12:00:00+00:00",
        )
        with pytest.raises(AttributeError):
            score.composite_risk = 0.99  # type: ignore[misc]

    def test_to_dict_roundtrip(self) -> None:
        score = RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.8,
            coverage_gap_risk=0.2,
            violation_severity=0.0,
            attestation_freshness=1.0,
            composite_risk=0.15,
            risk_level=RiskLevel.LOW,
            computed_at="2026-05-05T12:00:00+00:00",
        )
        d = score.to_dict()
        assert d["control_id"] == "CTRL-001"
        assert d["risk_level"] == "low"  # serialized as value, not enum
        assert d["shadow_mode"] is False
        assert d["explanation"] == ""


# ---------------------------------------------------------------------------
# Calculator singleton
# ---------------------------------------------------------------------------


class TestCalculatorSingleton:
    """get_calculator / configure_calculator / reset_calculator lifecycle."""

    def _make_calc(self) -> ResidualRiskCalculator:
        """Create a minimal ResidualRiskCalculator with mock dependencies."""
        from unittest.mock import MagicMock
        return ResidualRiskCalculator(
            store=MagicMock(),
            compliance_monitor=MagicMock(),
            manifest_engine=MagicMock(),
        )

    def teardown_method(self) -> None:
        reset_calculator()

    def test_raises_not_implemented_before_configure(self) -> None:
        reset_calculator()
        with pytest.raises(NotImplementedError, match="not yet configured"):
            get_calculator()

    def test_configure_sets_instance(self) -> None:
        reset_calculator()
        calc = self._make_calc()
        configure_calculator(calc)
        assert get_calculator() is calc

    def test_reset_clears_instance(self) -> None:
        reset_calculator()
        configure_calculator(self._make_calc())
        reset_calculator()
        with pytest.raises(NotImplementedError, match="not yet configured"):
            get_calculator()

    def test_singleton_returns_same_instance(self) -> None:
        reset_calculator()
        calc = self._make_calc()
        configure_calculator(calc)
        assert get_calculator() is calc
        assert get_calculator() is calc  # second call returns same

    def test_configure_replaces_existing(self) -> None:
        reset_calculator()
        calc1 = self._make_calc()
        calc2 = self._make_calc()
        configure_calculator(calc1)
        configure_calculator(calc2)
        assert get_calculator() is calc2  # last configured wins


# ---------------------------------------------------------------------------
# Public API surface
# ---------------------------------------------------------------------------


class TestPublicAPI:
    """All names in __all__ are importable from src.protocols.runtime.risk."""

    def test_risk_level_exported(self) -> None:
        assert RiskLevel is not None

    def test_risk_score_exported(self) -> None:
        assert RiskScore is not None

    def test_residual_risk_calculator_exported(self) -> None:
        assert ResidualRiskCalculator is not None

    def test_drift_detector_exported(self) -> None:
        assert DriftDetector is not None

    def test_regulatory_landscape_monitor_exported(self) -> None:
        assert RegulatoryLandscapeMonitor is not None

    def test_risk_snapshot_store_exported(self) -> None:
        assert RiskSnapshotStore is not None

    def test_get_calculator_exported(self) -> None:
        assert callable(get_calculator)

    def test_configure_calculator_exported(self) -> None:
        assert callable(configure_calculator)

    def test_reset_calculator_exported(self) -> None:
        assert callable(reset_calculator)
