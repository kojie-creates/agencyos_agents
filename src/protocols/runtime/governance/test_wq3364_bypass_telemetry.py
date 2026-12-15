"""
WQ-UNI-3364 tests: Governance Friction and Bypass Telemetry.
"""

import pytest
from datetime import datetime, timezone, timedelta
from src.protocols.runtime.governance.bypass_telemetry import (
    FrictionSignalType,
    SignalSeverity,
    BypassTelemetryStore,
    BypassEvent,
    FrictionPatternSummary,
)


class TestFrictionSignalType:
    def test_enum_values(self):
        assert FrictionSignalType.REPEATED_OVERRIDE.value == "repeated_override"
        assert FrictionSignalType.ROUTE_AROUND.value == "route_around"
        assert FrictionSignalType.COSMETIC_GREEN.value == "cosmetic_green"

    def test_all_signals_defined(self):
        expected = {
            "repeated_override", "stale_approval", "unclear_authority",
            "abandoned_review", "warning_fatigue", "routine_exception",
            "convenience_override", "route_around", "cosmetic_green",
            "governance_suppression",
        }
        actual = {s.value for s in FrictionSignalType}
        assert actual == expected


class TestBypassTelemetryStore:
    def test_record_event(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        event = store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1",
            control_id="ctl-auth-001",
            details="3rd override of access control today",
            source="override_service",
            now_fn=lambda: now,
        )

        assert event.signal_type == "repeated_override"
        assert event.actor_id == "user-1"
        assert event.control_id == "ctl-auth-001"
        assert event.source == "override_service"

    def test_get_events_by_type(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", control_id="ctl-1", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.WARNING_FATIGUE.value,
            severity=SignalSeverity.INFO.value,
            actor_id="user-2", control_id="ctl-2", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.CRITICAL.value,
            actor_id="user-1", control_id="ctl-1", now_fn=lambda: now,
        )

        override_events = store.get_events_by_type(FrictionSignalType.REPEATED_OVERRIDE.value)
        assert len(override_events) == 2

    def test_get_events_by_actor(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.ROUTE_AROUND.value,
            severity=SignalSeverity.CRITICAL.value,
            actor_id="user-2", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.CONVENIENCE_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", now_fn=lambda: now,
        )

        user1_events = store.get_events_by_actor("user-1")
        assert len(user1_events) == 2

    def test_get_critical_events(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_event(
            signal_type=FrictionSignalType.ROUTE_AROUND.value,
            severity=SignalSeverity.CRITICAL.value,
            actor_id="user-1", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", now_fn=lambda: now,
        )

        critical = store.get_critical_events()
        assert len(critical) == 1
        assert critical[0].signal_type == FrictionSignalType.ROUTE_AROUND.value

    def test_analyze_patterns_repeated_override_detected(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        # 6 repeated overrides for same control (threshold is 5)
        for i in range(6):
            store.record_event(
                signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
                severity=SignalSeverity.WARNING.value,
                actor_id="user-1",
                control_id="ctl-auth-001",
                now_fn=lambda: now,
            )

        patterns = store.analyze_patterns(
            now_fn=lambda: now,
            override_threshold=5,
        )
        assert len(patterns) >= 1
        repeated = [p for p in patterns if p.signal_type == FrictionSignalType.REPEATED_OVERRIDE.value]
        assert len(repeated) == 1
        assert repeated[0].event_count == 6

    def test_analyze_patterns_no_false_positive(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        # Only 2 overrides — below threshold of 5
        for i in range(2):
            store.record_event(
                signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
                severity=SignalSeverity.WARNING.value,
                actor_id="user-1",
                control_id="ctl-auth-001",
                now_fn=lambda: now,
            )

        patterns = store.analyze_patterns(
            now_fn=lambda: now,
            override_threshold=5,
        )
        repeated = [p for p in patterns if p.signal_type == FrictionSignalType.REPEATED_OVERRIDE.value]
        assert len(repeated) == 0

    def test_analyze_patterns_warning_fatigue(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        # 10 warning fatigue events (threshold is 10)
        for i in range(10):
            store.record_event(
                signal_type=FrictionSignalType.WARNING_FATIGUE.value,
                severity=SignalSeverity.INFO.value,
                actor_id="user-1",
                control_id="ctl-mon-001",
                now_fn=lambda: now,
            )

        patterns = store.analyze_patterns(
            now_fn=lambda: now,
            warning_threshold=10,
        )
        fatigue = [p for p in patterns if p.signal_type == FrictionSignalType.WARNING_FATIGUE.value]
        assert len(fatigue) == 1
        assert fatigue[0].event_count == 10

    def test_analyze_patterns_convenience_override(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        # 5 convenience overrides by same actor (threshold is 3)
        for i in range(5):
            store.record_event(
                signal_type=FrictionSignalType.CONVENIENCE_OVERRIDE.value,
                severity=SignalSeverity.WARNING.value,
                actor_id="user-1",
                control_id="ctl-auth-001",
                now_fn=lambda: now,
            )

        patterns = store.analyze_patterns(
            now_fn=lambda: now,
            convenience_threshold=3,
        )
        conv = [p for p in patterns if p.signal_type == FrictionSignalType.CONVENIENCE_OVERRIDE.value]
        assert len(conv) == 1

    def test_old_events_excluded_from_window(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        two_days_ago = now - timedelta(hours=48)

        # Old event — should be outside 24h window
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1",
            control_id="ctl-auth-001",
            now_fn=lambda: two_days_ago,
        )

        # Recent event — within 24h window
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1",
            control_id="ctl-auth-001",
            now_fn=lambda: now,
        )

        # All 5 threshold: only 1 recent event, no pattern
        patterns = store.analyze_patterns(
            now_fn=lambda: now,
            override_threshold=5,
        )
        repeated = [p for p in patterns if p.signal_type == FrictionSignalType.REPEATED_OVERRIDE.value]
        assert len(repeated) == 0

    def test_get_event_count(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        assert store.get_event_count() == 0
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", now_fn=lambda: now,
        )
        assert store.get_event_count() == 1

    def test_get_events_by_control(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)

        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", control_id="ctl-1", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-2", control_id="ctl-1", now_fn=lambda: now,
        )
        store.record_event(
            signal_type=FrictionSignalType.REPEATED_OVERRIDE.value,
            severity=SignalSeverity.WARNING.value,
            actor_id="user-1", control_id="ctl-2", now_fn=lambda: now,
        )

        ctl1 = store.get_events_by_control("ctl-1")
        assert len(ctl1) == 2

    def test_bypass_event_to_dict(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        ev = store.record_event(
            signal_type=FrictionSignalType.ROUTE_AROUND.value,
            severity=SignalSeverity.CRITICAL.value,
            actor_id="a", control_id="c", decision_id="d",
            details="x", source="s", evidence_id="e",
            now_fn=lambda: now,
        )
        d = ev.to_dict()
        assert d["signal_type"] == "route_around"
        assert d["severity"] == "critical"
        assert d["actor_id"] == "a"
        assert d["control_id"] == "c"
        assert d["decision_id"] == "d"
        assert d["source"] == "s"
        assert d["evidence_id"] == "e"

    def test_pattern_summary_to_dict(self):
        from src.protocols.runtime.governance.bypass_telemetry import FrictionPatternSummary
        p = FrictionPatternSummary(
            signal_type="x", event_count=3, distinct_actors=1,
            distinct_controls=1, first_event_at="t0", last_event_at="t1",
            severity="warning",
        )
        d = p.to_dict()
        assert d["event_count"] == 3
        assert d["severity"] == "warning"

    def test_routine_exception_pattern(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        for i in range(4):
            store.record_event(
                signal_type=FrictionSignalType.ROUTINE_EXCEPTION.value,
                severity=SignalSeverity.INFO.value,
                actor_id=f"user-{i}", control_id="ctl-X",
                now_fn=lambda: now,
            )
        patterns = store.analyze_patterns(
            exception_threshold=3, now_fn=lambda: now,
        )
        signal_types = [p.signal_type for p in patterns]
        assert FrictionSignalType.ROUTINE_EXCEPTION.value in signal_types

    def test_events_in_window_bad_timestamp(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        # Inject event with malformed timestamp via record_event with bad now_fn
        from src.protocols.runtime.governance.bypass_telemetry import BypassEvent
        with store._lock:
            store._events.append(BypassEvent(
                event_id="bad", signal_type="x", severity="info",
                detected_at="not-a-timestamp",
            ))
        events = store._events_in_window("", now_fn=lambda: now)
        assert all(e.event_id != "bad" for e in events)

    def test_list_all_events(self):
        store = BypassTelemetryStore()
        now = datetime(2026, 5, 11, 12, 0, 0, tzinfo=timezone.utc)
        assert store.list_all_events() == []
        store.record_event(
            signal_type=FrictionSignalType.ROUTE_AROUND.value,
            severity=SignalSeverity.CRITICAL.value,
            now_fn=lambda: now,
        )
        all_events = store.list_all_events()
        assert len(all_events) == 1
