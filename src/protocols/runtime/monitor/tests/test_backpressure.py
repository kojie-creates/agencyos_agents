"""Backpressure policy + saturation tracking tests (WQ-UNI-3411)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.protocols.runtime.monitor import (
    AssuranceStatus,
    BackpressureConfig,
    BackpressurePolicy,
    MonitorRegistry,
    MonitorTarget,
    SaturationEvent,
    VerificationResult,
)


def _result(monitor_id="m1", target=MonitorTarget.monitor, status=AssuranceStatus.saturated):
    return VerificationResult(
        monitor_id=monitor_id,
        target=target,
        status=status,
        observed_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# BackpressureConfig
# ---------------------------------------------------------------------------


class TestBackpressureConfig:
    def test_default_policy(self):
        cfg = BackpressureConfig()
        assert cfg.policy_for("any") is BackpressurePolicy.degrade

    def test_per_monitor_override(self):
        cfg = BackpressureConfig(
            default=BackpressurePolicy.drop,
            per_monitor={"m1": BackpressurePolicy.page},
        )
        assert cfg.policy_for("m1") is BackpressurePolicy.page
        assert cfg.policy_for("m2") is BackpressurePolicy.drop


# ---------------------------------------------------------------------------
# Saturation event recording
# ---------------------------------------------------------------------------


class TestSaturationEvent:
    def test_event_recorded_on_saturated_status(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        events = reg.saturation_events
        assert len(events) == 1
        assert events[0].monitor_id == "m1"
        assert events[0].policy is BackpressurePolicy.drop
        assert events[0].sequence == 1

    def test_no_event_on_non_saturated_status(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        assert reg.saturation_events == []

    def test_no_event_on_failed_status(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(
            _result(status=AssuranceStatus.failed), verifier="bob"
        )
        assert reg.saturation_events == []

    def test_consecutive_saturations_increment_sequence(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.queue),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        reg.record_verification(_result(), verifier="bob")
        reg.record_verification(_result(), verifier="bob")
        events = reg.saturation_events
        assert len(events) == 3
        assert [e.sequence for e in events] == [1, 2, 3]

    def test_sequence_resets_after_recovery(self):
        """Non-saturated verification resets the saturation sequence."""
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.queue),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")  # seq=1
        reg.record_verification(_result(), verifier="bob")  # seq=2
        # Recovery: non-saturated verification
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        # Saturate again — sequence restarts
        reg.record_verification(_result(), verifier="bob")
        events = reg.saturation_events
        assert events[-1].sequence == 1

    def test_saturation_sequence_accessor(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        assert reg.saturation_sequence("m1") == 0
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_sequence("m1") == 1
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_sequence("m1") == 2
        # Recovery
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        assert reg.saturation_sequence("m1") == 0


# ---------------------------------------------------------------------------
# Per-monitor policy resolution
# ---------------------------------------------------------------------------


class TestPolicyResolution:
    def test_per_monitor_policy_used(self):
        cfg = BackpressureConfig(
            default=BackpressurePolicy.degrade,
            per_monitor={"m1": BackpressurePolicy.page},
        )
        reg = MonitorRegistry(backpressure=cfg)
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result("m1"), verifier="bob")
        assert reg.saturation_events[0].policy is BackpressurePolicy.page

    def test_different_monitors_different_policies(self):
        cfg = BackpressureConfig(
            default=BackpressurePolicy.degrade,
            per_monitor={
                "fast": BackpressurePolicy.drop,
                "critical": BackpressurePolicy.page,
            },
        )
        reg = MonitorRegistry(backpressure=cfg)
        reg.register(monitor_id="fast", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="critical", target=MonitorTarget.claim_gate, owner="bob")
        reg.record_verification(_result("fast"), verifier="carol")
        reg.record_verification(
            _result("critical", target=MonitorTarget.claim_gate), verifier="carol"
        )
        assert reg.saturation_events[0].policy is BackpressurePolicy.drop
        assert reg.saturation_events[1].policy is BackpressurePolicy.page

    def test_no_backpressure_config_still_records_events(self):
        """Events recorded even without backpressure config (auditor visibility)."""
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        assert len(reg.saturation_events) == 1
        assert reg.saturation_events[0].policy is BackpressurePolicy.degrade


# ---------------------------------------------------------------------------
# Drop counter
# ---------------------------------------------------------------------------


class TestDropCounter:
    def test_drop_policy_increments_counter(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_drop_count("m1") == 2

    def test_non_drop_policy_does_not_increment(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.page),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_drop_count("m1") == 0

    def test_drop_counter_zero_for_unknown_monitor(self):
        reg = MonitorRegistry()
        assert reg.saturation_drop_count("nonexistent") == 0


# ---------------------------------------------------------------------------
# Auditor export includes saturation
# ---------------------------------------------------------------------------


class TestAuditorExportSaturation:
    def test_export_includes_saturation_when_no_events(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        export = reg.auditor_export()
        assert "saturation" in export
        assert export["saturation"]["total_events"] == 0
        assert export["saturation"]["drop_counts"] == {}
        assert export["saturation"]["active_sequences"] == {}

    def test_export_includes_saturation_summary(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(
                default=BackpressurePolicy.drop,
                per_monitor={"m2": BackpressurePolicy.queue},
            ),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m2", target=MonitorTarget.claim_gate, owner="bob")
        reg.record_verification(_result("m1"), verifier="carol")
        reg.record_verification(_result("m1"), verifier="carol")
        reg.record_verification(
            _result("m2", target=MonitorTarget.claim_gate), verifier="carol"
        )
        export = reg.auditor_export()
        sat = export["saturation"]
        assert sat["total_events"] == 3
        assert sat["drop_counts"] == {"m1": 2}
        assert sat["active_sequences"] == {"m1": 2, "m2": 1}

    def test_export_active_sequences_excludes_recovered(self):
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        export = reg.auditor_export()
        assert export["saturation"]["active_sequences"] == {}


# ---------------------------------------------------------------------------
# Event immutability
# ---------------------------------------------------------------------------


class TestSaturationEventImmutable:
    def test_event_is_frozen(self):
        event = SaturationEvent(
            monitor_id="m1",
            target="monitor",
            policy=BackpressurePolicy.drop,
            occurred_at="2026-01-01T00:00:00+00:00",
            sequence=1,
        )
        with pytest.raises(Exception):
            event.sequence = 2  # type: ignore[misc]


# ---------------------------------------------------------------------------
# State transitions
# ---------------------------------------------------------------------------


class TestStateTransitions:
    """Normal → Saturated → Recovery → Saturated cycle."""

    def test_full_transition_cycle(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")

        # Normal → first verification is current
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        assert reg.saturation_events == []
        assert reg.saturation_sequence("m1") == 0

        # Normal → Saturated
        reg.record_verification(_result(), verifier="bob")
        assert len(reg.saturation_events) == 1
        assert reg.saturation_sequence("m1") == 1

        # Saturated → Saturated (consecutive)
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_sequence("m1") == 2

        # Saturated → Recovery (current)
        reg.record_verification(
            _result(status=AssuranceStatus.current), verifier="bob"
        )
        assert reg.saturation_sequence("m1") == 0

        # Recovery → Saturated (new cycle)
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_sequence("m1") == 1
        assert reg.saturation_events[-1].sequence == 1

    def test_transition_via_stale(self):
        """Stale status also counts as recovery (non-saturated)."""
        reg = MonitorRegistry()
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.record_verification(_result(), verifier="bob")
        assert reg.saturation_sequence("m1") == 1
        reg.record_verification(
            _result(status=AssuranceStatus.stale), verifier="bob"
        )
        assert reg.saturation_sequence("m1") == 0


# ---------------------------------------------------------------------------
# Multiple monitors
# ---------------------------------------------------------------------------


class TestMultipleMonitors:
    def test_saturation_tracks_per_monitor_independently(self):
        reg = MonitorRegistry(
            backpressure=BackpressureConfig(default=BackpressurePolicy.drop),
        )
        reg.register(monitor_id="m1", target=MonitorTarget.monitor, owner="alice")
        reg.register(monitor_id="m2", target=MonitorTarget.claim_gate, owner="bob")
        reg.record_verification(_result("m1"), verifier="carol")
        reg.record_verification(_result("m1"), verifier="carol")
        reg.record_verification(
            _result("m2", target=MonitorTarget.claim_gate), verifier="carol"
        )
        assert reg.saturation_sequence("m1") == 2
        assert reg.saturation_sequence("m2") == 1
        # m1 recovers, m2 stays saturated
        reg.record_verification(
            _result("m1", status=AssuranceStatus.current), verifier="carol"
        )
        assert reg.saturation_sequence("m1") == 0
        assert reg.saturation_sequence("m2") == 1
