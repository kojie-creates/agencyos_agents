# coding: utf-8
"""
Tests for runtime/compliance/new_zealand/npb_module.py -- WQ-UNI-3080.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.new_zealand.npb_module import (
    NPBAssessmentEngine,
    NPBBreachRecord,
    NPBComplianceError,
    NPBNotificationLate,
    NEW_ZEALAND_FAILURE_TYPES,
    NewZealandRegulatoryFramework,
    register_npb_breach,
    query_npb_status,
    get_open_npb_breaches,
    check_npb_notification_window,
    check_npb_compliance,
    is_within_npb_notification_window,
    configure_npb_control_writer,
    _emit_npb_violation,
    _emit_npb_registration_event,
)


def _make_breach(
    notification_id: str = "nz-npb-001",
    entity_id: str = "entity-001",
    notification_date: str | None = None,
    status: str = "notification_due",
    affected_individuals_estimate: int = 100,
    serious_harm_likely: bool = True,
    affected_individuals_notified: bool = False,
    individuals_notified_date: str = "",
) -> NPBBreachRecord:
    """Helper to create an NPBBreachRecord with defaults."""
    if notification_date is None:
        notification_date = datetime.now(timezone.utc).isoformat()
    return NPBBreachRecord(
        notification_id=notification_id,
        entity_id=entity_id,
        breach_description="Test privacy breach",
        data_categories_affected=("personal_details", "contact"),
        affected_individuals_estimate=affected_individuals_estimate,
        notification_date=notification_date,
        pc_notification_ref=f"PC-{notification_id}",
        status=status,
        serious_harm_likely=serious_harm_likely,
        affected_individuals_notified=affected_individuals_notified,
        individuals_notified_date=individuals_notified_date,
    )


# ---------------------------------------------------------------------------
# Schema Tests
# ---------------------------------------------------------------------------


class TestNPBBreachRecord:
    """Tests for NPBBreachRecord creation and validation."""

    def test_valid_record(self):
        """Valid record is accepted."""
        now = datetime.now(timezone.utc).isoformat()
        record = NPBBreachRecord(
            notification_id="nz-npb-valid-001",
            entity_id="entity-valid-001",
            breach_description="Unauthorised access to customer database",
            data_categories_affected=("personal_details", "contact"),
            affected_individuals_estimate=1500,
            notification_date=now,
            pc_notification_ref="PC-REF-001",
            status="pc_notified",
        )
        assert record.notification_id == "nz-npb-valid-001"
        assert record.entity_id == "entity-valid-001"
        assert record.status == "pc_notified"

    def test_invalid_status_raises(self):
        """Invalid status raises ValueError."""
        now = datetime.now(timezone.utc).isoformat()
        with pytest.raises(ValueError, match="status must be one of"):
            NPBBreachRecord(
                notification_id="nz-npb-bad-001",
                entity_id="entity-bad-001",
                breach_description="Test breach",
                data_categories_affected=("personal_details",),
                affected_individuals_estimate=10,
                notification_date=now,
                pc_notification_ref="",
                status="invalid_status",
            )

    def test_negative_individuals_estimate_raises(self):
        """Negative affected_individuals_estimate raises ValueError."""
        now = datetime.now(timezone.utc).isoformat()
        with pytest.raises(ValueError, match="affected_individuals_estimate must be >= 0"):
            NPBBreachRecord(
                notification_id="nz-npb-neg-001",
                entity_id="entity-neg-001",
                breach_description="Test",
                data_categories_affected=("email",),
                affected_individuals_estimate=-1,
                notification_date=now,
                pc_notification_ref="",
                status="assessing",
            )

    def test_notified_without_date_raises(self):
        """affected_individuals_notified=True without date raises ValueError."""
        now = datetime.now(timezone.utc).isoformat()
        with pytest.raises(ValueError, match="individuals_notified_date must be provided"):
            NPBBreachRecord(
                notification_id="nz-npb-date-001",
                entity_id="entity-date-001",
                breach_description="Test",
                data_categories_affected=("email",),
                affected_individuals_estimate=10,
                notification_date=now,
                pc_notification_ref="",
                status="individuals_notified",
                serious_harm_likely=True,
                affected_individuals_notified=True,
                individuals_notified_date="",
            )

    def test_notified_with_date_ok(self):
        """affected_individuals_notified with date is accepted."""
        now = datetime.now(timezone.utc).isoformat()
        record = NPBBreachRecord(
            notification_id="nz-npb-date-ok-001",
            entity_id="entity-date-ok-001",
            breach_description="Test",
            data_categories_affected=("email",),
            affected_individuals_estimate=10,
            notification_date=now,
            pc_notification_ref="PC-REF",
            status="individuals_notified",
            serious_harm_likely=True,
            affected_individuals_notified=True,
            individuals_notified_date=now,
        )
        assert record.affected_individuals_notified is True
        assert record.individuals_notified_date == now

    @pytest.mark.parametrize("status", ["assessing", "notification_due", "pc_notified", "individuals_notified", "closed"])
    def test_valid_statuses(self, status):
        """All valid statuses are accepted."""
        now = datetime.now(timezone.utc).isoformat()
        record = NPBBreachRecord(
            notification_id=f"nz-npb-status-{status}",
            entity_id="entity-status-001",
            breach_description="Test",
            data_categories_affected=("email",),
            affected_individuals_estimate=1,
            notification_date=now,
            pc_notification_ref=f"PC-{status}",
            status=status,
        )
        assert record.status == status


# ---------------------------------------------------------------------------
# 72-Hour Window Tests
# ---------------------------------------------------------------------------


class TestNPBNotificationWindow:
    """Tests for the 72-hour Privacy Commissioner notification window."""

    def test_within_window(self):
        """Recently notified breach is within the 72-hour window."""
        recent = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        assert is_within_npb_notification_window(recent) is True

    def test_past_window(self):
        """Breach notified 96 hours ago is past the 72-hour window."""
        past = (datetime.now(timezone.utc) - timedelta(hours=96)).isoformat()
        assert is_within_npb_notification_window(past) is False

    def test_71_hours_within_window(self):
        """71 hours is within the 72-hour window."""
        recent = (datetime.now(timezone.utc) - timedelta(hours=71)).isoformat()
        assert is_within_npb_notification_window(recent) is True

    def test_73_hours_past_window(self):
        """73 hours is past the 72-hour window."""
        past = (datetime.now(timezone.utc) - timedelta(hours=73)).isoformat()
        assert is_within_npb_notification_window(past) is False

    def test_invalid_date_raises(self):
        """Invalid ISO8601 date raises ValueError."""
        with pytest.raises(ValueError, match="notification_date must be a valid ISO8601"):
            is_within_npb_notification_window("not-a-date")


# ---------------------------------------------------------------------------
# Module Function Tests
# ---------------------------------------------------------------------------


class TestRegisterNpBBreach:
    """Tests for register_npb_breach."""

    def test_register_valid_breach(self):
        """Valid breach is registered."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-reg-001",
            notification_date=now,
        )
        register_npb_breach(breach)
        status = query_npb_status("nz-npb-reg-001")
        assert status == "notification_due"

    def test_overwrite_existing(self):
        """Registering the same ID overwrites."""
        now = datetime.now(timezone.utc).isoformat()
        breach1 = _make_breach(
            notification_id="nz-npb-overwrite-001",
            notification_date=now,
            status="assessing",
        )
        register_npb_breach(breach1)

        breach2 = _make_breach(
            notification_id="nz-npb-overwrite-001",
            notification_date=now,
            status="pc_notified",
        )
        register_npb_breach(breach2)
        assert query_npb_status("nz-npb-overwrite-001") == "pc_notified"


class TestQueryNpbStatus:
    """Tests for query_npb_status."""

    def test_not_found(self):
        """Non-existent notification_id returns 'not_found'."""
        status = query_npb_status("nonexistent-id")
        assert status == "not_found"

    def test_found(self):
        """Existing notification_id returns its status."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-query-001",
            notification_date=now,
            status="pc_notified",
        )
        register_npb_breach(breach)
        status = query_npb_status("nz-npb-query-001")
        assert status == "pc_notified"


class TestGetOpenNpBBreaches:
    """Tests for get_open_npb_breaches."""

    def test_no_open_breaches(self):
        """Returns empty list when no open breaches."""
        result = get_open_npb_breaches()
        assert isinstance(result, list)

    def test_open_and_closed_breaches(self):
        """Returns only open breaches."""
        now = datetime.now(timezone.utc).isoformat()

        open_breach = _make_breach(
            notification_id="nz-npb-open-001",
            notification_date=now,
            status="assessing",
        )
        closed_breach = _make_breach(
            notification_id="nz-npb-closed-001",
            entity_id="entity-closed-001",
            notification_date=now,
            status="closed",
        )

        register_npb_breach(open_breach)
        register_npb_breach(closed_breach)

        open_breaches = get_open_npb_breaches()
        open_ids = [b.notification_id for b in open_breaches]
        assert "nz-npb-open-001" in open_ids
        assert "nz-npb-closed-001" not in open_ids


class TestCheckNPBNotificationWindow:
    """Tests for check_npb_notification_window."""

    def test_within_window(self):
        """Returns True when within 72-hour window."""
        recent = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-window-ok",
            notification_date=recent,
        )
        register_npb_breach(breach)
        result = check_npb_notification_window("nz-npb-window-ok")
        assert result is True

    def test_past_window_and_emits_violation(self):
        """Returns False and emits violation when past 72-hour window."""
        past = (datetime.now(timezone.utc) - timedelta(hours=96)).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-window-late",
            notification_date=past,
        )
        register_npb_breach(breach)

        import runtime.compliance.new_zealand.npb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-nz-npb-001"

        with patch.object(mod, "_npb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_npb_notification_window("nz-npb-window-late")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "NZ_NPB_NOTIFICATION_LATE"

    def test_not_found_raises(self):
        """Non-existent notification raises NPBComplianceError."""
        with pytest.raises(NPBComplianceError, match="not found"):
            check_npb_notification_window("nonexistent")


class TestCheckNPBCompliance:
    """Tests for check_npb_compliance."""

    def test_no_breaches_returns_true(self):
        """No breaches for entity returns True."""
        result = check_npb_compliance("entity-no-breaches")
        assert result is True

    def test_unassessed_breach_returns_false(self):
        """Breach in 'assessing' status triggers violation."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-comp-assess",
            notification_date=now,
            entity_id="entity-comp-001",
            status="assessing",
        )
        register_npb_breach(breach)

        import runtime.compliance.new_zealand.npb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-nz-npb-comp-001"

        with patch.object(mod, "_npb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_npb_compliance("entity-comp-001")

        assert result is False
        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "NZ_NPB_NOTIFICATION_MISSING"

    def test_late_notification_returns_false(self):
        """Breach past 72-hour window triggers violation."""
        past = (datetime.now(timezone.utc) - timedelta(hours=96)).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-comp-late",
            notification_date=past,
            entity_id="entity-comp-002",
            status="notification_due",
        )
        register_npb_breach(breach)

        import runtime.compliance.new_zealand.npb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-nz-npb-late"

        with patch.object(mod, "_npb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_npb_compliance("entity-comp-002")

        assert result is False

    def test_individuals_not_notified_returns_false(self):
        """Breach with serious harm likely but individuals not notified triggers violation."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-comp-individuals",
            notification_date=now,
            entity_id="entity-comp-003",
            status="pc_notified",
            serious_harm_likely=True,
            affected_individuals_notified=False,
        )
        register_npb_breach(breach)

        import runtime.compliance.new_zealand.npb_module as mod

        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-nz-npb-individuals"

        with patch.object(mod, "_npb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                result = check_npb_compliance("entity-comp-003")

        assert result is False
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.violation_type == "NZ_NPB_AFFECTED_INDIVIDUALS_NOT_NOTIFIED"


class TestNPBControlViolationWriter:
    """Tests for ControlViolationWriter wiring in NPB module."""

    def test_emit_violation_no_writer(self):
        """_emit_npb_violation is no-op when no writer configured."""
        _emit_npb_violation(
            entity_id="entity-npb-cv-001",
            violation_type="NZ_NPB_NOTIFICATION_MISSING",
            detected_at="2026-04-27T00:00:00Z",
        )

    def test_emit_violation_with_writer(self):
        """_emit_npb_violation writes violation when writer is configured."""
        mock_writer = MagicMock()
        mock_writer.write.return_value = "event-cv-nz-npb-002"

        import runtime.compliance.new_zealand.npb_module as mod
        with patch.object(mod, "_npb_control_writer", mock_writer):
            with patch.object(mod, "_CONTROL_VIOLATION_AVAILABLE", True):
                _emit_npb_violation(
                    entity_id="entity-npb-cv-002",
                    violation_type="NZ_NPB_NOTIFICATION_LATE",
                    detected_at="2026-04-27T12:00:00Z",
                )

        mock_writer.write.assert_called_once()
        call_kwargs = mock_writer.write.call_args.kwargs
        record = call_kwargs["violation"]
        assert record.control_id == "UCL-040c"
        assert record.violation_type == "NZ_NPB_NOTIFICATION_LATE"
        assert record.actor_id == "entity-npb-cv-002"

    def test_configure_control_writer(self):
        """configure_npb_control_writer sets the module-level writer."""
        mock_writer = MagicMock()
        configure_npb_control_writer(mock_writer)
        import runtime.compliance.new_zealand.npb_module as mod
        assert mod._npb_control_writer is mock_writer


class TestNPBEventEmission:
    """Tests for event emission to ImmutableEventLog."""

    def test_emit_registration_no_log_returns_empty(self):
        """_emit_npb_registration_event returns empty string when no log."""
        now = datetime.now(timezone.utc).isoformat()
        breach = _make_breach(
            notification_id="nz-npb-event-001",
            notification_date=now,
        )

        with patch("runtime.compliance.new_zealand.npb_module._get_event_log", return_value=None):
            result = _emit_npb_registration_event(breach)

        assert result == ""


class TestNPBAssessmentEngine:
    """Tests for NPBAssessmentEngine class."""

    def test_engine_register_and_query(self):
        """Engine can register and query breaches."""
        now = datetime.now(timezone.utc).isoformat()
        engine = NPBAssessmentEngine()
        breach = _make_breach(
            notification_id="nz-npb-engine-001",
            notification_date=now,
        )
        engine.register_breach(breach)
        retrieved = engine.query_breach("nz-npb-engine-001")
        assert retrieved is not None
        assert retrieved.notification_id == "nz-npb-engine-001"

    def test_engine_query_nonexistent(self):
        """Engine returns None for nonexistent breach."""
        engine = NPBAssessmentEngine()
        result = engine.query_breach("nonexistent")
        assert result is None


class TestNPBFailureTypes:
    """Tests for NEW_ZEALAND_FAILURE_TYPES includes NPB types."""

    def test_failure_types_include_npb(self):
        """NEW_ZEALAND_FAILURE_TYPES includes NPB failure types."""
        assert "NZ_NPB_NOTIFICATION_MISSING" in NEW_ZEALAND_FAILURE_TYPES
        assert "NZ_NPB_NOTIFICATION_LATE" in NEW_ZEALAND_FAILURE_TYPES
        assert "NZ_NPB_AFFECTED_INDIVIDUALS_NOT_NOTIFIED" in NEW_ZEALAND_FAILURE_TYPES
        assert "NZ_NPB_BREACH_NOT_REGISTERED" in NEW_ZEALAND_FAILURE_TYPES
