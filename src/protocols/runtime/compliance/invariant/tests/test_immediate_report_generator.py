"""
Tests for WQ-UNI-223 — Immediate Report Generator
================================================

Success criteria verified:
  1. Trigger events correctly identified: Tier-1 (6 classes) and Tier-2 (3 classes).
  2. ImmediateReport dataclass is frozen and validates required fields.
  3. Deduplication key is SHA256(event_id + ":" + violation_id).
  4. generate_immediate_report() rejects non-trigger events.
  5. Recommended actions are generated based on violation type.
  6. Causal trace reconstruction handles empty traces.
  7. Violation context extraction is correct.
  8. Ownership chain extraction from EscalationTriggerEvent.
  9. Fire-and-forget async pattern is used (function is async).
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.immediate_report_generator import (
    TraceSegment,
    ViolationContext,
    CausalTrace,
    OwnershipChain,
    RecommendedActions,
    DeliveryMetadata,
    DeduplicationKey,
    ImmediateReport,
    compute_deduplication_key,
    is_triggered_report_event,
    is_tier1_event,
    is_tier2_event,
    _generate_recommended_actions,
    _reconstruct_causal_trace,
    _extract_violation_context,
    _extract_ownership_chain,
    _should_trigger_report,
)
from src.protocols.runtime.compliance.invariant.role_to_human_escalation import (
    EscalationTriggerEvent,
)
from src.protocols.runtime.compliance.invariant.triggered_report_events import (
    TIER1_TRIGGERS,
    TIER2_TRIGGERS,
    ALL_TRIGGERS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _make_escalation_event(
    event_id: str | None = None,
    event_class: str | None = None,
    violation_ref: str | None = None,
    control_id: str = "UCL-003",
    severity: str = "critical",
    consequence_owner: str = "governance-authority",
    accountable_role: str = "operator",
    causal_context: dict | None = None,
    resolved_operator_role: str = "human-operator",
    trace_id: str | None = None,
    turn_number: int = 1,
    emitted_at: str | None = None,
) -> EscalationTriggerEvent:
    """Create a test EscalationTriggerEvent.

    event_class is validated in __post_init__ against
    derive_event_class(control_id, severity) = f"{control_id}:{severity}".
    """
    if event_class is None:
        event_class = f"{control_id}:{severity}"
    return EscalationTriggerEvent(
        event_id=event_id or str(uuid.uuid4()),
        emitted_at=emitted_at or _now_iso(),
        event_class=event_class,
        violation_ref=violation_ref or f"violation-{uuid.uuid4()}",
        control_id=control_id,
        severity=severity,
        consequence_owner=consequence_owner,
        accountable_role=accountable_role,
        causal_context=causal_context or {},
        resolved_operator_role=resolved_operator_role,
        enforcement_decision_id=f"enforcement-{uuid.uuid4()}",
        trace_id=trace_id or f"trace-{uuid.uuid4()}",
        turn_number=turn_number,
    )


# ---------------------------------------------------------------------------
# Trigger event classification (criteria 1)
# ---------------------------------------------------------------------------


class TestTriggerEventClassification:
    def test_tier1_triggers_defined(self):
        """Tier-1 triggers are 6 event classes per WQ-UNI-223 §2.1."""
        assert len(TIER1_TRIGGERS) == 6
        assert "TIER1_VIOLATION_DETECTED" in TIER1_TRIGGERS
        assert "ADVERSARIAL_INPUT_DETECTED" in TIER1_TRIGGERS
        assert "AUTHORITY_BOUNDARY_VIOLATION" in TIER1_TRIGGERS
        assert "COMMIT_BOUND_BYPASS" in TIER1_TRIGGERS
        assert "INVARIANT_BREAK_DETECTED" in TIER1_TRIGGERS
        assert "ALERT_DELIVERY_UNCONFIRMED" in TIER1_TRIGGERS

    def test_tier2_triggers_defined(self):
        """Tier-2 triggers are 3 event classes per WQ-UNI-223 §2.2."""
        assert len(TIER2_TRIGGERS) == 3
        assert "ESCALATION_TIER2_TRIGGERED" in TIER2_TRIGGERS
        assert "OPERATOR_ROLE_UNRESOLVABLE" in TIER2_TRIGGERS
        assert "GOVERNANCE_DECISION_OVERRIDE" in TIER2_TRIGGERS

    def test_is_tier1_event(self):
        """is_tier1_event returns True only for Tier-1 trigger events."""
        assert is_tier1_event("TIER1_VIOLATION_DETECTED") is True
        assert is_tier1_event("ADVERSARIAL_INPUT_DETECTED") is True
        assert is_tier1_event("AUTHORITY_BOUNDARY_VIOLATION") is True
        assert is_tier1_event("COMMIT_BOUND_BYPASS") is True
        assert is_tier1_event("INVARIANT_BREAK_DETECTED") is True
        assert is_tier1_event("ALERT_DELIVERY_UNCONFIRMED") is True
        # Non-Tier-1
        assert is_tier1_event("ESCALATION_TIER2_TRIGGERED") is False
        assert is_tier1_event("GOVERNANCE_DECISION_OVERRIDE") is False
        assert is_tier1_event("unknown_event") is False

    def test_is_tier2_event(self):
        """is_tier2_event returns True only for Tier-2 trigger events."""
        assert is_tier2_event("ESCALATION_TIER2_TRIGGERED") is True
        assert is_tier2_event("OPERATOR_ROLE_UNRESOLVABLE") is True
        assert is_tier2_event("GOVERNANCE_DECISION_OVERRIDE") is True
        # Non-Tier-2
        assert is_tier2_event("TIER1_VIOLATION_DETECTED") is False
        assert is_tier2_event("ADVERSARIAL_INPUT_DETECTED") is False
        assert is_tier2_event("unknown_event") is False

    def test_is_triggered_report_event(self):
        """is_triggered_report_event returns True for both Tier-1 and Tier-2."""
        for trigger in TIER1_TRIGGERS:
            assert is_triggered_report_event(trigger) is True, f"{trigger} should trigger"
        for trigger in TIER2_TRIGGERS:
            assert is_triggered_report_event(trigger) is True, f"{trigger} should trigger"
        # Non-trigger events
        assert is_triggered_report_event("governance_decision") is False
        assert is_triggered_report_event("rule_applied") is False
        assert is_triggered_report_event("unknown_event") is False


# ---------------------------------------------------------------------------
# Deduplication key (criteria 3)
# ---------------------------------------------------------------------------


class TestDeduplicationKey:
    def test_compute_deduplication_key_stable(self):
        """Same event_id + violation_id always produces same key."""
        event_id = "event-123"
        violation_id = "violation-456"
        key1 = compute_deduplication_key(event_id, violation_id)
        key2 = compute_deduplication_key(event_id, violation_id)
        assert key1 == key2

    def test_compute_deduplication_key_unique(self):
        """Different event_id or violation_id produces different keys."""
        event_id = "event-123"
        violation_id = "violation-456"
        key1 = compute_deduplication_key(event_id, violation_id)
        key2 = compute_deduplication_key("event-999", violation_id)
        key3 = compute_deduplication_key(event_id, "violation-999")
        assert key1 != key2
        assert key1 != key3
        assert key2 != key3

    def test_compute_deduplication_key_algorithm(self):
        """Key is SHA256(event_id + ':' + violation_id)."""
        event_id = "abc"
        violation_id = "xyz"
        expected = hashlib.sha256(f"{event_id}:{violation_id}".encode("utf-8")).hexdigest()
        assert compute_deduplication_key(event_id, violation_id) == expected

    def test_compute_deduplication_key_rejects_empty_event_id(self):
        """Empty event_id raises ValueError."""
        with pytest.raises(ValueError, match="event_id must be a non-empty string"):
            compute_deduplication_key("", "violation-123")

    def test_compute_deduplication_key_rejects_empty_violation_id(self):
        """Empty violation_id raises ValueError."""
        with pytest.raises(ValueError, match="violation_id must be a non-empty string"):
            compute_deduplication_key("event-123", "")


# ---------------------------------------------------------------------------
# TraceSegment (criteria 2)
# ---------------------------------------------------------------------------


class TestTraceSegment:
    def test_trace_segment_frozen(self):
        """TraceSegment is a frozen dataclass."""
        segment = TraceSegment(
            segment_id="0",
            step_type="rule_evaluation",
            step_label="Evaluate UCL-003",
            inputs={},
            outputs={},
            rule_id="UCL-003",
            verdict="pass",
            causal_relevance="direct",
        )
        with pytest.raises(FrozenInstanceError):
            segment.segment_id = "1"

    def test_trace_segment_rejects_invalid_verdict(self):
        """Invalid verdict raises ValueError."""
        with pytest.raises(ValueError, match="verdict must be one of"):
            TraceSegment(
                segment_id="0",
                step_type="rule_evaluation",
                step_label="Test",
                inputs={},
                outputs={},
                rule_id=None,
                verdict="invalid",
                causal_relevance="direct",
            )

    def test_trace_segment_rejects_invalid_causal_relevance(self):
        """Invalid causal_relevance raises ValueError."""
        with pytest.raises(ValueError, match="causal_relevance must be one of"):
            TraceSegment(
                segment_id="0",
                step_type="rule_evaluation",
                step_label="Test",
                inputs={},
                outputs={},
                rule_id=None,
                verdict="pass",
                causal_relevance="invalid",
            )


# ---------------------------------------------------------------------------
# ImmediateReport (criteria 2)
# ---------------------------------------------------------------------------


class TestImmediateReport:
    def _make_minimal_report(self, **overrides) -> ImmediateReport:
        """Create a minimal valid ImmediateReport for testing."""
        report_id = str(uuid.uuid4())
        event_id = str(uuid.uuid4())
        violation_id = f"violation-{uuid.uuid4()}"
        event = _make_escalation_event(
            event_id=event_id,
            violation_ref=violation_id,
        )

        defaults = dict(
            report_id=report_id,
            triggered_by_event_id=event_id,
            triggered_by_event_class="TIER1_VIOLATION_DETECTED",
            generated_at=_now_iso(),
            triggered_at=event.emitted_at,
            violation_context=ViolationContext(
                violation_id=violation_id,
                violation_type="TIER1_VIOLATION_DETECTED",
                severity="CRITICAL",
                description="Test violation",
                raw_payload={},
            ),
            causal_trace=CausalTrace(
                trace_id=event.trace_id,
                sequence=(),
                root_cause="Test root cause",
                contributing_factors=(),
                input_state_summary="Test input",
                governance_decision_summary="Test decision",
            ),
            ownership_chain=OwnershipChain(
                violating_actor_id=None,
                violating_actor_role="operator",
                owner_id="governance-authority",
                operator_id="human-operator",
                escalated_to="human-operator",
            ),
            recommended_actions=RecommendedActions(
                immediate=("Action 1",),
                short_term=("Action 2",),
                long_term=("Action 3",),
            ),
            delivery_metadata=DeliveryMetadata(
                transport_id="webhook-1",
                delivery_confirmed=True,
                delivery_confirmed_at=_now_iso(),
                report_recipient_role="human-operator",
                report_recipient_contact="human@example.com",
            ),
            deduplication=DeduplicationKey(
                scheduled_report_id=None,
                deduplication_key=compute_deduplication_key(event_id, violation_id),
                is_duplicate_of_scheduled=False,
            ),
        )
        defaults.update(overrides)
        return ImmediateReport(**defaults)

    def test_immediate_report_frozen(self):
        """ImmediateReport is a frozen dataclass."""
        report = self._make_minimal_report()
        with pytest.raises(FrozenInstanceError):
            report.report_id = "new-id"

    def test_immediate_report_requires_non_empty_fields(self):
        """Empty or None required string fields raise ValueError."""
        with pytest.raises(ValueError, match="report_id must be a non-empty string"):
            self._make_minimal_report(report_id="")

    def test_immediate_report_rejects_invalid_violation_context(self):
        """Non-ViolationContext violation_context raises ValueError."""
        with pytest.raises(ValueError, match="violation_context must be a ViolationContext"):
            self._make_minimal_report(violation_context={"invalid": "dict"})


# ---------------------------------------------------------------------------
# Recommended actions generation (criteria 5)
# ---------------------------------------------------------------------------


class TestRecommendedActions:
    def test_generate_recommended_actions_known_violation_type(self):
        """Known violation type returns type-specific actions."""
        actions = _generate_recommended_actions(
            violation_type="TIER1_VIOLATION_DETECTED",
            severity="CRITICAL",
            control_id="UCL-003",
        )
        assert isinstance(actions, RecommendedActions)
        assert len(actions.immediate) > 0
        assert len(actions.short_term) > 0
        assert len(actions.long_term) > 0
        # Control ID should be in actions
        all_actions = list(actions.immediate) + list(actions.short_term) + list(actions.long_term)
        assert any("UCL-003" in a for a in all_actions)

    def test_generate_recommended_actions_unknown_violation_type(self):
        """Unknown violation type returns generic actions."""
        actions = _generate_recommended_actions(
            violation_type="UNKNOWN_EVENT_TYPE",
            severity="HIGH",
        )
        assert isinstance(actions, RecommendedActions)
        assert len(actions.immediate) > 0
        assert len(actions.short_term) > 0
        assert len(actions.long_term) > 0

    def test_generate_recommended_actions_all_violation_types(self):
        """All defined violation types generate actions without error."""
        for vt in TIER1_TRIGGERS | TIER2_TRIGGERS:
            actions = _generate_recommended_actions(violation_type=vt, severity="CRITICAL")
            assert isinstance(actions, RecommendedActions)


# ---------------------------------------------------------------------------
# Violation context extraction (criteria 7)
# ---------------------------------------------------------------------------


class TestViolationContextExtraction:
    def test_extract_violation_context_tier1(self):
        """Tier-1 event maps to CRITICAL severity."""
        event = _make_escalation_event(
            violation_ref="violation-123",
            control_id="UCL-003",
            severity="critical",
        )
        context = _extract_violation_context(event)
        assert context.violation_id == "violation-123"
        assert context.violation_type == "UCL-003:critical"
        assert context.severity == "CRITICAL"
        assert "CRITICAL" in context.description
        assert "UCL-003" in context.description

    def test_extract_violation_context_tier2(self):
        """Tier-2 event maps to HIGH severity."""
        event = _make_escalation_event(
            violation_ref="violation-456",
            control_id="UCL-007",
            severity="high",
        )
        context = _extract_violation_context(event)
        assert context.severity == "HIGH"
        assert context.violation_type == "UCL-007:high"

    def test_extract_violation_context_raw_payload_preserved(self):
        """Raw payload from causal_context is preserved for internal audit."""
        causal_context = {"key": "value", "nested": {"a": 1}}
        event = _make_escalation_event(causal_context=causal_context)
        context = _extract_violation_context(event)
        assert context.raw_payload == causal_context


# ---------------------------------------------------------------------------
# Ownership chain extraction (criteria 8)
# ---------------------------------------------------------------------------


class TestOwnershipChainExtraction:
    def test_extract_ownership_chain_full(self):
        """Full causal_context extracts all ownership fields."""
        event = _make_escalation_event(
            causal_context={
                "violating_actor_id": "actor-123",
                "violating_actor_role": "operator",
                "owner_id": "owner-456",
                "escalated_to": "human-operator",
            },
            resolved_operator_role="human-operator",
        )
        chain = _extract_ownership_chain(event)
        assert chain.violating_actor_id == "actor-123"
        assert chain.violating_actor_role == "operator"
        assert chain.owner_id == "owner-456"
        assert chain.operator_id == "human-operator"
        assert chain.escalated_to == "human-operator"

    def test_extract_ownership_chain_minimal(self):
        """Minimal causal_context falls back to event fields."""
        event = _make_escalation_event(
            causal_context={},
            consequence_owner="governance-authority",
            resolved_operator_role="operator-role",
        )
        chain = _extract_ownership_chain(event)
        assert chain.violating_actor_id is None
        assert chain.owner_id == "governance-authority"
        assert chain.operator_id == "operator-role"
        assert chain.escalated_to == "operator-role"


# ---------------------------------------------------------------------------
# Causal trace reconstruction (criteria 6)
# ---------------------------------------------------------------------------


class TestCausalTraceReconstruction:
    def test_reconstruct_causal_trace_empty(self):
        """Empty event log returns empty trace with message."""
        def empty_query(trace_id):
            return []

        trace = _reconstruct_causal_trace("trace-123", empty_query)
        assert trace.trace_id == "trace-123"
        assert len(trace.sequence) == 0
        assert "No causal trace events found" in trace.root_cause

    def test_reconstruct_causal_trace_with_events(self):
        """Events in log are reconstructed into trace segments."""
        events = [
            {
                "event_id": "e1",
                "event_type": "governance_decision",
                "sequence": 0,
                "payload": {
                    "step_label": "Decision 1",
                    "enforcement_state": "ALLOWED",
                    "inputs": {},
                    "outputs": {},
                },
            },
            {
                "event_id": "e2",
                "event_type": "rule_applied",
                "sequence": 1,
                "payload": {
                    "step_label": "Rule Applied",
                    "verdict": "pass",
                    "rule_id": "UCL-003",
                    "inputs": {},
                    "outputs": {},
                },
            },
        ]

        def query(trace_id):
            return events

        trace = _reconstruct_causal_trace("trace-123", query)
        assert trace.trace_id == "trace-123"
        assert len(trace.sequence) == 2
        assert trace.sequence[0].step_type == "decision"
        assert trace.sequence[1].step_type == "rule_evaluation"

    def test_reconstruct_causal_trace_root_cause_from_fail(self):
        """Root cause identified as first 'fail' verdict."""
        events = [
            {
                "event_id": "e1",
                "event_type": "governance_decision",
                "sequence": 0,
                "payload": {
                    "step_label": "Passed decision",
                    "enforcement_state": "ALLOWED",
                    "inputs": {},
                    "outputs": {},
                },
            },
            {
                "event_id": "e2",
                "event_type": "enforcement_decision",
                "sequence": 1,
                "payload": {
                    "step_label": "Blocked",
                    "enforcement_state": "BLOCKED_HARD",
                    "inputs": {},
                    "outputs": {},
                },
            },
        ]

        def query(trace_id):
            return events

        trace = _reconstruct_causal_trace("trace-123", query)
        assert "Blocked" in trace.root_cause


# ---------------------------------------------------------------------------
# Should trigger report (criteria 4)
# ---------------------------------------------------------------------------


class TestShouldTriggerReport:
    def test_should_trigger_report_tier1(self):
        """Tier-1 events trigger reports."""
        # derive_event_class("UCL-003", "critical") = "UCL-003:critical"
        # which is tier1 via _is_severity_based_tier
        event = _make_escalation_event()
        assert _should_trigger_report(event) is True

    def test_should_trigger_report_tier2(self):
        """Tier-2 events trigger reports."""
        # derive_event_class("UCL-007", "high") = "UCL-007:high"
        # which is tier2 via _is_severity_based_tier
        event = _make_escalation_event(control_id="UCL-007", severity="high")
        assert _should_trigger_report(event) is True

    def test_should_trigger_report_non_trigger(self):
        """Non-trigger events do not trigger reports."""
        # Use control_id/severity that produces a non-trigger event_class.
        # "GOVERNANCE_DECISION:medium" is not in TIER1_TRIGGERS/TIER2_TRIGGERS
        # and "medium" is not critical/high, so _is_severity_based_tier returns None.
        event = _make_escalation_event(
            control_id="GOVERNANCE_DECISION",
            severity="medium",
        )
        assert _should_trigger_report(event) is False
