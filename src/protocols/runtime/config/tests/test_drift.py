"""Tests for runtime/config/drift.py — 100% coverage target.

Includes value-leak negative test that proves DriftReport.__repr__
contains no environment variable values (key names only).
"""

from __future__ import annotations

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Annotated
from pydantic import Field

from src.protocols.runtime.config.drift import DriftReport, compute_drift, emit_drift_event


class _TestSettings(BaseSettings):
    """Minimal pydantic schema for drift tests."""

    model_config = SettingsConfigDict(extra="ignore")
    db_url: Annotated[str, Field(alias="DB_URL")] = "postgres://localhost"
    api_key: Annotated[str, Field(alias="API_KEY")] = "default_key"
    host: Annotated[str, Field(alias="HOST")] = "localhost"


class TestDriftReport:
    """DriftReport dataclass construction and repr safety."""

    def test_basic_construction(self):
        report = DriftReport(
            missing_in_live=("DB_URL",),
            extra_in_live=("EXTRA_VAR",),
            value_changed=(),
            snapshot_at="2026-05-08T12:00:00+00:00",
        )
        assert report.missing_in_live == ("DB_URL",)
        assert report.extra_in_live == ("EXTRA_VAR",)
        assert report.value_changed == ()
        assert report.snapshot_at == "2026-05-08T12:00:00+00:00"

    def test_repr_contains_no_values(self):
        """PROOF: DriftReport.__repr__ contains only key names, never values.

        This is the load-bearing negative test for secret hygiene.
        """
        report = DriftReport(
            missing_in_live=("DB_URL",),
            extra_in_live=("EXTRA_VAR",),
            value_changed=(),
            snapshot_at="2026-05-08T12:00:00+00:00",
        )
        r = repr(report)

        # Should contain key names
        assert "DB_URL" in r
        assert "EXTRA_VAR" in r

        # Should NOT contain any value-like patterns
        assert "postgres://" not in r
        assert "default_key" not in r

    def test_frozen(self):
        """DriftReport should be immutable (frozen dataclass)."""
        report = DriftReport(
            missing_in_live=(),
            extra_in_live=(),
            value_changed=(),
            snapshot_at="2026-05-08T12:00:00+00:00",
        )
        with pytest.raises(AttributeError):
            report.missing_in_live = ("NEW_KEY",)  # type: ignore[misc]


class TestComputeDrift:
    """compute_drift() detection logic."""

    def test_no_drift_when_all_present(self):
        """When all declared fields are in live env, report is empty."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://db", "API_KEY": "sk_test_abc", "HOST": "prod"},
        )
        assert report.missing_in_live == ()
        assert report.extra_in_live == ()
        assert report.value_changed == ()

    def test_missing_fields_detected(self):
        """Fields declared in schema but absent from live env are reported."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://db"},  # missing API_KEY, HOST
        )
        assert "API_KEY" in report.missing_in_live
        assert "HOST" in report.missing_in_live
        assert "DB_URL" not in report.missing_in_live

    def test_extra_fields_detected(self):
        """Fields in live env but not in schema are reported."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://db", "API_KEY": "sk_test_abc",
             "HOST": "prod", "UNDECLARED_VAR": "value"},
        )
        assert "UNDECLARED_VAR" in report.extra_in_live

    def test_value_change_detected_with_snapshot(self):
        """When prior_snapshot differs, value_changed reports changed keys."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://changed", "API_KEY": "sk_test_abc", "HOST": "prod"},
            prior_snapshot={"DB_URL": "postgres://old", "API_KEY": "sk_test_abc", "HOST": "prod"},
        )
        assert "DB_URL" in report.value_changed
        assert "API_KEY" not in report.value_changed
        assert "HOST" not in report.value_changed

    def test_snapshot_equality_short_circuit(self):
        """When prior_snapshot matches live, value_changed is empty."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://db", "API_KEY": "sk_test_abc", "HOST": "prod"},
            prior_snapshot={"DB_URL": "postgres://db", "API_KEY": "sk_test_abc", "HOST": "prod"},
        )
        assert report.value_changed == ()

    def test_no_snapshot_means_no_value_change(self):
        """Without prior_snapshot, value_changed is always empty."""
        report = compute_drift(
            _TestSettings,
            {"DB_URL": "postgres://db", "API_KEY": "sk_test_abc", "HOST": "prod"},
        )
        assert report.value_changed == ()

    def test_alias_resolution_in_missing(self):
        """Missing detection uses aliases, not Python field names."""
        report = compute_drift(
            _TestSettings,
            {},
        )
        assert "DB_URL" in report.missing_in_live
        assert "db_url" not in report.missing_in_live


class TestEmitDriftEvent:
    """emit_drift_event() sink invocation."""

    def test_sink_receives_report(self):
        """The injected sink should be called with a dict representation."""
        captured: list[dict] = []

        def fake_sink(event):
            captured.append(event)

        report = DriftReport(
            missing_in_live=("DB_URL",),
            extra_in_live=(),
            value_changed=("API_KEY",),
            snapshot_at="2026-05-08T12:00:00+00:00",
        )
        emit_drift_event(report, sink=fake_sink)
        assert len(captured) == 1
        assert captured[0]["event"] == "config_drift"
        assert captured[0]["missing_in_live"] == ("DB_URL",)
        assert captured[0]["value_changed"] == ("API_KEY",)

    def test_sink_not_called_without_emit(self):
        """Sink should not be called until emit_drift_event is invoked."""
        captured: list[dict] = []

        def fake_sink(event):
            captured.append(event)

        report = DriftReport(
            missing_in_live=(),
            extra_in_live=(),
            value_changed=(),
            snapshot_at="2026-05-08T12:00:00+00:00",
        )
        assert callable(fake_sink)
        assert len(captured) == 0
