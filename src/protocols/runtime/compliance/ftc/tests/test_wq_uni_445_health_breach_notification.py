"""
WQ-UNI-445 — Tests for HealthBreachNotificationEngine.

Coverage:
  - Small breach (<500) unnotified → compliant (below FTC threshold)
  - Large breach (>=500) unnotified → violation
  - Notified breach with no notification_date → violation
  - Notified breach with notification_date → compliant
  - Writer called on violation
  - Writer=None works without error
"""

from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.ftc.health_breach_notification import (
    ComplianceResult,
    HealthBreachNotificationEngine,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _engine(writer=None) -> HealthBreachNotificationEngine:
    return HealthBreachNotificationEngine(control_writer=writer)


# ---------------------------------------------------------------------------
# Below threshold — compliant without notification
# ---------------------------------------------------------------------------

def test_small_breach_unnotified_is_compliant():
    result = _engine().evaluate_breach(
        breach_id="b-001",
        affected_count=499,
        notified=False,
    )
    assert result.compliant is True
    assert result.reason == ""


def test_zero_affected_unnotified_is_compliant():
    result = _engine().evaluate_breach(
        breach_id="b-002",
        affected_count=0,
        notified=False,
    )
    assert result.compliant is True


# ---------------------------------------------------------------------------
# At or above threshold — violation when unnotified
# ---------------------------------------------------------------------------

def test_exactly_500_unnotified_is_violation():
    result = _engine().evaluate_breach(
        breach_id="b-003",
        affected_count=500,
        notified=False,
    )
    assert result.compliant is False
    assert "500+" in result.reason
    assert "FTC" in result.reason


def test_large_breach_unnotified_is_violation():
    result = _engine().evaluate_breach(
        breach_id="b-004",
        affected_count=50_000,
        notified=False,
    )
    assert result.compliant is False
    assert "500+" in result.reason


# ---------------------------------------------------------------------------
# Notified without date — violation
# ---------------------------------------------------------------------------

def test_notified_without_date_is_violation():
    result = _engine().evaluate_breach(
        breach_id="b-005",
        affected_count=1_200,
        notified=True,
        notification_date=None,
    )
    assert result.compliant is False
    assert "notification_date" in result.reason


def test_small_breach_notified_without_date_is_violation():
    result = _engine().evaluate_breach(
        breach_id="b-006",
        affected_count=10,
        notified=True,
        notification_date=None,
    )
    assert result.compliant is False
    assert "notification_date" in result.reason


# ---------------------------------------------------------------------------
# Notified with date — compliant
# ---------------------------------------------------------------------------

def test_notified_with_date_is_compliant():
    result = _engine().evaluate_breach(
        breach_id="b-007",
        affected_count=2_500,
        notified=True,
        notification_date="2026-04-01T00:00:00+00:00",
    )
    assert result.compliant is True
    assert result.reason == ""


def test_small_breach_notified_with_date_is_compliant():
    result = _engine().evaluate_breach(
        breach_id="b-008",
        affected_count=50,
        notified=True,
        notification_date="2026-04-01",
    )
    assert result.compliant is True


# ---------------------------------------------------------------------------
# Writer integration
# ---------------------------------------------------------------------------

def test_writer_called_on_large_breach_violation():
    writer = MagicMock()
    _engine(writer=writer).evaluate_breach(
        breach_id="b-009",
        affected_count=600,
        notified=False,
    )
    writer.write.assert_called_once()


def test_writer_called_on_missing_date_violation():
    writer = MagicMock()
    _engine(writer=writer).evaluate_breach(
        breach_id="b-010",
        affected_count=100,
        notified=True,
        notification_date=None,
    )
    writer.write.assert_called_once()


def test_writer_not_called_on_compliant():
    writer = MagicMock()
    _engine(writer=writer).evaluate_breach(
        breach_id="b-011",
        affected_count=200,
        notified=False,
    )
    writer.write.assert_not_called()


def test_writer_none_does_not_raise_on_violation():
    result = _engine(writer=None).evaluate_breach(
        breach_id="b-012",
        affected_count=1_000,
        notified=False,
    )
    assert result.compliant is False
