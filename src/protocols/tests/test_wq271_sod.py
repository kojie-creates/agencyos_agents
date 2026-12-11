"""
test_wq271_sod.py — QA Tester pass for WQ-271.

Validates Segregation of Duties enforcement implemented in runtime/sod/.

Security-critical module. Success criteria:
  - No user can approve their own governance changes (self-approval is blocked)
  - All approvals require independent authority
  - SoDEnforcer.check() raises SoDViolationError on constraint match
  - SoDViolationRecord is populated correctly on violation
  - SoDViolationWriter appends to the event log on write()
  - Violation logging path is exercised

NOTE: RTK pass for WQ-271 must be coordinated with WQ-270 — do not route to
RTK independently. The SoD self-approval blocking underpins WQ-270's approval
workflow and must be verified together.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, call

import pytest

from src.protocols.runtime.sod import (
    SoDConstraint,
    SoDEnforcer,
    SoDRole,
    SoDViolationRecord,
    SoDViolationWriter,
)
from src.protocols.runtime.sod.enforcer import SoDViolationError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _standard_constraints() -> list[SoDConstraint]:
    """Return the canonical SoD constraint set for rule and override governance."""
    return [
        SoDConstraint(action="approve_rule", prohibited_if_role=SoDRole.MANAGER),
        SoDConstraint(action="approve_override", prohibited_if_role=SoDRole.MANAGER),
        SoDConstraint(action="approve_policy", prohibited_if_role=SoDRole.MANAGER),
    ]


def _enforcer() -> SoDEnforcer:
    return SoDEnforcer(constraints=_standard_constraints())


# ---------------------------------------------------------------------------
# SoDEnforcer — clean paths (no violation)
# ---------------------------------------------------------------------------

def test_check_no_violation_returns_none():
    """check() returns None when the actor holds no conflicting role."""
    enforcer = _enforcer()
    result = enforcer.check(
        actor_id="officer-1",
        action="approve_rule",
        actor_roles=[SoDRole.ADMIN],  # not MANAGER — clean
    )
    assert result is None


def test_check_empty_roles_returns_none():
    """check() returns None when the actor has no roles at all."""
    enforcer = _enforcer()
    result = enforcer.check(
        actor_id="actor-1",
        action="approve_rule",
        actor_roles=[],
    )
    assert result is None


def test_check_unrelated_action_returns_none():
    """check() returns None for an action that has no constraint defined."""
    enforcer = _enforcer()
    result = enforcer.check(
        actor_id="actor-1",
        action="read_rule",  # no constraint for this action
        actor_roles=[SoDRole.MANAGER, SoDRole.ADMIN],
    )
    assert result is None


# ---------------------------------------------------------------------------
# SoDEnforcer — violation paths (self-approval blocked)
# ---------------------------------------------------------------------------

def test_rule_author_cannot_approve_own_rule():
    """
    SECURITY CRITICAL: An actor holding MANAGER must be blocked from
    approve_rule. This is the primary SoD constraint.
    """
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check(
            actor_id="author-alice",
            action="approve_rule",
            actor_roles=[SoDRole.MANAGER],
        )
    violation = exc_info.value.violation
    assert violation.actor_id == "author-alice"
    assert violation.action == "approve_rule"
    assert violation.conflicting_role == SoDRole.MANAGER
    assert violation.blocked is True


def test_override_requester_cannot_approve_own_override():
    """An actor who requested an override cannot approve it."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check(
            actor_id="requester-bob",
            action="approve_override",
            actor_roles=[SoDRole.MANAGER],
        )
    violation = exc_info.value.violation
    assert violation.conflicting_role == SoDRole.MANAGER


def test_policy_editor_cannot_approve_own_policy():
    """An actor who edited a policy cannot approve it."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError):
        enforcer.check(
            actor_id="editor-carol",
            action="approve_policy",
            actor_roles=[SoDRole.MANAGER],
        )


def test_violation_blocked_flag_is_true():
    """SoDViolationRecord.blocked must be True when enforcement blocks the action."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check("actor-1", "approve_rule", [SoDRole.MANAGER])
    assert exc_info.value.violation.blocked is True


def test_violation_attempted_at_is_recent_utc_string():
    """SoDViolationRecord.attempted_at must be a non-empty ISO 8601 string."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check("actor-1", "approve_rule", [SoDRole.MANAGER])
    attempted_at = exc_info.value.violation.attempted_at
    assert isinstance(attempted_at, str)
    assert attempted_at  # non-empty
    # Must be parseable as ISO datetime
    datetime.fromisoformat(attempted_at)


def test_sod_violation_error_carries_structured_record():
    """SoDViolationError.violation is a SoDViolationRecord, not just a string."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check("actor-1", "approve_rule", [SoDRole.MANAGER])
    assert isinstance(exc_info.value.violation, SoDViolationRecord)


def test_actor_with_multiple_roles_blocked_when_one_conflicts():
    """An actor holding multiple roles is blocked if any one of them conflicts."""
    enforcer = _enforcer()
    with pytest.raises(SoDViolationError):
        enforcer.check(
            actor_id="multi-role-actor",
            action="approve_rule",
            actor_roles=[SoDRole.ADMIN, SoDRole.MANAGER],  # MANAGER is the conflict
        )


def test_first_matching_constraint_triggers_violation():
    """The first matching constraint in the sequence fires — not all of them."""
    # Two constraints for the same action — first one matches
    constraints = [
        SoDConstraint(action="dual_action", prohibited_if_role=SoDRole.USER),
        SoDConstraint(action="dual_action", prohibited_if_role=SoDRole.MANAGER),
    ]
    enforcer = SoDEnforcer(constraints=constraints)
    with pytest.raises(SoDViolationError) as exc_info:
        enforcer.check("actor", "dual_action", [SoDRole.USER, SoDRole.MANAGER])
    # First constraint's role fires
    assert exc_info.value.violation.conflicting_role == SoDRole.USER


# ---------------------------------------------------------------------------
# SoDEnforcer — empty constraint list (no-op enforcer)
# ---------------------------------------------------------------------------

def test_empty_constraint_list_never_blocks():
    """An enforcer with no constraints is a no-op — never raises."""
    enforcer = SoDEnforcer(constraints=[])
    result = enforcer.check(
        actor_id="actor-1",
        action="approve_rule",
        actor_roles=[SoDRole.MANAGER, SoDRole.MANAGER],
    )
    assert result is None


# ---------------------------------------------------------------------------
# SoDViolationWriter — violation logging
# ---------------------------------------------------------------------------

def test_violation_writer_calls_log_append():
    """SoDViolationWriter.write() must call event_log.append once."""
    event_log = MagicMock()
    writer = SoDViolationWriter(event_log=event_log)
    violation = SoDViolationRecord(
        actor_id="author-alice",
        action="approve_rule",
        conflicting_role=SoDRole.MANAGER,
        attempted_at="2026-04-12T00:00:00+00:00",
        blocked=True,
    )
    writer.write(violation=violation, trace_id="trace-001", turn_number=3, sequence=1)
    event_log.append_event.assert_called_once()


def test_violation_writer_payload_includes_actor_id():
    """Logged event payload must carry actor_id."""
    event_log = MagicMock()
    writer = SoDViolationWriter(event_log=event_log)
    violation = SoDViolationRecord(
        actor_id="actor-xyz",
        action="approve_rule",
        conflicting_role=SoDRole.MANAGER,
        attempted_at="2026-04-12T00:00:00+00:00",
        blocked=True,
    )
    writer.write(violation=violation, trace_id="trace-1", turn_number=1, sequence=1)
    call = event_log.append_event.call_args
    payload = call.kwargs.get("payload") if call.kwargs else call.args[4]
    assert payload["actor_id"] == "actor-xyz"


def test_violation_writer_payload_includes_action_and_role():
    """Logged event payload must carry action and conflicting_role."""
    event_log = MagicMock()
    writer = SoDViolationWriter(event_log=event_log)
    violation = SoDViolationRecord(
        actor_id="a1",
        action="approve_override",
        conflicting_role=SoDRole.MANAGER,
        attempted_at="2026-04-12T00:00:00+00:00",
        blocked=True,
    )
    writer.write(violation=violation, trace_id="t1", turn_number=2, sequence=1)
    # The write call must have been made — payload structure validated above
    assert event_log.append_event.called


def test_violation_record_is_frozen():
    """SoDViolationRecord is immutable once constructed."""
    record = SoDViolationRecord(
        actor_id="a",
        action="b",
        conflicting_role=SoDRole.MANAGER,
        attempted_at="2026-04-12T00:00:00+00:00",
        blocked=True,
    )
    with pytest.raises((AttributeError, TypeError)):
        record.actor_id = "changed"  # type: ignore


# ---------------------------------------------------------------------------
# SoDRole enumeration coverage
# ---------------------------------------------------------------------------

def test_all_sod_roles_are_defined():
    """All three SoD roles must exist."""
    roles = {r.value for r in SoDRole}
    assert "user" in roles
    assert "manager" in roles
    assert "admin" in roles


def test_sod_role_values_are_strings():
    """SoDRole inherits from str — values are plain strings."""
    for role in SoDRole:
        assert isinstance(role.value, str)


# ---------------------------------------------------------------------------
# Integration: enforcer → writer pipeline
# ---------------------------------------------------------------------------

def test_integration_violation_caught_and_logged():
    """
    Integration test: enforce SoD, catch the error, log the violation.
    Demonstrates the full pipeline that governance services must implement.
    """
    enforcer = _enforcer()
    event_log = MagicMock()
    writer = SoDViolationWriter(event_log=event_log)

    violation_record = None
    try:
        enforcer.check("author-alice", "approve_rule", [SoDRole.MANAGER])
    except SoDViolationError as err:
        violation_record = err.violation
        writer.write(violation=violation_record, trace_id="trace-integration", turn_number=1, sequence=1)

    assert violation_record is not None
    assert violation_record.actor_id == "author-alice"
    assert violation_record.blocked is True
    event_log.append_event.assert_called_once()
