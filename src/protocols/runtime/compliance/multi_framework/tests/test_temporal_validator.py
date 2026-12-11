"""
Tests for TemporalValidator — WQ-UNI-008
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.protocols.runtime.compliance.multi_framework.temporal_validator import TemporalValidator
from src.protocols.runtime.compliance.multi_framework.framework_bridge import NormalizedControl


def _make_control(
    framework: str = "ucl",
    control_id: str = "UCL-001",
    required_state: str = "compliant",
    valid_from: str = "2020-01-01T00:00:00+00:00",
    valid_until: str = "2099-12-31T00:00:00+00:00",
    status: str = "ok",
) -> NormalizedControl:
    return NormalizedControl(
        control_id=control_id,
        framework=framework,
        required_state=required_state,
        raw_state=required_state,
        valid_from=valid_from,
        valid_until=valid_until,
        status=status,
    )


def _make_control_missing_from(framework: str = "ucl") -> NormalizedControl:
    return NormalizedControl(
        control_id="UCL-001",
        framework=framework,
        required_state="compliant",
        raw_state="compliant",
        valid_from="",  # Missing
        valid_until="2099-12-31T00:00:00+00:00",
        status="ok",
    )


def _make_control_missing_until(framework: str = "ucl") -> NormalizedControl:
    return NormalizedControl(
        control_id="UCL-001",
        framework=framework,
        required_state="compliant",
        raw_state="compliant",
        valid_from="2020-01-01T00:00:00+00:00",
        valid_until=None,  # Unbounded
        status="ok",
    )


class TestValidTemporalBoundsPasses:
    """test_valid_temporal_bounds_passes"""

    def test_valid_temporal_bounds_passes(self):
        """
        A control with valid_from in the past and valid_until in the future
        must pass temporal validation (is_valid=True).
        """
        control = _make_control(
            valid_from="2020-01-01T00:00:00+00:00",
            valid_until="2099-12-31T00:00:00+00:00",
        )
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is True
        assert reason != ""

    def test_valid_today_passes(self):
        """A control evaluated exactly within its window passes."""
        now = datetime.now(timezone.utc)
        past = (now - timedelta(days=30)).isoformat()
        future = (now + timedelta(days=30)).isoformat()
        control = _make_control(valid_from=past, valid_until=future)
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is True

    def test_custom_evaluated_at_within_window_passes(self):
        """Using a custom evaluated_at within bounds must pass."""
        control = _make_control(
            valid_from="2020-01-01T00:00:00+00:00",
            valid_until="2025-12-31T00:00:00+00:00",
        )
        evaluated_at = datetime(2023, 6, 1, tzinfo=timezone.utc)
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control, evaluated_at=evaluated_at)

        assert is_valid is True


class TestMissingStartTimeRejected:
    """test_missing_start_time_rejected"""

    def test_missing_start_time_rejected(self):
        """
        A control with an empty valid_from must be rejected as unverifiable.
        No temporal validity can be established without a start time.
        """
        control = _make_control_missing_from()
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is False
        assert "valid_from" in reason.lower() or "missing" in reason.lower() or "unverifiable" in reason.lower()

    def test_none_valid_from_rejected(self):
        """A None valid_from must also be rejected."""
        control = NormalizedControl(
            control_id="UCL-001",
            framework="ucl",
            required_state="compliant",
            raw_state="compliant",
            valid_from=None,
            valid_until="2099-12-31T00:00:00+00:00",
            status="ok",
        )
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is False


class TestExpiredValidityWindowRejected:
    """test_expired_validity_window_rejected"""

    def test_expired_validity_window_rejected(self):
        """
        A control whose valid_until is in the past must be rejected as stale/unverifiable.
        """
        control = _make_control(
            valid_from="2000-01-01T00:00:00+00:00",
            valid_until="2001-01-01T00:00:00+00:00",  # Past.
        )
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is False
        assert "expired" in reason.lower() or "stale" in reason.lower() or "unverifiable" in reason.lower()

    def test_missing_valid_until_rejected(self):
        """
        A control with no valid_until (unbounded) must be rejected.
        Open-ended verdicts are unverifiable by design.
        """
        control = _make_control_missing_until()
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is False
        assert "unbounded" in reason.lower() or "valid_until" in reason.lower() or "unverifiable" in reason.lower()

    def test_not_yet_valid_rejected(self):
        """
        A control with valid_from in the future must be rejected.
        """
        future_from = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
        control = _make_control(
            valid_from=future_from,
            valid_until="2099-12-31T00:00:00+00:00",
        )
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control)

        assert is_valid is False

    def test_custom_evaluated_at_outside_window_rejected(self):
        """Using a custom evaluated_at outside the validity window must reject."""
        control = _make_control(
            valid_from="2020-01-01T00:00:00+00:00",
            valid_until="2021-12-31T00:00:00+00:00",
        )
        # Evaluate in 2023 — past the window.
        evaluated_at = datetime(2023, 6, 1, tzinfo=timezone.utc)
        validator = TemporalValidator()
        is_valid, reason = validator.validate(control, evaluated_at=evaluated_at)

        assert is_valid is False
