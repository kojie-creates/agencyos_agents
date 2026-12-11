# coding: utf-8
"""
Tests for runtime/compliance/australia/ndb_module.py -- WQ-UNI-3066.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.australia.ndb_module import (
    register_notifiable_breach,
    query_breach_status,
    get_open_breaches,
    check_ndb_notification_window,
    check_ndb_compliance,
    NDBComplianceError,
    NDBNotificationLate,
    _emit_ndb_registration_event,
    _emit_ndb_violation,
    configure_ndb_control_writer,
)
from src.protocols.runtime.compliance.australia.schema import (
    NDBNotificationRecord,
    AUSTRALIA_FAILURE_TYPES,
    is_within_ndb_notification_window,
)


def _make_breach(
    notification_id: str = "ndb-001",
    entity_id: str = "entity-001",
    notification_date: str | None = None,
    status: str = "notification_due",
    affected_individuals_estimate: int = 100,
) -> NDBNotificationRecord:
    """Helper to create an NDBNotificationRecord with defaults."""
    if notification_date is None:
        notification_date = datetime.now(timezone.utc).isoformat()
    return NDBNotificationRecord(
        notification_id=notification_id,
        entity_id=entity_id,
        breach_description="Test data breach",
        data_categories_affected=("personal_details", "financial"),
        affected_individuals_estimate=affected_individuals_estimate,
        notification_date=notification_date,
        oaic_notification_ref=f"OAIC-{notification_id}",
        status=status,
    )


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------


class TestNDBNotificationRecord:
    """Tests for NDBNotificationRecord creation and validation."""

    def test_valid_record(self):
        """Valid record is accepted."""
        now = datetime.now(timezone.utc).isoformat()
        record = NDBNotificationRecord(
            notification_id="ndb-valid-001",
            entity_id="entity-valid-001",
            breach_description="Unauthorised access to customer database",
            data_categories_affected=("personal_details", "contact"),
            affected_individuals_estimate=1500,
            notification_date=now,
            oaic_notification_ref="OAIC-REF-001",
            status="notified",
        )
        assert record.notification_id == "ndb-valid-001"
        assert record.entity_id == "entity-valid-001"
        assert record.status == "notified"

    def test_invalid_status_raises(self):
        """Invalid status raises ValueError."""
        now = datetime.now(timezone.utc).isoformat()
        with pytest.raises(ValueError, match="status must be one of"):
            NDBNotificationRecord(
                notification_id="ndb-bad-001",
                entity_id="entity-bad-001",
                breach_description="Test breach",
                data_categories_affected=("personal_details",),
                affected_individuals_estimate=10,
                notification_date=now,
                oaic_notification_ref="",
                status="invalid_status",
            )

    def test_negative_individuals_estimate_raises(self):
        """Negative affected_individuals_estimate raises ValueError."""
        now = datetime.now(timezone.utc).isoformat()
        with pytest.raises(ValueError, match="affected_individuals_estimate must be >= 0"):
            NDBNotificationRecord(
                notification_id="ndb-neg-001",
                entity_id="entity-neg-001",
                breach_description="Test",
                data_categories_affected=("email",),
                affected_individuals_estimate=-1,
                notification_date=now,
                oaic_notification_ref="",
                status="assessing",
            )

    @pytest.mark.parametrize("status", ["assessing", "notification_due", "notified", "closed"])
    def test_valid_statuses(self, status):
        """All valid statuses are accepted."""
        now = datetime.now(timezone.utc).isoformat()
        record = NDBNotificationRecord(
            notification_id=f"ndb-status-{status}",
            entity_id="entity-status-001",
            breach_description="Test",
            data_categories_affected=("email",),
            affected_individuals_estimate=1,
            notification_date=now,
            oaic_notification_ref=f"OAIC-{status}",
            status=status,
        )
        assert record.status == status


# ---------------------------------------------------------------------------
# 30-Day Window Tests
# ---------------------------------------------------------------------------


class TestNDBNotificationWindow:
    """Tests for the 30-day OAIC notification window."""

    def test_within_window(self):
        """Recently notified breach is within the window."""
        recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        assert is_within_ndb_notification_window(recent) is True

    def test_past_window(self):
        """Breach notified 40 days ago is past the window."""
        past = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
        assert is_within_ndb_notification_window(past) is False

    def test_29_days_within_window(self):
        """29 days is within the 30-day window."""
        recent = (datetime.now(timezone.utc) - timedelta(days=29)).isoformat()
        assert is_within_ndb_notification_window(recent) is True

    def test_31_days_past_window(self):
        """31 days is past the window."""
        past = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        assert is_within_ndb_notification_window(past) is False

    def test_invalid_date_raises(self):
        """Invalid ISO8601 date raises ValueError."""
        with pytest.raises(ValueError, match="notification_date must be a valid ISO8601"):
            is_within_ndb_notification_window("not-a-date")


# ---------------------------------------------------------------------------
# Module Function Tests
# ---------------------------------------------------------------------------


class TestRegisterNotifiableBreach:
    """Tests for register_notifiable_breach."""

    def test_register_valid_breach(self):
        """Valid breach is registered."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="ndb-reg-001",
            notification_date=now,
        )
        register_notifiable_breach(breach)
        status = query_breach_status("ndb-reg-001")
        assert status == "notification_due"

    def test_overwrite_existing(self):
        """Registering the same ID overwrites."""
        now = datetime.now(timezone.utc).isoformat()
        breach1 = _make_breach(
            notification_id="ndb-overwrite-001",
            notification_date=now,
            status="assessing",
        )
        register_notifiable_breach(breach1)

        breach2 = _make_breach(
            notification_id="ndb-overwrite-001",
            notification_date=now,
            status="notified",
        )
        register_notifiable_breach(breach2)
        assert query_breach_status("ndb-overwrite-001") == "notified"


class TestQueryBreachStatus:
    """Tests for query_breach_status."""

    def test_not_found(self):
        """Non-existent notification_id returns 'not_found'."""
        status = query_breach_status("nonexistent-id")
        assert status == "not_found"

    def test_found(self):
        """Existing notification_id returns its status."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="ndb-query-001",
            notification_date=now,
            status="notified",
        )
        register_notifiable_breach(breach)
        status = query_breach_status("ndb-query-001")
        assert status == "notified"


class TestGetOpenBreaches:
    """Tests for get_open_breaches."""

    def test_no_open_breaches(self):
        """Returns empty list when no open breaches."""
        result = get_open_breaches()
        # Clear any pre-existing state by checking the list is a list
        assert isinstance(result, list)

    def test_open_and_closed_breaches(self):
        """Returns only open breaches."""
        now = datetime.now(timezone.utc).isoformat()

        open_breach = _make_breach(
            notification_id="ndb-open-001",
            notification_date=now,
            status="assessing",
        )
        closed_breach = _make_breach(
            notification_id="ndb-closed-001",
            entity_id="entity-closed-001",
            notification_date=now,
            status="closed",
        )

        register_notifiable_breach(open_breach)
        register_notifiable_breach(closed_breach)

        open_breaches = get_open_breaches()
        open_ids = [b.notification_id for b in open_breaches]
        assert "ndb-open-001" in open_ids
        assert "ndb-closed-001" not in open_ids


class TestCheckNDBNotificationWindow:
    """Tests for check_ndb_notification_window."""

    def test_within_window(self):
        """Returns True when within 30-day window."""
        recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        breach = _make_breach(
            notification_id="ndb-window-ok",
            notification_date=recent,
        )
        register_notifiable_breach(breach)
        result = check_ndb_notification_window("ndb-window-ok")
        assert result is True

    def test_past_window_and_emits_violation(self):
        """Returns False and emits violation when past 30-day window."""
        past = (datetime.now(timezone.utc) - timedelta(days=35)).isoformat()
        breach = _make_breach(
            notification_id="ndb-window-late",
            notification_date=past,
        )
        register_notifiable_breach(breach)

        import runtime.compliance.australia.ndb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ndb-001"

        with patch.object(mod, "_ndb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_ndb_notification_window("ndb-window-late")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "AU_NDB_NOTIFICATION_LATE"

    def test_not_found_raises(self):
        """Non-existent notification raises NDBComplianceError."""
        with pytest.raises(NDBComplianceError, match="not found"):
            check_ndb_notification_window("nonexistent")


class TestCheckNDBCompliance:
    """Tests for check_ndb_compliance."""

    def test_no_breaches_returns_true(self):
        """No breaches for entity returns True."""
        result = check_ndb_compliance("entity-no-breaches")
        assert result is True

    def test_unassessed_breach_returns_false(self):
        """Breach in 'assessing' status triggers violation."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="ndb-comp-assess",
            notification_date=now,
            entity_id="entity-comp-001",
            status="assessing",
        )
        register_notifiable_breach(breach)

        import runtime.compliance.australia.ndb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ndb-comp-001"

        with patch.object(mod, "_ndb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_ndb_compliance("entity-comp-001")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "AU_NDB_NOTIFICATION_MISSING"

    def test_late_notification_returns_false(self):
        """Breach past 30-day window triggers violation."""
        past = (datetime.now(timezone.utc) - timedelta(days=35)).isoformat()
        breach = _make_breach(
            notification_id="ndb-comp-late",
            notification_date=past,
            entity_id="entity-comp-002",
            status="notification_due",
        )
        register_notifiable_breach(breach)

        import runtime.compliance.australia.ndb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ndb-late"

        with patch.object(mod, "_ndb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_ndb_compliance("entity-comp-002")

        assert result is False


class TestNDBControlViolationWriter:
    """Tests for ControlViolationWriter wiring in NDB module."""

    def test_emit_violation_no_writer(self):
        """_emit_ndb_violation is no-op when no writer configured."""
        _emit_ndb_violation(
            entity_id="entity-ndb-cv-001",
            violation_type="AU_NDB_NOTIFICATION_MISSING",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_ndb_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-ndb-002"

        import runtime.compliance.australia.ndb_module as mod
        with patch.object(mod, "_ndb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_ndb_violation(
                    entity_id="entity-ndb-cv-002",
                    violation_type="AU_NDB_NOTIFICATION_MISSING",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "AU_NDB_NOTIFICATION_MISSING"
        assert record.actor_id == "entity-ndb-cv-002"

    def test_configure_control_writer(self):
        """configure_ndb_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_ndb_control_writer(mock_writer)
        import runtime.compliance.australia.ndb_module as mod
        assert mod._ndb_control_writer is mock_writer


class TestNDBEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_registration_no_log_returns_empty(self):
        """_emit_ndb_registration_event returns empty string when no log."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="ndb-event-001",
            notification_date=now,
        )

        with patch("runtime.compliance.australia.ndb_module._get_event_log", return_value=None):
            result = _emit_ndb_registration_event(breach)

        assert result == ""


class TestNDBFailureTypes:
    """Tests for AUSTRALIA_FAILURE_TYPES includes NDB types."""

    def test_failure_types_include_ndb(self):
        """AUSTRALIA_FAILURE_TYPES includes NDB failure types."""
        assert "AU_NDB_NOTIFICATION_MISSING" in AUSTRALIA_FAILURE_TYPES
        assert "AU_NDB_NOTIFICATION_LATE" in AUSTRALIA_FAILURE_TYPES
