"""
WQ-UNI-175 — ART-10 Data Quality Engine ControlViolationWriter Integration Tests.

Tests verify:
1. Violation path emits ControlViolationRecord when quality metric below threshold
2. Compliant path does NOT emit
3. Missing control_writer (None) does not crash
4. Quality metric assessment with lower_is_better flag

WQ-UNI-175 design reference: team/handoffs/WQ-UNI-175_architect_design.md §5
"""

from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from src.protocols.runtime.compliance.eu_ai_act.art10_data_quality import (
    ART10DataQualityEngine,
)


class TestART10DataQualityControlViolationIntegration:
    """Test ControlViolationWriter integration in ART10DataQualityEngine."""

    def test_violation_path_emits_record(self):
        """Data quality metric below threshold emits ControlViolationRecord."""
        # Arrange: Create engine with mock control_writer
        mock_writer = MagicMock()
        engine = ART10DataQualityEngine(control_writer=mock_writer)

        # Act: Assess with quality metric below threshold
        result = engine.assess_dataset_quality(
            dataset_id="test-dataset-001",
            quality_metric_gap="completeness",
            measured_value=0.60,  # below threshold of 0.85
            threshold=0.85,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-020"
        assert record.violation_type == "eu_ai_act_art10_data_quality_violation"
        assert record.blocked is False

    def test_compliant_path_no_emit(self):
        """Compliant quality metric does NOT emit."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART10DataQualityEngine(control_writer=mock_writer)

        # Act: Assess with quality metric at or above threshold
        result = engine.assess_dataset_quality(
            dataset_id="test-dataset-001",
            quality_metric_gap="completeness",
            measured_value=0.90,  # above threshold of 0.85
            threshold=0.85,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()

    def test_missing_control_writer_no_crash(self):
        """control_writer=None does not crash (silent skip)."""
        # Arrange: Engine with no control_writer
        engine = ART10DataQualityEngine(control_writer=None)

        # Act + Assert: Should not raise
        result = engine.assess_dataset_quality(
            dataset_id="test-dataset-001",
            quality_metric_gap="completeness",
            measured_value=0.60,  # below threshold
            threshold=0.85,
            actor_id="test-actor-001",
        )
        assert result is False

    def test_none_measured_value_is_non_compliant(self):
        """measured_value=None is treated as non-compliant."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART10DataQualityEngine(control_writer=mock_writer)

        # Act
        result = engine.assess_dataset_quality(
            dataset_id="test-dataset-001",
            quality_metric_gap="completeness",
            measured_value=None,  # no measurement
            threshold=0.85,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()

    def test_assess_quality_metric_lower_is_better(self):
        """assess_quality_metric with lower_is_better=True works correctly."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART10DataQualityEngine(control_writer=mock_writer)

        # Act: error rate of 0.05 <= threshold of 0.10 → compliant
        result = engine.assess_quality_metric(
            dataset_id="test-dataset-001",
            metric_name="error_rate",
            measured_value=0.05,
            threshold=0.10,
            lower_is_better=True,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is True
        mock_writer.write.assert_not_called()

    def test_assess_quality_metric_lower_is_better_violation(self):
        """assess_quality_metric with higher error rate emits violation."""
        # Arrange
        mock_writer = MagicMock()
        engine = ART10DataQualityEngine(control_writer=mock_writer)

        # Act: error rate of 0.15 > threshold of 0.10 → non-compliant
        result = engine.assess_quality_metric(
            dataset_id="test-dataset-001",
            metric_name="error_rate",
            measured_value=0.15,
            threshold=0.10,
            lower_is_better=True,
            actor_id="test-actor-001",
        )

        # Assert
        assert result is False
        mock_writer.write.assert_called_once()
        call_args = mock_writer.write.call_args
        record = call_args.kwargs["violation"]
        assert record.control_id == "UCL-020"
        assert record.violation_type == "eu_ai_act_art10_data_quality_violation"