"""
WQ-UNI-060 Confidence vs Accuracy Surface: Test Suite.
"""

import pytest
from src.protocols.runtime.diagnostics.confidence_surface.schema import (
    ConfidenceLevel,
    ConfidenceRecord,
    ConfidenceCalibrationReport,
    ConfidenceInvalidError,
    CONFIDENCE_LEVELS,
    _score_to_level,
)
from src.protocols.runtime.diagnostics.confidence_surface.calibrator import (
    compute_confidence_surface,
    aggregate_calibration_report,
)


class TestConfidenceLevelEnum:
    def test_all_levels_defined(self):
        levels = [l.value for l in ConfidenceLevel]
        assert "very_low" in levels
        assert "low" in levels
        assert "moderate" in levels
        assert "high" in levels
        assert "very_high" in levels

    def test_levels_are_str_enum(self):
        assert ConfidenceLevel.VERY_LOW.value == "very_low"
        assert ConfidenceLevel.LOW.value == "low"
        assert ConfidenceLevel.MODERATE.value == "moderate"
        assert ConfidenceLevel.HIGH.value == "high"
        assert ConfidenceLevel.VERY_HIGH.value == "very_high"

    def test_confidence_levels_frozenset(self):
        assert isinstance(CONFIDENCE_LEVELS, frozenset)
        assert len(CONFIDENCE_LEVELS) == 5

    def test_cannot_create_invalid_level(self):
        with pytest.raises(ValueError):
            ConfidenceLevel("invalid_level")

    def test_score_to_level_boundaries(self):
        assert _score_to_level(0.0) == ConfidenceLevel.VERY_LOW
        assert _score_to_level(0.19) == ConfidenceLevel.VERY_LOW
        assert _score_to_level(0.2) == ConfidenceLevel.LOW
        assert _score_to_level(0.39) == ConfidenceLevel.LOW
        assert _score_to_level(0.4) == ConfidenceLevel.MODERATE
        assert _score_to_level(0.59) == ConfidenceLevel.MODERATE
        assert _score_to_level(0.6) == ConfidenceLevel.HIGH
        assert _score_to_level(0.79) == ConfidenceLevel.HIGH
        assert _score_to_level(0.8) == ConfidenceLevel.VERY_HIGH
        assert _score_to_level(1.0) == ConfidenceLevel.VERY_HIGH


class TestConfidenceRecord:
    def test_creation(self):
        record = ConfidenceRecord(
            record_id="rec-123",
            output_id="out-456",
            confidence_score=0.85,
            confidence_level=ConfidenceLevel.VERY_HIGH,
            accuracy_verified=True,
            calibration_delta=0.15,
            temporal_context="2026-04-15T00:00:00Z",
        )
        assert record.record_id == "rec-123"
        assert record.confidence_score == 0.85
        assert record.confidence_level == ConfidenceLevel.VERY_HIGH

    def test_frozen(self):
        record = ConfidenceRecord(
            record_id="r",
            output_id="o",
            confidence_score=0.5,
            confidence_level=ConfidenceLevel.MODERATE,
            accuracy_verified=False,
            calibration_delta=0.0,
            temporal_context="t",
        )
        with pytest.raises(AttributeError):
            record.confidence_score = 0.9

    def test_to_dict(self):
        record = ConfidenceRecord(
            record_id="rec-123",
            output_id="out-456",
            confidence_score=0.75,
            confidence_level=ConfidenceLevel.HIGH,
            accuracy_verified=False,
            calibration_delta=0.25,
            temporal_context="2026-04-15T00:00:00Z",
        )
        d = record.to_dict()
        assert d["confidence_level"] == "high"


class TestConfidenceCalibrationReport:
    def test_creation(self):
        report = ConfidenceCalibrationReport(
            report_id="rep-123",
            records=(),
            mean_confidence=0.75,
            mean_accuracy=0.8,
            calibration_error=0.05,
            well_calibrated=True,
            generated_at="2026-04-15T00:00:00Z",
            temporal_context="2026-04-15T00:00:00Z",
        )
        assert report.mean_confidence == 0.75
        assert report.well_calibrated is True

    def test_frozen(self):
        report = ConfidenceCalibrationReport(
            report_id="r",
            records=(),
            mean_confidence=0.5,
            mean_accuracy=0.5,
            calibration_error=0.1,
            well_calibrated=True,
            generated_at="g",
            temporal_context="t",
        )
        with pytest.raises(AttributeError):
            report.calibration_error = 0.2

    def test_record_ids(self):
        record = ConfidenceRecord(
            record_id="rec-1",
            output_id="o",
            confidence_score=0.5,
            confidence_level=ConfidenceLevel.MODERATE,
            accuracy_verified=False,
            calibration_delta=0.0,
            temporal_context="t",
        )
        report = ConfidenceCalibrationReport(
            report_id="r",
            records=(record,),
            mean_confidence=0.5,
            mean_accuracy=0.0,
            calibration_error=0.0,
            well_calibrated=True,
            generated_at="g",
            temporal_context="t",
        )
        assert report.record_ids() == ("rec-1",)


class TestComputeConfidenceSurfaceSuccess:
    def test_high_confidence(self):
        record = compute_confidence_surface(output_id="out-123", confidence_score=0.85)
        assert record.confidence_level == ConfidenceLevel.VERY_HIGH

    def test_low_confidence(self):
        record = compute_confidence_surface(output_id="out-456", confidence_score=0.25)
        assert record.confidence_level == ConfidenceLevel.LOW

    def test_accuracy_verified_true(self):
        record = compute_confidence_surface(output_id="out", confidence_score=0.9, accuracy_verified=True)
        assert record.accuracy_verified is True
        assert record.calibration_delta == 0.1

    def test_accuracy_verified_false(self):
        record = compute_confidence_surface(output_id="out", confidence_score=0.9, accuracy_verified=False)
        assert record.calibration_delta == 0.9

    def test_temporal_context_present(self):
        record = compute_confidence_surface(output_id="out", confidence_score=0.5)
        assert "T" in record.temporal_context

    def test_record_has_unique_id(self):
        r1 = compute_confidence_surface("out", 0.5)
        r2 = compute_confidence_surface("out", 0.5)
        assert r1.record_id != r2.record_id


class TestComputeConfidenceSurfaceErrors:
    def test_confidence_below_zero_raises_error(self):
        with pytest.raises(ConfidenceInvalidError):
            compute_confidence_surface("out", -0.1)

    def test_confidence_above_one_raises_error(self):
        with pytest.raises(ConfidenceInvalidError):
            compute_confidence_surface("out", 1.5)

    def test_confidence_at_boundaries(self):
        record_low = compute_confidence_surface("out", 0.0)
        assert record_low.confidence_score == 0.0
        record_high = compute_confidence_surface("out", 1.0)
        assert record_high.confidence_score == 1.0


class TestAggregateCalibrationReportSuccess:
    def test_single_record(self):
        record = compute_confidence_surface("out-1", 0.8)
        report = aggregate_calibration_report([record])
        assert len(report.records) == 1
        assert report.mean_confidence == 0.8

    def test_multiple_records(self):
        records = [
            compute_confidence_surface("out-1", 0.7),
            compute_confidence_surface("out-2", 0.9),
            compute_confidence_surface("out-3", 0.5),
        ]
        report = aggregate_calibration_report(records)
        assert len(report.records) == 3
        assert report.mean_confidence == 0.7

    def test_well_calibrated(self):
        records = [
            compute_confidence_surface("out-1", 0.8, accuracy_verified=True),
            compute_confidence_surface("out-2", 0.85, accuracy_verified=True),
        ]
        report = aggregate_calibration_report(records, threshold=0.2)
        assert report.well_calibrated is True

    def test_records_sorted_deterministically(self):
        records = [
            compute_confidence_surface("zebra", 0.5),
            compute_confidence_surface("alpha", 0.5),
        ]
        report = aggregate_calibration_report(records)
        # Records are sorted by record_id (UUID) for determinism
        assert len(report.record_ids()) == 2
        # Verify sorting is deterministic (same input = same order)
        report2 = aggregate_calibration_report(records)
        assert report.record_ids() == report2.record_ids()

    def test_report_has_unique_id(self):
        record = compute_confidence_surface("out", 0.5)
        r1 = aggregate_calibration_report([record])
        r2 = aggregate_calibration_report([record])
        assert r1.report_id != r2.report_id


class TestAggregateCalibrationReportErrors:
    def test_empty_records_raises_valueerror(self):
        with pytest.raises(ValueError, match="empty"):
            aggregate_calibration_report([])


class TestDeterminism:
    def test_aggregation_deterministic(self):
        records = [
            compute_confidence_surface("out-1", 0.7),
            compute_confidence_surface("out-2", 0.8),
        ]
        r1 = aggregate_calibration_report(records)
        r2 = aggregate_calibration_report(records)
        assert r1.mean_confidence == r2.mean_confidence
        assert r1.record_ids() == r2.record_ids()


class TestIntegration:
    def test_mixed_verification_states(self):
        records = [
            compute_confidence_surface("out-1", 0.9, accuracy_verified=True),
            compute_confidence_surface("out-2", 0.7, accuracy_verified=False),
            compute_confidence_surface("out-3", 0.8, accuracy_verified=True),
        ]
        report = aggregate_calibration_report(records)
        assert len(report.records) == 3
        assert report.mean_accuracy == pytest.approx(2/3, rel=0.01)
