"""
WQ-UNI-042 — Temporal Validity Engine: Test Suite

Tests for temporal_validity.py, validity_window.py, and validity_evaluator.py.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from src.protocols.runtime.compliance.validity_window import (
    ValidityCondition,
    TemporalValidityWindow,
    ValidityReport,
)
from src.protocols.runtime.compliance.temporal_validity import (
    parse_iso_date,
    evaluate_temporal_validity,
    evaluate_framework_validity,
    evaluate_algorithm_validity,
    run_validity_scan,
)
from src.protocols.runtime.compliance.validity_evaluator import (
    DomainValidityResult,
    CrossDomainValidityReport,
    TemporalValidityEvaluator,
)


# ---------------------------------------------------------------------------
# parse_iso_date tests
# ---------------------------------------------------------------------------

class TestParseIsoDate:
    def test_parse_datetime_string(self):
        result = parse_iso_date("2026-04-14T12:00:00Z")
        assert result is not None
        assert result.year == 2026
        assert result.month == 4
        assert result.day == 14

    def test_parse_date_only_string(self):
        result = parse_iso_date("2026-04-14")
        assert result is not None
        assert result.year == 2026
        assert result.month == 4
        assert result.day == 14

    def test_parse_none(self):
        result = parse_iso_date(None)
        assert result is None

    def test_parse_invalid(self):
        result = parse_iso_date("not-a-date")
        assert result is None


# ---------------------------------------------------------------------------
# ValidityCondition tests
# ---------------------------------------------------------------------------

class TestValidityCondition:
    def test_conditions_exist(self):
        assert ValidityCondition.VALID == "valid"
        assert ValidityCondition.EXPIRED == "expired"
        assert ValidityCondition.DEPRECATED == "deprecated"
        assert ValidityCondition.NOT_YET_VALID == "not_yet_valid"


# ---------------------------------------------------------------------------
# TemporalValidityWindow tests
# ---------------------------------------------------------------------------

class TestTemporalValidityWindow:
    def test_is_valid_property(self):
        window = TemporalValidityWindow(
            valid_from="2026-01-01T00:00:00Z",
            valid_until="2027-01-01T00:00:00Z",
            evaluated_at="2026-04-14T00:00:00Z",
            condition=ValidityCondition.VALID,
            entity_id="test_1",
            entity_type="framework",
        )
        assert window.is_valid is True
        assert window.is_expired is False

    def test_is_expired_property(self):
        window = TemporalValidityWindow(
            valid_from="2025-01-01T00:00:00Z",
            valid_until="2026-01-01T00:00:00Z",
            evaluated_at="2026-04-14T00:00:00Z",
            condition=ValidityCondition.EXPIRED,
            entity_id="test_2",
            entity_type="framework",
        )
        assert window.is_expired is True
        assert window.is_valid is False

    def test_to_dict(self):
        window = TemporalValidityWindow(
            valid_from="2026-01-01T00:00:00Z",
            valid_until="2027-01-01T00:00:00Z",
            evaluated_at="2026-04-14T00:00:00Z",
            condition=ValidityCondition.VALID,
            entity_id="test_3",
            entity_type="algorithm",
        )
        d = window.to_dict()
        assert d["entity_id"] == "test_3"
        assert d["condition"] == "valid"


# ---------------------------------------------------------------------------
# ValidityReport tests
# ---------------------------------------------------------------------------

class TestValidityReport:
    def test_to_dict(self):
        window = TemporalValidityWindow(
            valid_from="2026-01-01T00:00:00Z",
            valid_until="2027-01-01T00:00:00Z",
            evaluated_at="2026-04-14T00:00:00Z",
            condition=ValidityCondition.VALID,
            entity_id="test",
            entity_type="framework",
        )
        report = ValidityReport(
            report_id="r1",
            evaluated_at="2026-04-14T00:00:00Z",
            total_entities=1,
            valid_count=1,
            expired_count=0,
            deprecated_count=0,
            not_yet_valid_count=0,
            validity_windows=[window],
        )
        d = report.to_dict()
        assert d["report_id"] == "r1"
        assert len(d["validity_windows"]) == 1


# ---------------------------------------------------------------------------
# evaluate_temporal_validity tests
# ---------------------------------------------------------------------------

class TestEvaluateTemporalValidity:
    def test_valid_within_window(self):
        window = evaluate_temporal_validity(
            entity_id="test",
            entity_type="framework",
            valid_from="2026-01-01T00:00:00Z",
            valid_until="2027-01-01T00:00:00Z",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.VALID

    def test_expired_past_valid_until(self):
        window = evaluate_temporal_validity(
            entity_id="test",
            entity_type="framework",
            valid_from="2025-01-01T00:00:00Z",
            valid_until="2026-01-01T00:00:00Z",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.EXPIRED

    def test_not_yet_valid_before_valid_from(self):
        window = evaluate_temporal_validity(
            entity_id="test",
            entity_type="framework",
            valid_from="2027-01-01T00:00:00Z",
            valid_until="2028-01-01T00:00:00Z",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.NOT_YET_VALID

    def test_deprecated_near_expiry(self):
        # Within 30 days of expiry
        valid_until = datetime(2026, 6, 15, tzinfo=timezone.utc)
        window = evaluate_temporal_validity(
            entity_id="test",
            entity_type="framework",
            valid_from="2025-01-01T00:00:00Z",
            valid_until=valid_until.isoformat(),
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.DEPRECATED

    def test_indefinite_validity(self):
        window = evaluate_temporal_validity(
            entity_id="test",
            entity_type="framework",
            valid_from="2025-01-01T00:00:00Z",
            valid_until=None,
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.VALID


# ---------------------------------------------------------------------------
# evaluate_framework_validity tests
# ---------------------------------------------------------------------------

class TestEvaluateFrameworkValidity:
    def test_active_framework(self):
        window = evaluate_framework_validity(
            framework_id="HIPAA",
            effective_date="2020-01-01",
            expires_at="2030-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.VALID
        assert window.entity_type == "framework"

    def test_expired_framework(self):
        window = evaluate_framework_validity(
            framework_id="OLD-REG",
            effective_date="2020-01-01",
            expires_at="2025-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.EXPIRED


# ---------------------------------------------------------------------------
# evaluate_algorithm_validity tests
# ---------------------------------------------------------------------------

class TestEvaluateAlgorithmValidity:
    def test_active_algorithm(self):
        window = evaluate_algorithm_validity(
            algorithm_id="AES-256",
            activation_date="2020-01-01",
            sunset_date="2035-01-01",
            hard_deadline="2040-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.VALID

    def test_deprecated_algorithm(self):
        window = evaluate_algorithm_validity(
            algorithm_id="RSA-2048",
            activation_date="2020-01-01",
            sunset_date="2025-01-01",
            hard_deadline="2030-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.DEPRECATED

    def test_expired_algorithm(self):
        window = evaluate_algorithm_validity(
            algorithm_id="MD5",
            activation_date="2000-01-01",
            sunset_date="2010-01-01",
            hard_deadline="2020-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.EXPIRED

    def test_not_yet_active_algorithm(self):
        window = evaluate_algorithm_validity(
            algorithm_id="FUTURE-ALGO",
            activation_date="2030-01-01",
            sunset_date="2040-01-01",
            hard_deadline="2045-01-01",
            evaluated_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )
        assert window.condition == ValidityCondition.NOT_YET_VALID


# ---------------------------------------------------------------------------
# run_validity_scan tests
# ---------------------------------------------------------------------------

class TestRunValidityScan:
    def test_scan_multiple_entities(self):
        entities = [
            {
                "entity_id": "framework_1",
                "entity_type": "framework",
                "valid_from": "2025-01-01",
                "valid_until": "2027-01-01",
            },
            {
                "entity_id": "framework_2",
                "entity_type": "framework",
                "valid_from": "2025-01-01",
                "valid_until": "2024-01-01",  # expired
            },
        ]
        report = run_validity_scan(entities)
        assert report.total_entities == 2
        assert report.valid_count == 1
        assert report.expired_count == 1

    def test_scan_empty_entities(self):
        report = run_validity_scan([])
        assert report.total_entities == 0
        assert report.valid_count == 0


# ---------------------------------------------------------------------------
# DomainValidityResult tests
# ---------------------------------------------------------------------------

class TestDomainValidityResult:
    def test_domain_result(self):
        window = TemporalValidityWindow(
            valid_from="2026-01-01T00:00:00Z",
            valid_until="2027-01-01T00:00:00Z",
            evaluated_at="2026-04-14T00:00:00Z",
            condition=ValidityCondition.VALID,
            entity_id="test",
            entity_type="framework",
        )
        result = DomainValidityResult(
            domain="regulatory",
            total_entities=1,
            valid_count=1,
            expired_count=0,
            deprecated_count=0,
            not_yet_valid_count=0,
            windows=[window],
        )
        assert result.domain == "regulatory"


# ---------------------------------------------------------------------------
# CrossDomainValidityReport tests
# ---------------------------------------------------------------------------

class TestCrossDomainValidityReport:
    def test_has_expired_property(self):
        report = CrossDomainValidityReport(
            report_id="r1",
            evaluated_at="2026-04-14T00:00:00Z",
            domains=[],
            overall_valid_count=0,
            overall_expired_count=1,
            overall_deprecated_count=0,
            overall_not_yet_valid_count=0,
        )
        assert report.has_expired is True

    def test_has_deprecated_property(self):
        report = CrossDomainValidityReport(
            report_id="r1",
            evaluated_at="2026-04-14T00:00:00Z",
            domains=[],
            overall_valid_count=0,
            overall_expired_count=0,
            overall_deprecated_count=1,
            overall_not_yet_valid_count=0,
        )
        assert report.has_deprecated is True


# ---------------------------------------------------------------------------
# TemporalValidityEvaluator tests
# ---------------------------------------------------------------------------

class TestTemporalValidityEvaluator:
    def test_evaluate_without_stores(self):
        evaluator = TemporalValidityEvaluator()
        report = evaluator.evaluate_all_domains()
        assert report.overall_valid_count == 0
        assert report.overall_expired_count == 0

    def test_evaluate_regulatory_domain_empty_store(self):
        mock_store = Mock()
        mock_store._current = {}
        evaluator = TemporalValidityEvaluator(framework_store=mock_store)
        result = evaluator.evaluate_regulatory_domain()
        assert result.domain == "regulatory"
        assert result.total_entities == 0

    def test_evaluate_regulatory_domain_with_data(self):
        mock_store = Mock()
        mock_store._current = {
            "HIPAA": {
                "effective_date": "2020-01-01",
                "expires_at": "2030-01-01",
            },
            "OLD-REG": {
                "effective_date": "2020-01-01",
                "expires_at": "2025-01-01",
            },
        }
        evaluator = TemporalValidityEvaluator(framework_store=mock_store)
        result = evaluator.evaluate_regulatory_domain()
        assert result.total_entities == 2
        # One should be valid, one expired
        assert result.valid_count + result.expired_count == 2
