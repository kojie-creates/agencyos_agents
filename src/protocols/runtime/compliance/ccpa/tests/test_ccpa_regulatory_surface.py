"""
Tests for runtime/compliance/ccpa/regulatory_surface.py -- WQ-UNI-3084.
"""

from __future__ import annotations

import pytest

import runtime.compliance.ccpa.regulatory_surface as _ccpa_rs

from src.protocols.runtime.compliance.ccpa.regulatory_surface import (
    CCPAApplicabilityCheck,
    query_ccpa_regulatory_surface,
    get_applicable_ccpa_frameworks,
    configure_ccpa_control_writer,
)


class TestQueryEmpty:
    """No data returns empty assessment."""

    def test_query_empty_no_ca_data(self):
        result = query_ccpa_regulatory_surface("entity-001")
        assert result["entity_id"] == "entity-001"
        assert result["applicability_status"] == "out_of_scope"
        assert result["ccpa_in_scope"] is False
        assert result["rights_assessment"] == {}


class TestQueryWithData:
    """Populated query returns correct shape."""

    def test_query_with_ca_data(self):
        result = query_ccpa_regulatory_surface(
            "entity-001",
            processes_ca_residents_data=True,
        )
        assert "applicability_status" in result
        assert "rights_assessment" in result
        assert "queried_at" in result

    def test_query_result_structure(self):
        result = query_ccpa_regulatory_surface("entity-001")
        expected_keys = {
            "entity_id", "applicability_status", "applicability_rationale",
            "ccpa_in_scope", "rights_assessment", "queried_at",
        }
        assert expected_keys.issubset(result.keys())


class TestApplicabilityRevenueThreshold:
    """>$25M triggers in-scope."""

    def test_revenue_over_25m(self):
        status, reason = CCPAApplicabilityCheck.check(
            annual_revenue_over_25m=True,
        )
        assert status == "in_scope"
        assert "revenue" in reason


class TestApplicability100kConsumers:
    """100K+ consumers triggers in-scope."""

    def test_100k_consumers(self):
        status, reason = CCPAApplicabilityCheck.check(
            controls_data_of_100k_plus_consumers=True,
        )
        assert status == "in_scope"
        assert "100,000" in reason


class TestApplicability50pctRevenue:
    """50%+ PI revenue triggers in-scope."""

    def test_50pct_revenue(self):
        status, reason = CCPAApplicabilityCheck.check(
            derives_50pct_revenue_from_sale_of_pi=True,
        )
        assert status == "in_scope"
        assert "50%" in reason


class TestApplicabilityBelowThresholds:
    """Below all thresholds is out-of-scope."""

    def test_below_all_thresholds(self):
        status, reason = CCPAApplicabilityCheck.check()
        assert status == "out_of_scope"
        assert "$25M" in reason

    def test_all_false_explicit(self):
        status, reason = CCPAApplicabilityCheck.check(
            annual_revenue_over_25m=False,
            controls_data_of_100k_plus_consumers=False,
            derives_50pct_revenue_from_sale_of_pi=False,
        )
        assert status == "out_of_scope"


class TestApplicableFrameworks:
    """get_applicable_ccpa_frameworks returns correct values."""

    def test_in_scope_returns_ccpa(self):
        frameworks = get_applicable_ccpa_frameworks(
            annual_revenue_over_25m=True,
        )
        assert frameworks == ("ccpa",)

    def test_out_of_scope_returns_empty(self):
        frameworks = get_applicable_ccpa_frameworks()
        assert frameworks == ()


class TestConfigureControlWriter:
    """Module-level writer configuration works."""

    def test_configure_writer(self):
        mock_writer = object()
        configure_ccpa_control_writer(mock_writer)
        assert _ccpa_rs._control_writer is mock_writer

    def test_configure_none(self):
        configure_ccpa_control_writer(None)
        assert _ccpa_rs._control_writer is None
