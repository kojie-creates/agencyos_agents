"""Tests for MOCK-JW-010 deployment event types in ImmutableEventLog."""
from __future__ import annotations

from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog, EventType


class TestDeploymentEventTypes:
    """Verify MOCK-JW-010 deployment events are registered and categorized correctly."""

    def test_deploy_started_is_system_event(self):
        assert EventType.deploy_started.value == "deploy_started"
        assert EventType.category(EventType.deploy_started.value) == "system_event"

    def test_deploy_health_check_is_system_event(self):
        assert EventType.deploy_health_check.value == "deploy_health_check"
        assert EventType.category(EventType.deploy_health_check.value) == "system_event"

    def test_deploy_promoted_is_system_event(self):
        assert EventType.deploy_promoted.value == "deploy_promoted"
        assert EventType.category(EventType.deploy_promoted.value) == "system_event"

    def test_deploy_rolled_back_is_system_event(self):
        assert EventType.deploy_rolled_back.value == "deploy_rolled_back"
        assert EventType.category(EventType.deploy_rolled_back.value) == "system_event"

    def test_all_four_deploy_event_types_in_enum(self):
        assert hasattr(EventType, "deploy_started")
        assert hasattr(EventType, "deploy_health_check")
        assert hasattr(EventType, "deploy_promoted")
        assert hasattr(EventType, "deploy_rolled_back")

    def test_deploy_events_not_in_decision_or_action_or_override(self):
        for evt in ("deploy_started", "deploy_health_check", "deploy_promoted", "deploy_rolled_back"):
            cat = EventType.category(evt)
            assert cat == "system_event", f"{evt} expected system_event, got {cat}"

    def test_deploy_event_round_trip(self, tmp_path):
        """Write deployment events, read them back, verify content."""
        log = ImmutableEventLog(log_path=str(tmp_path / "test_deploy.jsonl"))

        trace_id = "deploy-2026-05-19-001"
        ai_system_id = "obexgate-dashboard"

        log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=0,
            event_type=EventType.deploy_started,
            payload={
                "version": "2.0.0",
                "image_tag": "registry.fly.io/obexgate:v2",
                "machine_id": "m-abc123",
                "deployed_by": "test-operator",
                "previous_version": "1.0.0",
            },
            ai_system_id=ai_system_id,
            region="US",
            jurisdiction="NIST",
        )

        log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=1,
            event_type=EventType.deploy_health_check,
            payload={
                "stage": "smoke",
                "signal_id": "HS-001",
                "passed": True,
                "latency_ms": 45,
            },
            ai_system_id=ai_system_id,
            region="US",
            jurisdiction="NIST",
        )

        log.append_event(
            trace_id=trace_id,
            turn_number=0,
            sequence=2,
            event_type=EventType.deploy_promoted,
            payload={
                "version": "2.0.0",
                "image_tag": "registry.fly.io/obexgate:v2",
                "machine_id": "m-abc123",
                "health_signals_passed": ["HS-001", "HS-002", "HS-003"],
            },
            ai_system_id=ai_system_id,
            region="US",
            jurisdiction="NIST",
        )

        events = log.get_events(trace_id=trace_id)
        deploy_events = [e for e in events if e.event_type in (
            "deploy_started", "deploy_health_check", "deploy_promoted"
        )]
        assert len(deploy_events) == 3

        assert deploy_events[0].event_type == "deploy_started"
        assert deploy_events[0].payload["version"] == "2.0.0"
        assert deploy_events[0].payload["previous_version"] == "1.0.0"

        assert deploy_events[1].event_type == "deploy_health_check"
        assert deploy_events[1].payload["signal_id"] == "HS-001"
        assert deploy_events[1].payload["passed"] is True

        assert deploy_events[2].event_type == "deploy_promoted"
        assert "HS-001" in deploy_events[2].payload["health_signals_passed"]

    def test_deploy_rolled_back_full_cycle(self, tmp_path):
        """Full deploy -> rollback cycle recorded correctly."""
        log = ImmutableEventLog(log_path=str(tmp_path / "test_rollback.jsonl"))

        trace_id = "deploy-2026-05-19-002"
        ai_system_id = "obexgate-dashboard"

        log.append_event(
            trace_id=trace_id, turn_number=0, sequence=0,
            event_type=EventType.deploy_started,
            payload={"version": "2.0.0", "previous_version": "1.0.0"},
            ai_system_id=ai_system_id, region="US", jurisdiction="NIST",
        )
        log.append_event(
            trace_id=trace_id, turn_number=0, sequence=1,
            event_type=EventType.deploy_health_check,
            payload={"stage": "smoke", "signal_id": "HS-001", "passed": False, "error": "connection refused"},
            ai_system_id=ai_system_id, region="US", jurisdiction="NIST",
        )
        log.append_event(
            trace_id=trace_id, turn_number=0, sequence=2,
            event_type=EventType.deploy_rolled_back,
            payload={
                "from_version": "2.0.0",
                "to_version": "1.0.0",
                "trigger_id": "RT-001",
                "reason": "HS-001 failed: connection refused",
            },
            ai_system_id=ai_system_id, region="US", jurisdiction="NIST",
        )
        log.append_event(
            trace_id=trace_id, turn_number=0, sequence=3,
            event_type=EventType.deploy_health_check,
            payload={"stage": "smoke", "signal_id": "HS-001", "passed": True},
            ai_system_id=ai_system_id, region="US", jurisdiction="NIST",
        )
        log.append_event(
            trace_id=trace_id, turn_number=0, sequence=4,
            event_type=EventType.deploy_promoted,
            payload={"version": "1.0.0", "restored_from_rollback": True},
            ai_system_id=ai_system_id, region="US", jurisdiction="NIST",
        )

        events = log.get_events(trace_id=trace_id)
        event_types = [e.event_type for e in events]
        assert event_types == [
            "deploy_started",
            "deploy_health_check",
            "deploy_rolled_back",
            "deploy_health_check",
            "deploy_promoted",
        ]

        rollback = events[2]
        assert rollback.payload["from_version"] == "2.0.0"
        assert rollback.payload["to_version"] == "1.0.0"
        assert rollback.payload["trigger_id"] == "RT-001"

        assert events[4].payload["restored_from_rollback"] is True
