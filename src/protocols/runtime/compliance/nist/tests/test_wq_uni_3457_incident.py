"""WQ-UNI-3457 — Tests for NIST AI RMF Mn2.3 + Mn4.3 incident response engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.protocols.runtime.compliance.nist.ai_rmf_incident_response import (
    ContactMethod,
    IncidentResponseEngine,
    IncidentResponseRecord,
    IncidentResponseSchemaError,
    IncidentSeverity,
    NotificationRecord,
    PartyType,
    SLA_TABLE,
    WarnRecipient,
)


def _fixed_clock(when: datetime):
    return lambda: when


def _base_record(**overrides) -> IncidentResponseRecord:
    base = dict(
        incident_id="inc-12345678abcd",
        system_id="sys-1",
        severity=IncidentSeverity.LOW,
        detected_at="2026-05-20T12:00:00+00:00",
        response_plan="Investigate and patch.",
        recovery_sla_hours=SLA_TABLE[IncidentSeverity.LOW],
        duty_to_warn_recipients=(),
        notification_records=(),
        involves_natural_person_harm=False,
    )
    base.update(overrides)
    return IncidentResponseRecord(**base)


# ---------------------------------------------------------------------------
# 1. LOW severity, plan present, no recipients → no violation, no Art73
# ---------------------------------------------------------------------------

def test_register_low_severity_incident_no_violation_no_art73():
    writer = Mock()
    emitter = Mock()
    now = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    engine = IncidentResponseEngine(
        system_id="sys-1",
        control_writer=writer,
        art73_emitter=emitter,
        clock=_fixed_clock(now),
    )
    record = _base_record(severity=IncidentSeverity.LOW)

    engine.register_incident(record)

    assert writer.write.call_count == 0
    assert emitter.call_count == 0
    assert engine.list_incidents() == (record,)


# ---------------------------------------------------------------------------
# 2. HIGH + natural-person-harm triggers Art73 bridge
# ---------------------------------------------------------------------------

def test_high_severity_natural_person_harm_triggers_art73_bridge():
    writer = Mock()
    emitter = Mock()
    now = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    engine = IncidentResponseEngine(
        system_id="sys-1",
        control_writer=writer,
        art73_emitter=emitter,
        clock=_fixed_clock(now),
    )
    recipient = WarnRecipient(
        party_type=PartyType.REGULATOR,
        contact_method=ContactMethod.REGULATORY_BODY,
        identifier="eu-ms-authority",
    )
    record = _base_record(
        severity=IncidentSeverity.HIGH,
        recovery_sla_hours=SLA_TABLE[IncidentSeverity.HIGH],
        duty_to_warn_recipients=(recipient,),
        involves_natural_person_harm=True,
        detected_at=now.isoformat(),
    )

    engine.register_incident(record)

    assert emitter.call_count == 1
    kwargs = emitter.call_args.kwargs
    assert kwargs["incident_type"] == record.incident_id
    assert kwargs["description"] == record.response_plan
    assert kwargs["circumstances"] == (
        f"NIST AI RMF Mn2.3 incident; system_id={record.system_id}"
    )
    assert kwargs["corrective_actions"] == ""
    assert kwargs["severity"] == "serious"
    assert kwargs["detected_at"] == record.detected_at
    assert kwargs["trace_id"] == f"nist-mn23-{record.incident_id[:8]}"


# ---------------------------------------------------------------------------
# 3. HIGH severity, no recipients → duty-to-warn violation
# ---------------------------------------------------------------------------

def test_high_severity_without_recipients_emits_violation():
    writer = Mock()
    now = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    engine = IncidentResponseEngine(
        system_id="sys-1",
        control_writer=writer,
        clock=_fixed_clock(now),
    )
    record = _base_record(
        severity=IncidentSeverity.HIGH,
        recovery_sla_hours=SLA_TABLE[IncidentSeverity.HIGH],
        duty_to_warn_recipients=(),
        detected_at=now.isoformat(),
    )

    engine.register_incident(record)

    rule_ids = [c.kwargs["violation"].rule_id for c in writer.write.call_args_list]
    assert "nist-mn4.3-no-recipients" in rule_ids
    # No SLA breach at now == detected_at
    assert "nist-mn2.3-sla-breach" not in rule_ids
    violation = next(
        c.kwargs["violation"]
        for c in writer.write.call_args_list
        if c.kwargs["violation"].rule_id == "nist-mn4.3-no-recipients"
    )
    assert violation.control_id == "UCL-3457"
    assert violation.violation_type == "nist_rmf_duty_to_warn_missing"
    assert violation.actor_id == "sys-1"


# ---------------------------------------------------------------------------
# 4. SLA breach emits violation
# ---------------------------------------------------------------------------

def test_sla_breach_emits_violation():
    writer = Mock()
    now = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    detected = now - timedelta(hours=25)  # HIGH SLA = 24h
    engine = IncidentResponseEngine(
        system_id="sys-1",
        control_writer=writer,
        clock=_fixed_clock(now),
    )
    recipient = WarnRecipient(
        party_type=PartyType.REGULATOR,
        contact_method=ContactMethod.REGULATORY_BODY,
        identifier="eu-ms-authority",
    )
    record = _base_record(
        severity=IncidentSeverity.HIGH,
        recovery_sla_hours=SLA_TABLE[IncidentSeverity.HIGH],
        duty_to_warn_recipients=(recipient,),
        detected_at=detected.isoformat(),
    )

    engine.register_incident(record)

    rule_ids = [c.kwargs["violation"].rule_id for c in writer.write.call_args_list]
    assert "nist-mn2.3-sla-breach" in rule_ids
    violation = next(
        c.kwargs["violation"]
        for c in writer.write.call_args_list
        if c.kwargs["violation"].rule_id == "nist-mn2.3-sla-breach"
    )
    assert violation.violation_type == "nist_rmf_recovery_sla_exceeded"


# ---------------------------------------------------------------------------
# 5. Missing response plan → schema error at construction validation
# ---------------------------------------------------------------------------

def test_missing_response_plan_emits_violation():
    """Empty response_plan is rejected by engine validation."""
    engine = IncidentResponseEngine(system_id="sys-1")
    record = _base_record(response_plan="   ")

    with pytest.raises(IncidentResponseSchemaError):
        engine.register_incident(record)

    # Whitespace-only also rejected
    record2 = _base_record(response_plan="")
    with pytest.raises(IncidentResponseSchemaError):
        engine.register_incident(record2)


# ---------------------------------------------------------------------------
# 6. SLA mismatch raises schema error
# ---------------------------------------------------------------------------

def test_sla_mismatch_raises_schema_error():
    engine = IncidentResponseEngine(system_id="sys-1")
    record = _base_record(
        severity=IncidentSeverity.CRITICAL,
        recovery_sla_hours=24,  # CRITICAL requires 4
    )

    with pytest.raises(IncidentResponseSchemaError):
        engine.register_incident(record)


# ---------------------------------------------------------------------------
# 7. HIGH severity without natural-person harm → no Art73 bridge call
# ---------------------------------------------------------------------------

def test_high_severity_no_natural_person_harm_skips_art73():
    writer = Mock()
    emitter = Mock()
    now = datetime(2026, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    engine = IncidentResponseEngine(
        system_id="sys-1",
        control_writer=writer,
        art73_emitter=emitter,
        clock=_fixed_clock(now),
    )
    recipient = WarnRecipient(
        party_type=PartyType.END_USER,
        contact_method=ContactMethod.EMAIL,
        identifier="user@example.com",
    )
    record = _base_record(
        severity=IncidentSeverity.HIGH,
        recovery_sla_hours=SLA_TABLE[IncidentSeverity.HIGH],
        duty_to_warn_recipients=(recipient,),
        involves_natural_person_harm=False,
        detected_at=now.isoformat(),
    )

    engine.register_incident(record)

    assert emitter.call_count == 0
    # Violations still evaluated — no SLA breach (now == detected), recipients present
    assert writer.write.call_count == 0


# ---------------------------------------------------------------------------
# Bonus: NotificationRecord dataclass smoke
# ---------------------------------------------------------------------------

def test_notification_record_constructs():
    nr = NotificationRecord(
        recipient_ref="user@example.com",
        sent_at="2026-05-20T12:00:00+00:00",
        channel=ContactMethod.EMAIL,
        acknowledgement=None,
    )
    assert nr.channel == ContactMethod.EMAIL


def test_check_sla_unknown_raises():
    engine = IncidentResponseEngine(system_id="sys-1")
    with pytest.raises(ValueError):
        engine.check_sla("nope")
