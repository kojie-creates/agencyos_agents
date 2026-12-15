"""
Tests for WQ-UNI-138 — Human Escalation Trigger Engine.

Validates all success criteria and admissibility constraints defined in the ticket.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.onboarding.escalation_trigger import (
    EscalationSeverity,
    EscalationTrigger,
    HumanEscalationEngine,
)


# ---------------------------------------------------------------------------
# EscalationSeverity Tests
# ---------------------------------------------------------------------------

class TestEscalationSeverity:
    """Tests for EscalationSeverity enum."""

    def test_severity_values(self):
        """Verify severity enum values."""
        assert EscalationSeverity.LOW.value == "low"
        assert EscalationSeverity.MEDIUM.value == "medium"
        assert EscalationSeverity.HIGH.value == "high"
        assert EscalationSeverity.CRITICAL.value == "critical"

    def test_severity_ordering_less_than(self):
        """Verify severity ordering with < operator."""
        assert EscalationSeverity.LOW < EscalationSeverity.MEDIUM
        assert EscalationSeverity.MEDIUM < EscalationSeverity.HIGH
        assert EscalationSeverity.HIGH < EscalationSeverity.CRITICAL
        assert EscalationSeverity.LOW < EscalationSeverity.HIGH
        assert EscalationSeverity.LOW < EscalationSeverity.CRITICAL
        assert EscalationSeverity.MEDIUM < EscalationSeverity.CRITICAL

    def test_severity_ordering_greater_than(self):
        """Verify severity ordering with > operator."""
        assert EscalationSeverity.CRITICAL > EscalationSeverity.HIGH
        assert EscalationSeverity.HIGH > EscalationSeverity.MEDIUM
        assert EscalationSeverity.MEDIUM > EscalationSeverity.LOW
        assert EscalationSeverity.HIGH > EscalationSeverity.LOW
        assert EscalationSeverity.CRITICAL > EscalationSeverity.LOW
        assert EscalationSeverity.CRITICAL > EscalationSeverity.MEDIUM

    def test_severity_ordering_equal(self):
        """Verify severity ordering with == operator."""
        assert EscalationSeverity.LOW == EscalationSeverity.LOW
        assert EscalationSeverity.MEDIUM == EscalationSeverity.MEDIUM
        assert EscalationSeverity.HIGH == EscalationSeverity.HIGH
        assert EscalationSeverity.CRITICAL == EscalationSeverity.CRITICAL

    def test_severity_ordering_less_than_or_equal(self):
        """Verify severity ordering with <= operator."""
        assert EscalationSeverity.LOW <= EscalationSeverity.LOW
        assert EscalationSeverity.LOW <= EscalationSeverity.MEDIUM
        assert EscalationSeverity.MEDIUM <= EscalationSeverity.HIGH
        assert EscalationSeverity.HIGH <= EscalationSeverity.CRITICAL

    def test_severity_ordering_greater_than_or_equal(self):
        """Verify severity ordering with >= operator."""
        assert EscalationSeverity.CRITICAL >= EscalationSeverity.CRITICAL
        assert EscalationSeverity.CRITICAL >= EscalationSeverity.HIGH
        assert EscalationSeverity.HIGH >= EscalationSeverity.MEDIUM
        assert EscalationSeverity.MEDIUM >= EscalationSeverity.LOW


# ---------------------------------------------------------------------------
# EscalationTrigger Tests
# ---------------------------------------------------------------------------

class TestEscalationTrigger:
    """Tests for EscalationTrigger dataclass."""

    def test_trigger_creation(self):
        """Verify EscalationTrigger can be created."""
        trigger = EscalationTrigger(
            trigger_id="test-001",
            reason="Test escalation reason",
            threshold_breached="rule-001",
            severity=EscalationSeverity.HIGH,
            triggered_at="2026-04-14T10:00:00Z",
            assigned_to="user-123",
        )
        assert trigger.trigger_id == "test-001"
        assert trigger.reason == "Test escalation reason"
        assert trigger.threshold_breached == "rule-001"
        assert trigger.severity == EscalationSeverity.HIGH
        assert trigger.triggered_at == "2026-04-14T10:00:00Z"
        assert trigger.assigned_to == "user-123"

    def test_trigger_creation_no_assignment(self):
        """Verify EscalationTrigger with no assigned_to."""
        trigger = EscalationTrigger(
            trigger_id="test-002",
            reason="Unassigned escalation",
            threshold_breached="rule-002",
            severity=EscalationSeverity.MEDIUM,
            triggered_at="2026-04-14T11:00:00Z",
            assigned_to=None,
        )
        assert trigger.assigned_to is None

    def test_trigger_frozen(self):
        """Verify EscalationTrigger is frozen (immutable)."""
        trigger = EscalationTrigger(
            trigger_id="test-003",
            reason="Frozen test",
            threshold_breached="rule-003",
            severity=EscalationSeverity.LOW,
            triggered_at="2026-04-14T12:00:00Z",
            assigned_to=None,
        )
        with pytest.raises(AttributeError):
            trigger.trigger_id = "modified"  # type: ignore

    def test_trigger_to_dict(self):
        """Verify to_dict method."""
        trigger = EscalationTrigger(
            trigger_id="test-004",
            reason="Dict conversion test",
            threshold_breached="rule-004",
            severity=EscalationSeverity.CRITICAL,
            triggered_at="2026-04-14T13:00:00Z",
            assigned_to="team-alpha",
        )
        result = trigger.to_dict()
        assert result["trigger_id"] == "test-004"
        assert result["reason"] == "Dict conversion test"
        assert result["threshold_breached"] == "rule-004"
        assert result["severity"] == "critical"
        assert result["triggered_at"] == "2026-04-14T13:00:00Z"
        assert result["assigned_to"] == "team-alpha"


# ---------------------------------------------------------------------------
# HumanEscalationEngine Tests
# ---------------------------------------------------------------------------

class TestHumanEscalationEngine:
    """Tests for HumanEscalationEngine class."""

    def test_engine_initialization(self):
        """Verify engine initializes with empty rules."""
        engine = HumanEscalationEngine()
        assert engine.get_registered_rules() == {}

    # -----------------------------------------------------------------------
    # Rule Registration Tests
    # -----------------------------------------------------------------------

    def test_register_rule(self):
        """Verify rule registration."""
        engine = HumanEscalationEngine()
        rule_id = engine.register_rule(
            condition_fn=lambda ctx: ctx.get("value", 0) > 100,
            reason="Value exceeded threshold",
            severity=EscalationSeverity.MEDIUM,
        )
        rules = engine.get_registered_rules()
        assert rule_id in rules
        assert rules[rule_id]["reason"] == "Value exceeded threshold"
        assert rules[rule_id]["severity"] == "medium"

    def test_register_rule_with_custom_id(self):
        """Verify rule registration with custom rule_id."""
        engine = HumanEscalationEngine()
        rule_id = engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Custom ID rule",
            severity=EscalationSeverity.HIGH,
            rule_id="custom-rule-001",
        )
        assert rule_id == "custom-rule-001"
        assert "custom-rule-001" in engine.get_registered_rules()

    def test_register_rule_duplicate_id_raises(self):
        """Verify duplicate rule_id raises ValueError."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="First rule",
            severity=EscalationSeverity.LOW,
            rule_id="duplicate-rule",
        )
        with pytest.raises(ValueError, match="already registered"):
            engine.register_rule(
                condition_fn=lambda ctx: False,
                reason="Second rule",
                severity=EscalationSeverity.HIGH,
                rule_id="duplicate-rule",
            )

    def test_unregister_rule(self):
        """Verify rule unregistration."""
        engine = HumanEscalationEngine()
        rule_id = engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="To be removed",
            severity=EscalationSeverity.LOW,
        )
        assert rule_id in engine.get_registered_rules()
        result = engine.unregister_rule(rule_id)
        assert result is True
        assert rule_id not in engine.get_registered_rules()

    def test_unregister_nonexistent_rule(self):
        """Verify unregistering non-existent rule returns False."""
        engine = HumanEscalationEngine()
        result = engine.unregister_rule("nonexistent-rule")
        assert result is False

    def test_clear_rules(self):
        """Verify clear_rules removes all rules."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Rule 1",
            severity=EscalationSeverity.LOW,
        )
        engine.register_rule(
            condition_fn=lambda ctx: False,
            reason="Rule 2",
            severity=EscalationSeverity.HIGH,
        )
        assert len(engine.get_registered_rules()) == 2
        engine.clear_rules()
        assert len(engine.get_registered_rules()) == 0

    # -----------------------------------------------------------------------
    # Context Evaluation Tests
    # -----------------------------------------------------------------------

    def test_evaluate_returns_none_when_no_rules(self):
        """Verify evaluate returns None when no rules registered."""
        engine = HumanEscalationEngine()
        result = engine.evaluate({"key": "value"})
        assert result is None

    def test_evaluate_returns_none_when_no_rules_match(self):
        """Verify evaluate returns None when no rules match context."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("value", 0) > 100,
            reason="High value threshold",
            severity=EscalationSeverity.HIGH,
        )
        result = engine.evaluate({"value": 50})
        assert result is None

    def test_evaluate_returns_trigger_when_rule_matches(self):
        """Verify evaluate returns EscalationTrigger when rule matches."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("value", 0) > 100,
            reason="Value exceeded 100",
            severity=EscalationSeverity.HIGH,
        )
        result = engine.evaluate({"value": 150})
        assert result is not None
        assert isinstance(result, EscalationTrigger)
        assert result.reason == "Value exceeded 100"
        assert result.severity == EscalationSeverity.HIGH
        assert result.threshold_breached is not None

    def test_evaluate_first_match_wins(self):
        """Verify evaluate returns first matching rule (registration order)."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="First rule",
            severity=EscalationSeverity.LOW,
            rule_id="rule-first",
        )
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Second rule",
            severity=EscalationSeverity.CRITICAL,
            rule_id="rule-second",
        )
        result = engine.evaluate({})
        assert result is not None
        assert result.reason == "First rule"
        assert result.severity == EscalationSeverity.LOW

    def test_evaluate_with_assigned_to(self):
        """Verify evaluate passes assigned_to to trigger."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Assigned rule",
            severity=EscalationSeverity.MEDIUM,
        )
        result = engine.evaluate({}, assigned_to="user-456")
        assert result is not None
        assert result.assigned_to == "user-456"

    def test_evaluate_triggered_at_is_iso8601_utc(self):
        """Verify triggered_at is ISO8601 UTC format."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Time format test",
            severity=EscalationSeverity.LOW,
        )
        result = engine.evaluate({})
        assert result is not None
        # Should be parseable as ISO8601
        dt = datetime.fromisoformat(result.triggered_at.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_evaluate_deterministic(self):
        """Verify same context produces same result (determinism)."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("flag", False),
            reason="Deterministic rule",
            severity=EscalationSeverity.MEDIUM,
            rule_id="det-rule",
        )
        # Multiple evaluations with same context
        result1 = engine.evaluate({"flag": True})
        result2 = engine.evaluate({"flag": True})
        result3 = engine.evaluate({"flag": False})

        assert result1 is not None
        assert result2 is not None
        assert result3 is None

        # Same context should trigger same rule
        assert result1.threshold_breached == result2.threshold_breached
        assert result1.reason == result2.reason
        assert result1.severity == result2.severity

    def test_evaluate_handles_exception_in_condition_fn(self):
        """Verify evaluation continues when condition_fn raises."""
        engine = HumanEscalationEngine()

        def bad_fn(ctx):
            raise RuntimeError("Intentional error")

        def good_fn(ctx):
            return True

        engine.register_rule(
            condition_fn=bad_fn,
            reason="Bad rule",
            severity=EscalationSeverity.CRITICAL,
            rule_id="bad-rule",
        )
        engine.register_rule(
            condition_fn=good_fn,
            reason="Good rule",
            severity=EscalationSeverity.LOW,
            rule_id="good-rule",
        )

        result = engine.evaluate({})
        assert result is not None
        assert result.reason == "Good rule"

    # -----------------------------------------------------------------------
    # Evaluate All Tests
    # -----------------------------------------------------------------------

    def test_evaluate_all_returns_empty_when_no_matches(self):
        """Verify evaluate_all returns empty list when no rules match."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("value", 0) > 100,
            reason="High threshold",
            severity=EscalationSeverity.HIGH,
        )
        result = engine.evaluate_all({"value": 50})
        assert result == []

    def test_evaluate_all_returns_all_matching_triggers(self):
        """Verify evaluate_all returns all matching triggers."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Rule 1",
            severity=EscalationSeverity.LOW,
            rule_id="rule-1",
        )
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Rule 2",
            severity=EscalationSeverity.MEDIUM,
            rule_id="rule-2",
        )
        engine.register_rule(
            condition_fn=lambda ctx: False,
            reason="Rule 3",
            severity=EscalationSeverity.HIGH,
            rule_id="rule-3",
        )
        result = engine.evaluate_all({})
        assert len(result) == 2
        reasons = {r.reason for r in result}
        assert reasons == {"Rule 1", "Rule 2"}

    def test_evaluate_all_with_assigned_to(self):
        """Verify evaluate_all passes assigned_to to all triggers."""
        engine = HumanEscalationEngine()
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Rule 1",
            severity=EscalationSeverity.LOW,
        )
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Rule 2",
            severity=EscalationSeverity.HIGH,
        )
        result = engine.evaluate_all({}, assigned_to="team-beta")
        assert len(result) == 2
        for trigger in result:
            assert trigger.assigned_to == "team-beta"

    # -----------------------------------------------------------------------
    # Integration Tests
    # -----------------------------------------------------------------------

    def test_full_workflow(self):
        """Test complete workflow: register, evaluate, trigger."""
        engine = HumanEscalationEngine()

        # Register rules with different severities
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("error_count", 0) > 10,
            reason="High error count detected",
            severity=EscalationSeverity.HIGH,
            rule_id="error-count",
        )
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("latency_ms", 0) > 5000,
            reason="High latency detected",
            severity=EscalationSeverity.MEDIUM,
            rule_id="latency",
        )
        engine.register_rule(
            condition_fn=lambda ctx: ctx.get("system_down", False),
            reason="System is down",
            severity=EscalationSeverity.CRITICAL,
            rule_id="system-down",
        )

        # Test no escalation needed
        result = engine.evaluate({"error_count": 5, "latency_ms": 100})
        assert result is None

        # Test high severity trigger
        result = engine.evaluate({"error_count": 15, "latency_ms": 100})
        assert result is not None
        assert result.severity == EscalationSeverity.HIGH
        assert result.reason == "High error count detected"

        # Test medium severity trigger (when high doesn't match)
        result = engine.evaluate({"error_count": 5, "latency_ms": 6000})
        assert result is not None
        assert result.severity == EscalationSeverity.MEDIUM
        assert result.reason == "High latency detected"

        # Test critical severity trigger (first in order)
        engine.register_rule(
            condition_fn=lambda ctx: True,
            reason="Catch-all rule",
            severity=EscalationSeverity.LOW,
            rule_id="catch-all",
        )
        result = engine.evaluate({"error_count": 5, "latency_ms": 100})
        assert result is not None
        assert result.severity == EscalationSeverity.LOW
        assert result.reason == "Catch-all rule"
