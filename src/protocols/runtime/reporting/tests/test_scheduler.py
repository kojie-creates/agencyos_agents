"""
Tests for ReportScheduler — WQ-UNI-222
======================================
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pytest

from src.protocols.runtime.reporting.scheduler import (
    ReportScheduler,
    load_scheduled_report_registry,
    save_scheduled_report_registry,
    RegistryLoadError,
    SchedulerError,
    _is_speculative,
    _validate_subscription,
)
from src.protocols.runtime.reporting.schemas import (
    ReportType,
    ReportCadence,
    ReportDeliveryConfig,
    DeliveryMechanism,
    ScheduledReportSubscription,
    CadenceType,
)
from src.protocols.runtime.reporting.delivery_dispatcher import DeliveryDispatcher


class TestIsSpeculative:
    """Constraint 8: No speculative language in basis field."""

    def test_empty_is_speculative(self):
        assert _is_speculative("") is True

    def test_derived_from_is_speculative(self):
        assert _is_speculative("derived from operational data") is True

    def test_inferred_is_speculative(self):
        assert _is_speculative("inferred from audit log") is True

    def test_assumed_is_speculative(self):
        assert _is_speculative("assumed by the system") is True

    def test_likely_is_speculative(self):
        assert _is_speculative("likely to be the owner") is True

    def test_presumed_is_speculative(self):
        assert _is_speculative("presumed default owner") is True

    def test_probable_is_speculative(self):
        assert _is_speculative("probable submitter") is True

    def test_valid_basis_is_not_speculative(self):
        assert _is_speculative("Configured by compliance team on 2026-04-01") is False
        assert _is_speculative("Required by SOC2 control framework") is False


class TestReportCadenceValidation:
    """Validates cadence constraints per WQ-UNI-222 §2."""

    def test_daily_valid(self):
        c = ReportCadence(cadence_type="daily", hour_utc=2)
        assert c.cadence_type == "daily"
        assert c.hour_utc == 2
        assert c.timezone == "UTC"

    def test_weekly_valid(self):
        c = ReportCadence(cadence_type="weekly", hour_utc=2, day_of_week=0)
        assert c.cadence_type == "weekly"
        assert c.day_of_week == 0  # Monday

    def test_monthly_valid(self):
        c = ReportCadence(cadence_type="monthly", hour_utc=2, day_of_month=1)
        assert c.cadence_type == "monthly"
        assert c.day_of_month == 1

    def test_monthly_end_of_month(self):
        c = ReportCadence(cadence_type="monthly", hour_utc=2, day_of_month=0)
        assert c.day_of_month == 0  # end-of-month

    def test_hour_out_of_range(self):
        with pytest.raises(ValueError):
            ReportCadence(cadence_type="daily", hour_utc=24)

    def test_weekly_missing_day_of_week(self):
        with pytest.raises(ValueError):
            ReportCadence(cadence_type="weekly", hour_utc=2)

    def test_monthly_missing_day_of_month(self):
        with pytest.raises(ValueError):
            ReportCadence(cadence_type="monthly", hour_utc=2)


class TestReportDeliveryConfigValidation:
    """Validates delivery config constraints per WQ-UNI-222 §3."""

    def test_email_requires_transport_id(self):
        with pytest.raises(ValueError):
            ReportDeliveryConfig(mechanism="email", transport_id=None)

    def test_webhook_requires_transport_id(self):
        with pytest.raises(ValueError):
            ReportDeliveryConfig(mechanism="webhook", transport_id=None)

    def test_api_pull_no_transport_id(self):
        cfg = ReportDeliveryConfig(
            mechanism="api_pull",
            transport_id=None,
            endpoint="/reports/acme/violation_summary/2026-04-01_2026-04-07.json",
        )
        assert cfg.mechanism == "api_pull"

    def test_retry_count_out_of_range(self):
        with pytest.raises(ValueError):
            ReportDeliveryConfig(
                mechanism="email",
                transport_id="t1",
                retry_count=5,
            )

    def test_retry_interval_out_of_range(self):
        with pytest.raises(ValueError):
            ReportDeliveryConfig(
                mechanism="email",
                transport_id="t1",
                retry_interval_seconds=10,
            )


class TestScheduledReportSubscription:
    """Validates subscription constraints per WQ-UNI-222 §9."""

    def test_speculative_basis_rejected(self):
        with pytest.raises(ValueError):
            ScheduledReportSubscription(
                report_id="r1",
                org_id="acme",
                report_type="compliance_posture",
                cadence=ReportCadence(cadence_type="daily"),
                delivery=ReportDeliveryConfig(
                    mechanism="api_pull",
                    transport_id=None,
                    endpoint="/reports/acme/compliance_posture/2026-04-01_2026-04-07.json",
                ),
                enabled=True,
                basis="derived from operational data",
            )


class TestRegistryLoadError:
    """Registry loading error conditions."""

    def test_missing_required_field(self):
        entry = {
            "report_id": "r1",
            # missing org_id
            "report_type": "compliance_posture",
            "cadence": {"cadence_type": "daily", "hour_utc": 2},
            "delivery": {"mechanism": "api_pull"},
            "enabled": True,
            "basis": "required by compliance team",
        }
        with pytest.raises(RegistryLoadError, match="missing required field"):
            _validate_subscription(entry, 0)

    def test_speculative_basis_in_registry(self):
        entry = {
            "report_id": "r1",
            "org_id": "acme",
            "report_type": "compliance_posture",
            "cadence": {"cadence_type": "daily", "hour_utc": 2},
            "delivery": {"mechanism": "api_pull"},
            "enabled": True,
            "basis": "inferred from audit log",
        }
        with pytest.raises(RegistryLoadError, match="speculative language"):
            _validate_subscription(entry, 0)

    def test_invalid_cadence_type(self):
        entry = {
            "report_id": "r1",
            "org_id": "acme",
            "report_type": "compliance_posture",
            "cadence": {"cadence_type": "hourly"},  # invalid
            "delivery": {"mechanism": "api_pull"},
            "enabled": True,
            "basis": "required",
        }
        with pytest.raises(RegistryLoadError, match="Invalid cadence"):
            _validate_subscription(entry, 0)


class TestReportSchedulerTick:
    """Test scheduler tick() orchestration."""

    def test_tick_no_subscriptions(self):
        mock_log = MagicMock()
        mock_dispatcher = MagicMock(spec=DeliveryDispatcher)

        with patch("runtime.reporting.scheduler.load_scheduled_report_registry", return_value=[]):
            scheduler = ReportScheduler(
                event_log=mock_log,
                delivery_dispatcher=mock_dispatcher,
            )
            results = scheduler.tick()
            assert results == []

    def test_disabled_subscription_skipped(self):
        mock_log = MagicMock()
        mock_dispatcher = MagicMock(spec=DeliveryDispatcher)

        sub = ScheduledReportSubscription(
            report_id="r1",
            org_id="acme",
            report_type="compliance_posture",
            cadence=ReportCadence(cadence_type="daily", hour_utc=0),
            delivery=ReportDeliveryConfig(
                mechanism="api_pull",
                transport_id=None,
                endpoint="/reports/acme/compliance_posture/2026-04-01_2026-04-07.json",
            ),
            enabled=False,
            basis="required by compliance team",
        )

        with patch("runtime.reporting.scheduler.load_scheduled_report_registry", return_value=[sub]):
            scheduler = ReportScheduler(
                event_log=mock_log,
                delivery_dispatcher=mock_dispatcher,
                now_fn=lambda: datetime(2026, 4, 16, 0, 0, 0, tzinfo=timezone.utc),
            )
            results = scheduler.tick()
            assert results == []
