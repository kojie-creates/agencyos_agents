"""
Tests for ReportAggregator — WQ-UNI-222
=========================================
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pytest

from src.protocols.runtime.reporting.aggregator import ReportAggregator
from src.protocols.runtime.reporting.schemas import (
    ReportType,
    ReportCadence,
    ReportDeliveryConfig,
    TenantReportScope,
    DeliveryMechanism,
)
from src.protocols.runtime.state.immutable_event_log import EventRecord


class TestTenantIsolation:
    """Constraint 4: All queries MUST filter by org_id. No cross-tenant aggregation."""

    def test_scope_requires_org_id(self):
        with pytest.raises(ValueError, match="org_id is required"):
            TenantReportScope(org_id="", region="US-CA", jurisdiction="US-CA")

    def test_scope_requires_region(self):
        with pytest.raises(ValueError, match="region is required"):
            TenantReportScope(org_id="acme", region="", jurisdiction="US-CA")

    def test_scope_requires_jurisdiction(self):
        with pytest.raises(ValueError, match="jurisdiction is required"):
            TenantReportScope(org_id="acme", region="US-CA", jurisdiction="")

    def test_scope_allows_org_id_only(self):
        scope = TenantReportScope(
            org_id="acme",
            region="US-CA",
            jurisdiction="US-CA",
        )
        assert scope.org_id == "acme"
        assert scope.region == "US-CA"
        assert scope.jurisdiction == "US-CA"

    def test_scope_allows_orgs_must_match_org_id(self):
        # allowed_orgs must be exactly {org_id} — tenant isolation
        with pytest.raises(ValueError, match="Tenant isolation violation"):
            TenantReportScope(
                org_id="acme",
                region="US-CA",
                jurisdiction="US-CA",
                allowed_orgs=frozenset({"acme", "globocorp"}),  # cross-tenant!
            )


class TestCompliancePostureAggregator:
    """Test compliance posture report aggregation."""

    def _make_scope(self, org_id="acme"):
        return TenantReportScope(
            org_id=org_id,
            region="US-CA",
            jurisdiction="US-CA",
        )

    def _make_event(
        self,
        event_type,
        org_id="acme",
        trace_id="trace1",
        payload=None,
    ):
        # trace_id must be in payload for the aggregator's _query() to find it
        event_payload = dict(payload) if payload else {}
        if "trace_id" not in event_payload:
            event_payload["trace_id"] = trace_id
        return EventRecord(
            event_id="ev1",
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            event_type=event_type,
            payload=event_payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region="US-CA",
            jurisdiction="US-CA",
            ai_system_id="test-aggregator",
        )

    def test_compliance_status_compliant(self):
        mock_log = MagicMock()
        scope = self._make_scope()

        events = [
            self._make_event("governance_decision", trace_id="trace1", payload={"admissible": True}),
            self._make_event("governance_decision", trace_id="trace2", payload={"admissible": True}),
        ]

        mock_log.get_events.return_value = events

        agg = ReportAggregator(mock_log, scope)
        cadence = ReportCadence(cadence_type="daily", hour_utc=2)
        delivery = ReportDeliveryConfig(
            mechanism="api_pull",
            transport_id=None,
            endpoint="/reports/acme/compliance_posture/2026-04-01_2026-04-07.json",
        )

        with patch("runtime.reporting.aggregator.get_window", return_value=("2026-04-01T00:00:00Z", "2026-04-01T23:59:59Z")):
            report = agg.build_compliance_posture_report(cadence, delivery)

        assert report.compliance_status == "COMPLIANT"
        assert report.summary["total_workflows"] == 2
        assert report.summary["allowed"] == 2
        assert report.summary["blocked"] == 0
        assert report.summary["overridden"] == 0

    def test_compliance_status_non_compliant(self):
        mock_log = MagicMock()
        scope = self._make_scope()

        events = [
            self._make_event("governance_decision", trace_id="trace1", payload={"admissible": True}),
            # Use admissible=False to trigger BLOCKED path
            self._make_event("governance_decision", trace_id="trace2", payload={"admissible": False}),
        ]

        mock_log.get_events.return_value = events

        agg = ReportAggregator(mock_log, scope)
        cadence = ReportCadence(cadence_type="daily", hour_utc=2)
        delivery = ReportDeliveryConfig(
            mechanism="api_pull",
            transport_id=None,
            endpoint="/reports/acme/compliance_posture/2026-04-01_2026-04-07.json",
        )

        with patch("runtime.reporting.aggregator.get_window", return_value=("2026-04-01T00:00:00Z", "2026-04-01T23:59:59Z")):
            report = agg.build_compliance_posture_report(cadence, delivery)

        # Non-compliant because blocked > 0 (admissible=False → blocked trace)
        assert report.compliance_status == "NON_COMPLIANT"

    def test_metadata_has_required_fields(self):
        mock_log = MagicMock()
        scope = self._make_scope()

        mock_log.get_events.return_value = []

        agg = ReportAggregator(mock_log, scope)
        cadence = ReportCadence(cadence_type="daily", hour_utc=2)
        delivery = ReportDeliveryConfig(
            mechanism="api_pull",
            transport_id=None,
            endpoint="/reports/acme/compliance_posture/2026-04-01_2026-04-07.json",
        )

        with patch("runtime.reporting.aggregator.get_window", return_value=("2026-04-01T00:00:00Z", "2026-04-01T23:59:59Z")):
            report = agg.build_compliance_posture_report(cadence, delivery)

        assert report.metadata.report_type == "compliance_posture"
        assert report.metadata.org_id == "acme"
        assert report.metadata.region == "US-CA"
        assert report.metadata.jurisdiction == "US-CA"
        assert report.metadata.schema_version == "1.0"


class TestViolationSummaryAggregator:
    """Test violation summary report aggregation."""

    def _make_scope(self, org_id="acme"):
        return TenantReportScope(
            org_id=org_id,
            region="US-CA",
            jurisdiction="US-CA",
        )

    def _make_event(
        self,
        event_type,
        org_id="acme",
        trace_id="trace1",
        payload=None,
    ):
        # trace_id must be in payload for the aggregator's _query() to find it
        event_payload = dict(payload) if payload else {}
        if "trace_id" not in event_payload:
            event_payload["trace_id"] = trace_id
        return EventRecord(
            event_id="ev1",
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            event_type=event_type,
            payload=event_payload,
            timestamp=datetime.now(timezone.utc).isoformat(),
            region="US-CA",
            jurisdiction="US-CA",
            ai_system_id="test-aggregator",
        )

    def test_violation_counts(self):
        mock_log = MagicMock()
        scope = self._make_scope()

        events = [
            self._make_event(
                "ucl_control_violation",
                payload={"violation_id": "V1", "rule_id": "UCL-014"},
            ),
            self._make_event(
                "ucl_control_violation",
                payload={"violation_id": "V1", "rule_id": "UCL-014"},
            ),
            self._make_event(
                "sod_violation",
                payload={"violation_id": "V2", "rule_id": "UCL-016"},
            ),
        ]

        mock_log.get_events.return_value = events

        agg = ReportAggregator(mock_log, scope)
        cadence = ReportCadence(cadence_type="daily", hour_utc=2)
        delivery = ReportDeliveryConfig(
            mechanism="api_pull",
            transport_id=None,
            endpoint="/reports/acme/violation_summary/2026-04-01_2026-04-07.json",
        )

        with patch("runtime.reporting.aggregator.get_window", return_value=("2026-04-01T00:00:00Z", "2026-04-01T23:59:59Z")):
            report = agg.build_violation_summary_report(cadence, delivery)

        assert report.window_summary["total_violations"] == 3
        assert report.window_summary["ucl_violations"] == 2
        assert report.window_summary["sod_violations"] == 1
