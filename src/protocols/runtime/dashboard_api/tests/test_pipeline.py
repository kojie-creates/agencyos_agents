"""Tests for DashboardPipeline risk methods — MOCK-BR-004.

REQ IDs: 016, 017, 018, 019
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.dashboard_api.pipeline import DashboardPipeline
from src.protocols.runtime.risk import (
    DriftAlert,
    DriftType,
    LandscapeChangeEvent,
    LandscapeChangeType,
    RiskLevel,
    RiskScore,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_store():
    return MagicMock()


@pytest.fixture
def mock_mapper():
    return MagicMock()


@pytest.fixture
def mock_manifest_engine():
    return MagicMock()


@pytest.fixture
def mock_risk_calculator():
    calc = MagicMock()
    calc.compute_all.return_value = [
        RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.9,
            coverage_gap_risk=0.1,
            violation_severity=0.0,
            attestation_freshness=0.95,
            composite_risk=0.12,
            risk_level=RiskLevel.LOW,
            computed_at="2026-05-05T12:00:00",
        ),
        RiskScore(
            control_id="CTRL-002",
            framework_id="SOC2_TSC",
            effectiveness_score=0.6,
            coverage_gap_risk=0.5,
            violation_severity=0.4,
            attestation_freshness=0.5,
            composite_risk=0.55,
            risk_level=RiskLevel.HIGH,
            computed_at="2026-05-05T12:00:00",
        ),
        RiskScore(
            control_id="CTRL-003",
            framework_id="ISO_27001",
            effectiveness_score=0.3,
            coverage_gap_risk=0.8,
            violation_severity=0.9,
            attestation_freshness=0.1,
            composite_risk=0.88,
            risk_level=RiskLevel.CRITICAL,
            computed_at="2026-05-05T12:00:00",
        ),
    ]
    calc.compute_by_framework.return_value = [
        RiskScore(
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            effectiveness_score=0.9,
            coverage_gap_risk=0.1,
            violation_severity=0.0,
            attestation_freshness=0.95,
            composite_risk=0.12,
            risk_level=RiskLevel.LOW,
            computed_at="2026-05-05T12:00:00",
        ),
    ]
    return calc


@pytest.fixture
def mock_drift_detector():
    detector = MagicMock()
    detector.detect.return_value = [
        DriftAlert(
            alert_id="drift-001",
            control_id="CTRL-001",
            framework_id="SOC2_TSC",
            drift_type=DriftType.EFFECTIVENESS_DECAY,
            previous_value=0.9,
            current_value=0.6,
            magnitude=0.3,
            detected_at="2026-05-05T12:00:00",
            severity=RiskLevel.HIGH,
        ),
    ]
    return detector


@pytest.fixture
def mock_regulatory_monitor():
    monitor = MagicMock()
    monitor.check_for_changes.return_value = [
        LandscapeChangeEvent(
            event_id="reg-001",
            framework_id="GDPR",
            change_type=LandscapeChangeType.REQUIREMENT_ADDED,
            detail="New Article 30 record-keeping requirement",
            affected_controls=["CTRL-010", "CTRL-011"],
            detected_at="2026-05-05T12:00:00",
        ),
    ]
    return monitor


@pytest.fixture
def pipeline(mock_store, mock_mapper, mock_manifest_engine):
    """Pipeline without risk modules (unconfigured)."""
    return DashboardPipeline(
        store=mock_store,
        mapper=mock_mapper,
        manifest_engine=mock_manifest_engine,
    )


@pytest.fixture
def pipeline_with_risk(mock_store, mock_mapper, mock_manifest_engine, mock_risk_calculator, mock_drift_detector, mock_regulatory_monitor):
    """Pipeline with all risk modules injected."""
    return DashboardPipeline(
        store=mock_store,
        mapper=mock_mapper,
        manifest_engine=mock_manifest_engine,
        risk_calculator=mock_risk_calculator,
        drift_detector=mock_drift_detector,
        regulatory_monitor=mock_regulatory_monitor,
    )


# ---------------------------------------------------------------------------
# get_risk_overview
# ---------------------------------------------------------------------------

class TestGetRiskOverview:
    """REQ 016 — Aggregate risk by framework per RiskLevel."""

    def test_returns_correct_framework_aggregation(self, pipeline_with_risk):
        """Verify framework-level aggregation with uppercase level keys."""
        result = pipeline_with_risk.get_risk_overview()

        assert "frameworks" in result
        assert "total_scores" in result
        assert "computed_at" in result

        assert result["total_scores"] == 3

        # SOC2_TSC: 1 LOW (CTRL-001) + 1 HIGH (CTRL-002)
        soc2 = result["frameworks"]["SOC2_TSC"]
        assert soc2["LOW"] == 1
        assert soc2["HIGH"] == 1
        assert soc2["MEDIUM"] == 0
        assert soc2["CRITICAL"] == 0

        # ISO_27001: 1 CRITICAL (CTRL-003)
        iso = result["frameworks"]["ISO_27001"]
        assert iso["CRITICAL"] == 1
        assert iso["LOW"] == 0
        assert iso["MEDIUM"] == 0
        assert iso["HIGH"] == 0

    def test_returns_error_dict_when_not_configured(self, pipeline):
        """Verify error dict when no risk_calculator injected."""
        result = pipeline.get_risk_overview()
        assert result == {"error": "risk_calculator not configured"}

    def test_cache_ttl_respected(self, pipeline_with_risk, mock_risk_calculator):
        """Second call within TTL returns cached result."""
        result1 = pipeline_with_risk.get_risk_overview()
        assert result1["total_scores"] == 3

        # Change mock return to verify cache is hit
        mock_risk_calculator.compute_all.return_value = []

        result2 = pipeline_with_risk.get_risk_overview()
        assert result2["total_scores"] == 3  # Still cached value

    def test_cache_expiry(self, pipeline_with_risk, mock_risk_calculator):
        """After TTL expires, fresh computation occurs."""
        # Create pipeline with 1ms TTL so cache expires immediately
        fast_pipeline = DashboardPipeline(
            store=pipeline_with_risk._store,
            mapper=pipeline_with_risk._mapper,
            manifest_engine=pipeline_with_risk._manifest_engine,
            risk_calculator=mock_risk_calculator,
            cache_ttl_seconds=0.001,
        )

        result1 = fast_pipeline.get_risk_overview()
        assert result1["total_scores"] == 3

        # Wait a tiny bit
        time.sleep(0.005)

        # Change mock to verify fresh call
        mock_risk_calculator.compute_all.return_value = [
            RiskScore(
                control_id="CTRL-001",
                framework_id="SOC2_TSC",
                effectiveness_score=0.9,
                coverage_gap_risk=0.1,
                violation_severity=0.0,
                attestation_freshness=0.95,
                composite_risk=0.12,
                risk_level=RiskLevel.LOW,
                computed_at="2026-05-05T12:00:00",
            ),
        ]

        result2 = fast_pipeline.get_risk_overview()
        assert result2["total_scores"] == 1  # Fresh value

    def test_computed_at_iso_format(self, pipeline_with_risk):
        """computed_at is a valid ISO8601 timestamp."""
        result = pipeline_with_risk.get_risk_overview()
        # Parse should not raise
        datetime.fromisoformat(result["computed_at"])


# ---------------------------------------------------------------------------
# get_risk_detail
# ---------------------------------------------------------------------------

class TestGetRiskDetail:
    """REQ 017 — Per-control risk scores for a framework."""

    def test_returns_scores_for_framework(self, pipeline_with_risk, mock_risk_calculator):
        """Verify per-control risk detail."""
        result = pipeline_with_risk.get_risk_detail("SOC2_TSC")
        assert len(result) == 1
        assert result[0]["control_id"] == "CTRL-001"
        assert result[0]["framework_id"] == "SOC2_TSC"
        assert result[0]["risk_level"] == "low"

    def test_returns_empty_list_when_not_configured(self, pipeline):
        """Verify empty list when no risk_calculator injected."""
        result = pipeline.get_risk_detail("SOC2_TSC")
        assert result == []

    def test_cache_ttl_respected(self, pipeline_with_risk, mock_risk_calculator):
        """Second call within TTL returns cached result."""
        result1 = pipeline_with_risk.get_risk_detail("SOC2_TSC")
        assert len(result1) == 1

        mock_risk_calculator.compute_by_framework.return_value = []

        result2 = pipeline_with_risk.get_risk_detail("SOC2_TSC")
        assert len(result2) == 1  # Cached

    def test_calls_compute_by_framework(self, pipeline_with_risk, mock_risk_calculator):
        """Verify compute_by_framework is called with correct arg."""
        pipeline_with_risk.get_risk_detail("ISO_27001")
        mock_risk_calculator.compute_by_framework.assert_called_once_with("ISO_27001")


# ---------------------------------------------------------------------------
# get_drift_alerts
# ---------------------------------------------------------------------------

class TestGetDriftAlerts:
    """REQ 018 — Recent drift alerts from DriftDetector."""

    def test_returns_alerts(self, pipeline_with_risk, mock_drift_detector):
        """Verify drift alerts are returned via to_dict."""
        result = pipeline_with_risk.get_drift_alerts()
        assert len(result) == 1
        assert result[0]["alert_id"] == "drift-001"
        assert result[0]["control_id"] == "CTRL-001"
        assert result[0]["drift_type"] == "effectiveness_decay"
        assert result[0]["severity"] == "high"

    def test_returns_empty_list_when_not_configured(self, pipeline):
        """Verify empty list when no drift_detector injected."""
        result = pipeline.get_drift_alerts()
        assert result == []

    def test_cache_ttl_respected(self, pipeline_with_risk, mock_drift_detector):
        """Second call within TTL returns cached result."""
        result1 = pipeline_with_risk.get_drift_alerts()
        assert len(result1) == 1

        mock_drift_detector.detect.return_value = []

        result2 = pipeline_with_risk.get_drift_alerts()
        assert len(result2) == 1  # Cached

    def test_calls_detect(self, pipeline_with_risk, mock_drift_detector):
        """Verify detect() is called."""
        pipeline_with_risk.get_drift_alerts()
        mock_drift_detector.detect.assert_called_once()


# ---------------------------------------------------------------------------
# get_regulatory_changes
# ---------------------------------------------------------------------------

class TestGetRegulatoryChanges:
    """REQ 019 — Recent regulatory landscape changes."""

    def test_returns_changes(self, pipeline_with_risk, mock_regulatory_monitor):
        """Verify regulatory changes are returned via to_dict."""
        result = pipeline_with_risk.get_regulatory_changes()
        assert len(result) == 1
        assert result[0]["event_id"] == "reg-001"
        assert result[0]["framework_id"] == "GDPR"
        assert result[0]["change_type"] == "requirement_added"

    def test_returns_empty_list_when_not_configured(self, pipeline):
        """Verify empty list when no regulatory_monitor injected."""
        result = pipeline.get_regulatory_changes()
        assert result == []

    def test_cache_ttl_respected(self, pipeline_with_risk, mock_regulatory_monitor):
        """Second call within TTL returns cached result."""
        result1 = pipeline_with_risk.get_regulatory_changes()
        assert len(result1) == 1

        mock_regulatory_monitor.check_for_changes.return_value = []

        result2 = pipeline_with_risk.get_regulatory_changes()
        assert len(result2) == 1  # Cached

    def test_calls_check_for_changes(self, pipeline_with_risk, mock_regulatory_monitor):
        """Verify check_for_changes() is called."""
        pipeline_with_risk.get_regulatory_changes()
        mock_regulatory_monitor.check_for_changes.assert_called_once()


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge cases for risk methods."""

    def test_get_risk_detail_unknown_framework(self, pipeline_with_risk, mock_risk_calculator):
        """Unknown framework returns empty list (compute_by_framework returns [])."""
        mock_risk_calculator.compute_by_framework.return_value = []
        result = pipeline_with_risk.get_risk_detail("UNKNOWN_FW")
        assert result == []

    def test_invalidate_cache(self, pipeline_with_risk, mock_risk_calculator):
        """invalidate_cache clears all risk cache entries."""
        result1 = pipeline_with_risk.get_risk_overview()
        assert result1["total_scores"] == 3

        pipeline_with_risk.invalidate_cache()

        mock_risk_calculator.compute_all.return_value = [
            RiskScore(
                control_id="CTRL-001",
                framework_id="SOC2_TSC",
                effectiveness_score=0.9,
                coverage_gap_risk=0.1,
                violation_severity=0.0,
                attestation_freshness=0.95,
                composite_risk=0.12,
                risk_level=RiskLevel.LOW,
                computed_at="2026-05-05T12:00:00",
            ),
        ]
        result2 = pipeline_with_risk.get_risk_overview()
        assert result2["total_scores"] == 1  # Fresh, not cached
