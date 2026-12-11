"""
test_wq275_incident.py — QA Tester pass for WQ-275.

Validates governance incident classification and escalation implemented in
runtime/incident/.

Success criteria covered:
  - Every violation is classified (known and unknown rule_ids)
  - Unrecognised violations are never silently downgraded (fallback is high/require_approval)
  - Escalation path is enforced and auditable
  - Severity levels low/medium/high/critical all reachable
  - Escalation actions notify/block/require_approval all exercised
  - Incident lifecycle is logged (write_opened, write_resolved)
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.incident.classifier import ClassificationRule, IncidentClassifier
from src.protocols.runtime.incident.escalator import (
    IncidentApprovalRequiredError,
    IncidentBlockedError,
    IncidentEscalator,
    Notifier,
)
from src.protocols.runtime.incident.log_writer import IncidentLogWriter
from src.protocols.runtime.incident.schema import (
    EscalationAction,
    IncidentRecord,
    IncidentSeverity,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_record(
    severity: IncidentSeverity = IncidentSeverity.high,
    action: EscalationAction = EscalationAction.require_approval,
    resolved: bool = False,
) -> IncidentRecord:
    return IncidentRecord(
        incident_id="inc-001",
        rule_id="rule:test",
        decision_id="dec-001",
        severity=severity,
        escalation_action=action,
        detail="Test violation.",
        created_at=datetime.now(timezone.utc),
        resolved_at=datetime.now(timezone.utc) if resolved else None,
        resolution_note="Resolved." if resolved else None,
    )


def _make_classifier(extra_rules: dict | None = None) -> IncidentClassifier:
    rules = {
        "rule:low-risk": ClassificationRule(
            severity=IncidentSeverity.low,
            escalation_action=EscalationAction.notify,
        ),
        "rule:medium-risk": ClassificationRule(
            severity=IncidentSeverity.medium,
            escalation_action=EscalationAction.notify,
        ),
        "rule:high-risk": ClassificationRule(
            severity=IncidentSeverity.high,
            escalation_action=EscalationAction.require_approval,
        ),
        "rule:critical": ClassificationRule(
            severity=IncidentSeverity.critical,
            escalation_action=EscalationAction.block,
        ),
    }
    if extra_rules:
        rules.update(extra_rules)
    return IncidentClassifier(rules=rules)


# ---------------------------------------------------------------------------
# IncidentClassifier — severity mapping
# ---------------------------------------------------------------------------

def test_classifier_low_severity():
    classifier = _make_classifier()
    record = classifier.classify("rule:low-risk", {"decision_id": "d1", "detail": "minor"})
    assert record.severity == IncidentSeverity.low
    assert record.escalation_action == EscalationAction.notify


def test_classifier_medium_severity():
    classifier = _make_classifier()
    record = classifier.classify("rule:medium-risk", {"decision_id": "d2", "detail": "medium"})
    assert record.severity == IncidentSeverity.medium


def test_classifier_high_severity():
    classifier = _make_classifier()
    record = classifier.classify("rule:high-risk", {"decision_id": "d3", "detail": "high"})
    assert record.severity == IncidentSeverity.high
    assert record.escalation_action == EscalationAction.require_approval


def test_classifier_critical_severity():
    classifier = _make_classifier()
    record = classifier.classify("rule:critical", {"decision_id": "d4", "detail": "critical"})
    assert record.severity == IncidentSeverity.critical
    assert record.escalation_action == EscalationAction.block


def test_classifier_assigns_unique_incident_id():
    classifier = _make_classifier()
    r1 = classifier.classify("rule:low-risk", {"decision_id": "d1", "detail": "a"})
    r2 = classifier.classify("rule:low-risk", {"decision_id": "d2", "detail": "b"})
    assert r1.incident_id != r2.incident_id


def test_classifier_populates_rule_id_and_decision_id():
    classifier = _make_classifier()
    record = classifier.classify("rule:high-risk", {"decision_id": "dec-xyz", "detail": "."})
    assert record.rule_id == "rule:high-risk"
    assert record.decision_id == "dec-xyz"


def test_classifier_new_incident_is_open():
    classifier = _make_classifier()
    record = classifier.classify("rule:low-risk", {"decision_id": "d1", "detail": "."})
    assert record.resolved_at is None
    assert record.resolution_note is None


# ---------------------------------------------------------------------------
# CRITICAL: unrecognised violations must NEVER be silently downgraded
# (explicit Architect constraint — security requirement)
# ---------------------------------------------------------------------------

def test_unknown_rule_id_classified_as_high_not_downgraded():
    """Unrecognised rule_ids must fall back to high severity, never low/medium."""
    classifier = _make_classifier()
    record = classifier.classify("rule:completely-unknown-xyz", {"decision_id": "d1", "detail": "?"})
    assert record.severity == IncidentSeverity.high, (
        f"Unrecognised violation must not be downgraded below high. Got: {record.severity}"
    )


def test_unknown_rule_id_classified_with_require_approval_not_notify():
    """Unrecognised rule_ids must require approval — notify is insufficient."""
    classifier = _make_classifier()
    record = classifier.classify("rule:unknown-999", {"decision_id": "d1", "detail": "?"})
    assert record.escalation_action == EscalationAction.require_approval, (
        f"Unrecognised violation must require approval. Got: {record.escalation_action}"
    )


def test_custom_fallback_severity_respected():
    """Classifier with explicit fallback_severity=critical must use that."""
    classifier = IncidentClassifier(rules={}, fallback_severity=IncidentSeverity.critical,
                                     fallback_action=EscalationAction.block)
    record = classifier.classify("rule:unknown", {"decision_id": "d1", "detail": "?"})
    assert record.severity == IncidentSeverity.critical
    assert record.escalation_action == EscalationAction.block


def test_fallback_never_resolves_to_low_by_default():
    """The default fallback must not be low or medium."""
    classifier = IncidentClassifier(rules={})
    record = classifier.classify("anything", {"decision_id": "d", "detail": "."})
    assert record.severity not in (IncidentSeverity.low, IncidentSeverity.medium), (
        "Default fallback severity must be high or critical — not low/medium."
    )


# ---------------------------------------------------------------------------
# IncidentEscalator — escalation enforcement
# ---------------------------------------------------------------------------

def test_escalator_notify_calls_notifier_and_continues():
    """notify action: notifier.send called, no exception raised."""
    notifier = MagicMock(spec=Notifier)
    escalator = IncidentEscalator(notifier=notifier)
    incident = _make_record(action=EscalationAction.notify)
    escalator.escalate(incident)  # must not raise
    notifier.send.assert_called_once_with(incident)


def test_escalator_block_calls_notifier_and_raises_blocked_error():
    """block action: notifier called, IncidentBlockedError raised."""
    notifier = MagicMock(spec=Notifier)
    escalator = IncidentEscalator(notifier=notifier)
    incident = _make_record(action=EscalationAction.block)
    with pytest.raises(IncidentBlockedError) as exc_info:
        escalator.escalate(incident)
    notifier.send.assert_called_once()
    assert exc_info.value.incident is incident


def test_escalator_require_approval_calls_notifier_and_raises():
    """require_approval action: notifier called, IncidentApprovalRequiredError raised."""
    notifier = MagicMock(spec=Notifier)
    escalator = IncidentEscalator(notifier=notifier)
    incident = _make_record(action=EscalationAction.require_approval)
    with pytest.raises(IncidentApprovalRequiredError) as exc_info:
        escalator.escalate(incident)
    notifier.send.assert_called_once()
    assert exc_info.value.incident is incident


def test_incident_blocked_error_carries_incident():
    """IncidentBlockedError exposes the incident for upstream handlers."""
    incident = _make_record(severity=IncidentSeverity.critical, action=EscalationAction.block)
    err = IncidentBlockedError(incident)
    assert err.incident.severity == IncidentSeverity.critical


def test_incident_approval_required_error_carries_incident():
    """IncidentApprovalRequiredError exposes the incident for upstream handlers."""
    incident = _make_record(action=EscalationAction.require_approval)
    err = IncidentApprovalRequiredError(incident)
    assert err.incident.rule_id == "rule:test"


# ---------------------------------------------------------------------------
# IncidentLogWriter — lifecycle logging (auditable path)
# ---------------------------------------------------------------------------

def test_log_writer_write_opened_calls_append():
    """write_opened appends exactly one event to the log."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record()
    writer.write_opened(incident)
    log.append_trace_events.assert_called_once()
    events = log.append_trace_events.call_args[0][0]
    assert len(events) == 1
    assert events[0]["event_type"] == "governance_incident"


def test_log_writer_write_resolved_calls_append():
    """write_resolved appends exactly one event to the log."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record(resolved=True)
    writer.write_resolved(incident)
    log.append_trace_events.assert_called_once()
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["lifecycle"] == "resolved"


def test_log_writer_opened_event_lifecycle_field():
    """Opened event carries lifecycle='opened' in output_state."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record()
    writer.write_opened(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["lifecycle"] == "opened"


def test_log_writer_event_carries_severity():
    """Log event must carry severity in output_state."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record(severity=IncidentSeverity.critical)
    writer.write_opened(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["severity"] == "critical"


def test_log_writer_event_carries_incident_id():
    """Log event must carry incident_id so it's queryable."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record()
    writer.write_opened(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["incident_id"] == "inc-001"


def test_log_writer_event_carries_rule_id_and_decision_id():
    """Log event input_state must carry rule_id and decision_id."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record()
    writer.write_opened(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["input_state"]["rule_id"] == "rule:test"
    assert events[0]["input_state"]["decision_id"] == "dec-001"


def test_log_writer_resolved_event_has_resolved_at():
    """Resolved event must carry resolved_at timestamp."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record(resolved=True)
    writer.write_resolved(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["resolved_at"] is not None


def test_log_writer_opened_event_resolved_at_is_none():
    """Opened event must have resolved_at=None."""
    log = MagicMock()
    writer = IncidentLogWriter(log=log)
    incident = _make_record(resolved=False)
    writer.write_opened(incident)
    events = log.append_trace_events.call_args[0][0]
    assert events[0]["output_state"]["resolved_at"] is None


# ---------------------------------------------------------------------------
# End-to-end: classify → escalate → log
# ---------------------------------------------------------------------------

def test_end_to_end_critical_violation_blocks_and_logs():
    """A critical violation is classified, blocked, and logged."""
    classifier = _make_classifier()
    notifier = MagicMock(spec=Notifier)
    escalator = IncidentEscalator(notifier=notifier)
    log = MagicMock()
    writer = IncidentLogWriter(log=log)

    incident = classifier.classify("rule:critical", {"decision_id": "d-e2e", "detail": "critical!"})
    writer.write_opened(incident)

    with pytest.raises(IncidentBlockedError):
        escalator.escalate(incident)

    notifier.send.assert_called_once()
    log.append_trace_events.assert_called_once()


def test_end_to_end_unknown_violation_requires_approval():
    """An unknown rule_id violation triggers require_approval escalation."""
    classifier = _make_classifier()
    notifier = MagicMock(spec=Notifier)
    escalator = IncidentEscalator(notifier=notifier)

    incident = classifier.classify("rule:totally-unknown", {"decision_id": "d-unk", "detail": "?"})
    assert incident.severity == IncidentSeverity.high

    with pytest.raises(IncidentApprovalRequiredError):
        escalator.escalate(incident)
