"""
tests/test_wq_uni_208_art14_operator_surface.py

Behavioral coverage for WQ-UNI-208 EU AI Act Article 14 Human Oversight surface.

Modules under test:
  - runtime/operator_surface/schemas.py
  - runtime/operator_surface/exceptions.py
  - runtime/operator_surface/art14_event_types.py
  - runtime/operator_surface/halt_state_machine.py
  - runtime/operator_surface/operator_surface_service.py
  - runtime/compliance/eu_ai_act/art14_operator_surface.py

Constraints verified:
  1. Operator authority resolves through WQ-UNI-179 validate_role().
  2. Override cannot bypass Tier-1 (WQ-UNI-184).
  3. Halt is fail-closed — no auto-clear; explicit resume only.
  4. No 'oversight lite' — oversight violation emission path.
  5. Override requires non-empty justification + consequence_owner.
  6. Handover requires explicit to_role + full_state_snapshot.
  7. All operator-action events reach ImmutableEventLog with Art-14 binding.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    EnforcementDecision,
    EnforcementState,
    ResolutionType,
    ViolationTier,
)
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.operator_surface import art14_event_types as evt
from src.protocols.runtime.operator_surface.exceptions import (
    AlreadyHaltedError,
    Art14SurfaceNotApplicableError,
    DecisionNotFoundError,
    HandoverValidationError,
    InvalidResumeTokenError,
    MissingConsequenceOwnerError,
    MissingJustificationError,
    NotHaltedError,
    OperatorRoleUnresolvableError,
    OperatorSurfaceError,
    SystemHaltedError,
    Tier1OverrideRejection,
)
from src.protocols.runtime.operator_surface.halt_state_machine import HaltStateMachine
from src.protocols.runtime.operator_surface.operator_surface_service import (
    OperatorSurfaceService,
    get_enforcement_decision,
    register_enforcement_decision,
)
from src.protocols.runtime.operator_surface.schemas import (
    HaltAction,
    HaltResult,
    HandoverAction,
    HandoverResult,
    InterpretAction,
    InterpretResult,
    OverrideAction,
    OverrideResult,
    ResumeAction,
    ResumeResult,
)
from src.protocols.runtime.compliance.eu_ai_act import art14_operator_surface as art14_mod


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

REGION = "EU"
JURISDICTION = "EU"
VALID_ROLE = "Engineering"
VALID_OWNER = "product steward"
INVALID_ROLE = "not_a_real_role"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fresh_trace() -> str:
    return f"trace_{uuid.uuid4().hex[:12]}"


@pytest.fixture
def event_log(tmp_path):
    log_path = tmp_path / "art14.jsonl"
    return ImmutableEventLog(log_path=log_path, enable_crypto=False)


@pytest.fixture
def halt_sm(event_log):
    return HaltStateMachine(
        event_log=event_log, region=REGION, jurisdiction=JURISDICTION
    )


@pytest.fixture
def service(event_log):
    return OperatorSurfaceService(
        event_log=event_log, region=REGION, jurisdiction=JURISDICTION
    )


@pytest.fixture
def t2_decision():
    """Register a T2 EnforcementDecision the service can look up."""
    decision = EnforcementDecision(
        decision_id=f"dec_{uuid.uuid4().hex[:8]}",
        enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
        violation_id="v_abc",
        control_id="ctrl.t2",
        tier=ViolationTier.T2,
        resolution_type=ResolutionType.EXISTENCE,
        unblocking_conditions=tuple(),
        exception_eligible=True,
        authority_required="governance-authority",
        temporal_context=_utc_now(),
    )
    register_enforcement_decision(decision)
    return decision


@pytest.fixture
def t1_decision():
    """Register a T1 (never-exceptionable) EnforcementDecision."""
    decision = EnforcementDecision(
        decision_id=f"dec_{uuid.uuid4().hex[:8]}",
        enforcement_state=EnforcementState.BLOCKED_HARD,
        violation_id="v_xyz",
        control_id="ctrl.t1",
        tier=ViolationTier.T1,
        resolution_type=ResolutionType.STRUCTURAL,
        unblocking_conditions=tuple(),
        exception_eligible=False,
        authority_required=None,
        temporal_context=_utc_now(),
    )
    register_enforcement_decision(decision)
    return decision


# ---------------------------------------------------------------------------
# art14_event_types
# ---------------------------------------------------------------------------

class TestArt14EventTypes:
    def test_event_type_values(self):
        assert evt.art14_interpret == "art14_interpret"
        assert evt.art14_override == "art14_override"
        assert evt.art14_halt == "art14_halt"
        assert evt.art14_resume == "art14_resume"
        assert evt.art14_handover == "art14_handover"
        assert evt.art14_oversight_violation == "art14_oversight_violation"

    def test_category_action(self):
        for e in (evt.art14_interpret, evt.art14_halt, evt.art14_resume, evt.art14_handover):
            assert evt.art14_category(e) == "action"

    def test_category_override(self):
        assert evt.art14_category(evt.art14_override) == "override"

    def test_category_violation(self):
        assert evt.art14_category(evt.art14_oversight_violation) == "violation"

    def test_category_unknown(self):
        assert evt.art14_category("nonsense_event") == "unknown"

    def test_payload_field_frozensets(self):
        assert "interpretation_id" in evt.ART14_INTERPRET_PAYLOAD_FIELDS
        assert "override_id" in evt.ART14_OVERRIDE_PAYLOAD_FIELDS
        assert "halt_id" in evt.ART14_HALT_PAYLOAD_FIELDS
        assert "resume_id" in evt.ART14_RESUME_PAYLOAD_FIELDS
        assert "handover_id" in evt.ART14_HANDOVER_PAYLOAD_FIELDS
        assert "violation_id" in evt.ART14_OVERSIGHT_VIOLATION_PAYLOAD_FIELDS


# ---------------------------------------------------------------------------
# Schemas — dataclass construction + immutability
# ---------------------------------------------------------------------------

class TestSchemas:
    def test_interpret_action_valid(self):
        a = InterpretAction(
            action_id="art14_interpret_a1",
            operator_role=VALID_ROLE,
            trace_id="t1",
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="cite",
            decision_id="d1",
        )
        assert a.action_type == "interpret"
        assert a.decision_id == "d1"

    def test_override_action_valid(self):
        a = OverrideAction(
            action_id="art14_override_a1",
            operator_role=VALID_ROLE,
            trace_id="t1",
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="cite",
            decision_id="d1",
            justification="needed",
        )
        assert a.action_type == "override"
        assert a.justification == "needed"

    def test_halt_action_defaults(self):
        a = HaltAction(
            action_id="a",
            operator_role=VALID_ROLE,
            trace_id="t",
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="cite",
            justification="stop",
        )
        assert a.halt_scope == "trace"

    def test_handover_action_defaults(self):
        a = HandoverAction(
            action_id="a",
            operator_role=VALID_ROLE,
            trace_id="t",
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="cite",
            to_role="Architect",
            full_state_snapshot={"k": "v"},
        )
        assert a.to_role == "Architect"
        assert a.full_state_snapshot == {"k": "v"}

    def test_frozen_dataclasses_are_immutable(self):
        a = InterpretAction(
            action_id="x", operator_role=VALID_ROLE, trace_id="t",
            turn_number=1, sequence=1, temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER, accountability_basis="c",
            decision_id="d",
        )
        with pytest.raises(Exception):
            a.decision_id = "other"  # type: ignore[misc]

    def test_result_schemas_have_art14_binding(self):
        r = OverrideResult(
            override_id="o", decision_id="d",
            enforcement_state_override="overridden",
            justified_by=VALID_ROLE, consequence_owner=VALID_OWNER,
            override_applied_at=_utc_now(),
        )
        assert r.art14_binding == "EU_AI_ACT_ART14"


# ---------------------------------------------------------------------------
# Exceptions — identity and error_code contract
# ---------------------------------------------------------------------------

class TestExceptions:
    def test_error_codes(self):
        assert OperatorRoleUnresolvableError.error_code == "OPERATOR_ROLE_UNRESOLVABLE"
        assert Tier1OverrideRejection.error_code == "TIER_1_EXCEPTION_FORBIDDEN"
        assert MissingJustificationError.error_code == "MISSING_JUSTIFICATION"
        assert MissingConsequenceOwnerError.error_code == "MISSING_CONSEQUENCE_OWNER"
        assert SystemHaltedError.error_code == "SYSTEM_HALTED"
        assert AlreadyHaltedError.error_code == "ALREADY_HALTED"
        assert NotHaltedError.error_code == "NOT_HALTED"
        assert InvalidResumeTokenError.error_code == "INVALID_RESUME_TOKEN"
        assert Art14SurfaceNotApplicableError.error_code == "ART14_NOT_APPLICABLE"
        assert HandoverValidationError.error_code == "HANDOVER_VALIDATION_ERROR"
        assert DecisionNotFoundError.error_code == "DECISION_NOT_FOUND"

    def test_inherit_from_base(self):
        for cls in (
            OperatorRoleUnresolvableError, Tier1OverrideRejection,
            MissingJustificationError, MissingConsequenceOwnerError,
            SystemHaltedError, AlreadyHaltedError, NotHaltedError,
            InvalidResumeTokenError, Art14SurfaceNotApplicableError,
            HandoverValidationError, DecisionNotFoundError,
        ):
            assert issubclass(cls, OperatorSurfaceError)

    def test_tier1_rejection_carries_context(self):
        exc = Tier1OverrideRejection(
            message="no", decision_id="d1", control_id="c1"
        )
        assert exc.decision_id == "d1"
        assert exc.control_id == "c1"
        assert exc.error_code == "TIER_1_EXCEPTION_FORBIDDEN"


# ---------------------------------------------------------------------------
# HaltStateMachine — fail-closed transitions
# ---------------------------------------------------------------------------

class TestHaltStateMachine:
    def _halt_action(self, trace_id):
        return HaltAction(
            action_id=f"halt_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=trace_id,
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="safety",
            justification="halt please",
            halt_scope="trace",
        )

    def _resume_action(self, trace_id, token):
        return ResumeAction(
            action_id=f"resume_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=trace_id,
            resume_token=token,
            consequence_owner=VALID_OWNER,
            temporal_context=_utc_now(),
        )

    def test_initial_state_can_proceed(self, halt_sm):
        trace = _fresh_trace()
        assert halt_sm.can_proceed(trace) is True
        assert halt_sm.is_halted(trace) is False

    def test_enter_halted_transitions(self, halt_sm):
        trace = _fresh_trace()
        res = halt_sm.enter_halted(self._halt_action(trace), "tok_abc")
        assert isinstance(res, HaltResult)
        assert res.resume_token == "tok_abc"
        assert halt_sm.is_halted(trace) is True
        assert halt_sm.can_proceed(trace) is False

    def test_double_halt_raises_already_halted(self, halt_sm):
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok1")
        with pytest.raises(AlreadyHaltedError):
            halt_sm.enter_halted(self._halt_action(trace), "tok2")

    def test_resume_when_not_halted_raises(self, halt_sm):
        trace = _fresh_trace()
        with pytest.raises(NotHaltedError):
            halt_sm.execute_resume(self._resume_action(trace, "whatever"))

    def test_resume_wrong_token_raises(self, halt_sm):
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok_correct")
        with pytest.raises(InvalidResumeTokenError):
            halt_sm.execute_resume(self._resume_action(trace, "tok_wrong"))

    def test_resume_correct_token_transitions_out(self, halt_sm):
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok_ok")
        res = halt_sm.execute_resume(self._resume_action(trace, "tok_ok"))
        assert isinstance(res, ResumeResult)
        assert halt_sm.is_halted(trace) is False
        assert halt_sm.can_proceed(trace) is True

    def test_halt_emits_event_to_log(self, halt_sm, event_log):
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok_evt")
        events = event_log.get_events(trace_id=trace)
        assert any(e.event_type == "art14_halt" for e in events)
        halt_evt = [e for e in events if e.event_type == "art14_halt"][0]
        assert halt_evt.payload["art14_binding"] == "EU_AI_ACT_ART14"
        assert halt_evt.payload["resume_token"] == "tok_evt"
        assert halt_evt.region == REGION
        assert halt_evt.jurisdiction == JURISDICTION

    def test_resume_emits_event_to_log(self, halt_sm, event_log):
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok_r")
        halt_sm.execute_resume(self._resume_action(trace, "tok_r"))
        events = event_log.get_events(trace_id=trace)
        assert any(e.event_type == "art14_resume" for e in events)

    def test_halt_does_not_auto_clear(self, halt_sm):
        """Fail-closed: halt does not expire by time or inactivity."""
        trace = _fresh_trace()
        halt_sm.enter_halted(self._halt_action(trace), "tok")
        # Simulate many idle queries — halt must persist
        for _ in range(5):
            assert halt_sm.is_halted(trace) is True
            assert halt_sm.can_proceed(trace) is False


# ---------------------------------------------------------------------------
# OperatorSurfaceService — public API
# ---------------------------------------------------------------------------

class TestServiceRoleResolution:
    def test_valid_role_passes(self, service):
        assert service.resolve_operator_role(VALID_ROLE) == VALID_ROLE

    def test_invalid_role_raises(self, service):
        with pytest.raises(OperatorRoleUnresolvableError):
            service.resolve_operator_role(INVALID_ROLE)


class TestInterpret:
    def _action(self, decision_id, trace=None):
        return InterpretAction(
            action_id=f"art14_interpret_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=trace or _fresh_trace(),
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="oversight review",
            decision_id=decision_id,
        )

    def test_interpret_returns_result(self, service, t2_decision, event_log):
        a = self._action(t2_decision.decision_id)
        res = service.interpret_decision(a)
        assert isinstance(res, InterpretResult)
        assert res.interpretation_id == a.action_id
        assert res.decision["decision_id"] == t2_decision.decision_id

    def test_interpret_emits_event(self, service, t2_decision, event_log):
        a = self._action(t2_decision.decision_id)
        service.interpret_decision(a)
        events = event_log.get_events(trace_id=a.trace_id)
        interp = [e for e in events if e.event_type == "art14_interpret"]
        assert len(interp) == 1
        assert interp[0].payload["art14_binding"] == "EU_AI_ACT_ART14"
        assert interp[0].payload["decision_id"] == t2_decision.decision_id

    def test_interpret_decision_not_found(self, service):
        a = self._action("nonexistent_decision_id")
        with pytest.raises(DecisionNotFoundError):
            service.interpret_decision(a)

    def test_interpret_invalid_role(self, service, t2_decision):
        a = InterpretAction(
            action_id="x", operator_role=INVALID_ROLE,
            trace_id=_fresh_trace(), turn_number=1, sequence=1,
            temporal_context=_utc_now(), consequence_owner=VALID_OWNER,
            accountability_basis="c", decision_id=t2_decision.decision_id,
        )
        with pytest.raises(OperatorRoleUnresolvableError):
            service.interpret_decision(a)

    def test_interpret_blocked_when_halted(self, service, t2_decision):
        trace = _fresh_trace()
        halt = HaltAction(
            action_id="h", operator_role=VALID_ROLE, trace_id=trace,
            turn_number=1, sequence=1, temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER, accountability_basis="c",
            justification="stop",
        )
        service.halt_execution(halt)
        a = self._action(t2_decision.decision_id, trace=trace)
        with pytest.raises(SystemHaltedError):
            service.interpret_decision(a)


class TestOverride:
    def _action(self, decision_id, trace=None, justification="needed override",
                consequence_owner=VALID_OWNER, role=VALID_ROLE):
        return OverrideAction(
            action_id=f"art14_override_{uuid.uuid4().hex[:8]}",
            operator_role=role,
            trace_id=trace or _fresh_trace(),
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=consequence_owner,
            accountability_basis="risk accepted",
            decision_id=decision_id,
            justification=justification,
        )

    def test_override_valid(self, service, t2_decision, event_log):
        a = self._action(t2_decision.decision_id)
        res = service.override_decision(a)
        assert isinstance(res, OverrideResult)
        assert res.override_id == a.action_id
        assert res.art14_binding == "EU_AI_ACT_ART14"
        events = event_log.get_events(trace_id=a.trace_id)
        assert any(e.event_type == "art14_override" for e in events)

    def test_override_tier1_rejected(self, service, t1_decision):
        a = self._action(t1_decision.decision_id)
        with pytest.raises(Tier1OverrideRejection) as ei:
            service.override_decision(a)
        assert ei.value.error_code == "TIER_1_EXCEPTION_FORBIDDEN"

    def test_override_missing_justification(self, service, t2_decision):
        a = self._action(t2_decision.decision_id, justification="   ")
        with pytest.raises(MissingJustificationError):
            service.override_decision(a)

    def test_override_empty_justification(self, service, t2_decision):
        a = self._action(t2_decision.decision_id, justification="")
        with pytest.raises(MissingJustificationError):
            service.override_decision(a)

    def test_override_bad_consequence_owner(self, service, t2_decision):
        a = self._action(t2_decision.decision_id, consequence_owner=INVALID_ROLE)
        with pytest.raises(MissingConsequenceOwnerError):
            service.override_decision(a)

    def test_override_bad_operator_role(self, service, t2_decision):
        a = self._action(t2_decision.decision_id, role=INVALID_ROLE)
        with pytest.raises(OperatorRoleUnresolvableError):
            service.override_decision(a)


class TestHaltResume:
    def _halt(self, trace, role=VALID_ROLE, consequence_owner=VALID_OWNER,
              justification="stop now"):
        return HaltAction(
            action_id=f"halt_{uuid.uuid4().hex[:8]}",
            operator_role=role,
            trace_id=trace,
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=consequence_owner,
            accountability_basis="safety",
            justification=justification,
            halt_scope="trace",
        )

    def test_halt_execution_returns_result(self, service):
        trace = _fresh_trace()
        res = service.halt_execution(self._halt(trace))
        assert isinstance(res, HaltResult)
        assert res.resume_token.startswith("resume_")

    def test_halt_then_resume(self, service):
        trace = _fresh_trace()
        halt_res = service.halt_execution(self._halt(trace))
        resume = ResumeAction(
            action_id="r1", operator_role=VALID_ROLE, trace_id=trace,
            resume_token=halt_res.resume_token, consequence_owner=VALID_OWNER,
            temporal_context=_utc_now(),
        )
        res = service.resume_execution(resume)
        assert isinstance(res, ResumeResult)

    def test_halt_missing_justification(self, service):
        trace = _fresh_trace()
        with pytest.raises(MissingJustificationError):
            service.halt_execution(self._halt(trace, justification=""))

    def test_halt_invalid_consequence_owner(self, service):
        trace = _fresh_trace()
        with pytest.raises(MissingConsequenceOwnerError):
            service.halt_execution(self._halt(trace, consequence_owner=INVALID_ROLE))

    def test_halt_invalid_role(self, service):
        trace = _fresh_trace()
        with pytest.raises(OperatorRoleUnresolvableError):
            service.halt_execution(self._halt(trace, role=INVALID_ROLE))

    def test_halt_when_already_halted(self, service):
        trace = _fresh_trace()
        service.halt_execution(self._halt(trace))
        with pytest.raises((SystemHaltedError, AlreadyHaltedError)):
            service.halt_execution(self._halt(trace))

    def test_resume_wrong_token(self, service):
        trace = _fresh_trace()
        service.halt_execution(self._halt(trace))
        bad = ResumeAction(
            action_id="r", operator_role=VALID_ROLE, trace_id=trace,
            resume_token="wrong_token", consequence_owner=VALID_OWNER,
            temporal_context=_utc_now(),
        )
        with pytest.raises(InvalidResumeTokenError):
            service.resume_execution(bad)

    def test_resume_not_halted(self, service):
        trace = _fresh_trace()
        r = ResumeAction(
            action_id="r", operator_role=VALID_ROLE, trace_id=trace,
            resume_token="x", consequence_owner=VALID_OWNER,
            temporal_context=_utc_now(),
        )
        with pytest.raises(NotHaltedError):
            service.resume_execution(r)


class TestHandover:
    def _action(self, trace=None, to_role="Architect", snapshot=None,
                consequence_owner=VALID_OWNER, role=VALID_ROLE):
        return HandoverAction(
            action_id=f"art14_handover_{uuid.uuid4().hex[:8]}",
            operator_role=role,
            trace_id=trace or _fresh_trace(),
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=consequence_owner,
            accountability_basis="shift change",
            to_role=to_role,
            full_state_snapshot=snapshot if snapshot is not None else {"context": "live"},
            justification="end of shift",
        )

    def test_handover_valid(self, service, event_log):
        a = self._action()
        res = service.handover_oversight(a)
        assert isinstance(res, HandoverResult)
        assert res.from_role == VALID_ROLE
        assert res.to_role == "Architect"
        assert res.state_transferred is True
        events = event_log.get_events(trace_id=a.trace_id)
        assert any(e.event_type == "art14_handover" for e in events)

    def test_handover_missing_to_role(self, service):
        with pytest.raises(HandoverValidationError):
            service.handover_oversight(self._action(to_role=""))

    def test_handover_invalid_to_role(self, service):
        with pytest.raises(HandoverValidationError):
            service.handover_oversight(self._action(to_role="made_up_role"))

    def test_handover_empty_snapshot(self, service):
        with pytest.raises(HandoverValidationError):
            service.handover_oversight(self._action(snapshot={}))

    def test_handover_invalid_operator_role(self, service):
        with pytest.raises(OperatorRoleUnresolvableError):
            service.handover_oversight(self._action(role=INVALID_ROLE))

    def test_handover_invalid_consequence_owner(self, service):
        with pytest.raises(MissingConsequenceOwnerError):
            service.handover_oversight(self._action(consequence_owner=INVALID_ROLE))

    def test_handover_blocked_when_halted(self, service):
        trace = _fresh_trace()
        halt = HaltAction(
            action_id="h", operator_role=VALID_ROLE, trace_id=trace,
            turn_number=1, sequence=1, temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER, accountability_basis="c",
            justification="stop",
        )
        service.halt_execution(halt)
        with pytest.raises(SystemHaltedError):
            service.handover_oversight(self._action(trace=trace))


class TestOversightViolationEmission:
    def test_emit_unbound_operator_violation(self, service, event_log):
        trace = _fresh_trace()
        service.emit_oversight_violation(
            trace_id=trace, control_id="ctrl.highrisk"
        )
        events = event_log.get_events(trace_id=trace)
        v = [e for e in events if e.event_type == "art14_oversight_violation"]
        assert len(v) == 1
        assert v[0].payload["violation_type"] == "UNBOUND_OPERATOR"
        assert v[0].payload["art14_binding"] == "EU_AI_ACT_ART14"
        assert v[0].payload["control_id"] == "ctrl.highrisk"


# ---------------------------------------------------------------------------
# art14_operator_surface module — binding / integration
# ---------------------------------------------------------------------------

class TestArt14OperatorSurfaceModule:
    def test_get_and_reset_singleton(self, event_log):
        art14_mod.reset_art14_surface()
        svc1 = art14_mod.get_art14_surface(
            event_log=event_log, region=REGION, jurisdiction=JURISDICTION
        )
        svc2 = art14_mod.get_art14_surface(
            event_log=event_log, region=REGION, jurisdiction=JURISDICTION
        )
        assert svc1 is svc2
        art14_mod.reset_art14_surface()
        svc3 = art14_mod.get_art14_surface(
            event_log=event_log, region=REGION, jurisdiction=JURISDICTION
        )
        assert svc3 is not svc1

    def test_public_reexports_present(self):
        for name in (
            "OperatorSurfaceError", "Tier1OverrideRejection",
            "MissingJustificationError", "MissingConsequenceOwnerError",
            "SystemHaltedError", "AlreadyHaltedError", "NotHaltedError",
            "InvalidResumeTokenError", "Art14SurfaceNotApplicableError",
            "HandoverValidationError", "DecisionNotFoundError",
            "InterpretAction", "OverrideAction", "HaltAction",
            "ResumeAction", "HandoverAction",
            "InterpretResult", "OverrideResult", "HaltResult",
            "ResumeResult", "HandoverResult",
            "art14_interpret", "art14_override", "art14_halt",
            "art14_resume", "art14_handover", "art14_oversight_violation",
            "get_art14_surface", "reset_art14_surface",
        ):
            assert hasattr(art14_mod, name), f"missing: {name}"
        assert set(art14_mod.__all__).issubset({n for n in dir(art14_mod)})

    def test_module_service_executes_override(self, event_log):
        art14_mod.reset_art14_surface()
        svc = art14_mod.get_art14_surface(
            event_log=event_log, region=REGION, jurisdiction=JURISDICTION
        )
        # Register a T2 decision for this integration test
        decision = EnforcementDecision(
            decision_id=f"dec_{uuid.uuid4().hex[:8]}",
            enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
            violation_id="v_int",
            control_id="ctrl.int",
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=tuple(),
            exception_eligible=True,
            authority_required="governance-authority",
            temporal_context=_utc_now(),
        )
        register_enforcement_decision(decision)
        action = art14_mod.OverrideAction(
            action_id=f"art14_override_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=_fresh_trace(),
            turn_number=1, sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="integration",
            decision_id=decision.decision_id,
            justification="integration override",
        )
        res = svc.override_decision(action)
        assert isinstance(res, art14_mod.OverrideResult)
        art14_mod.reset_art14_surface()


# ---------------------------------------------------------------------------
# Decision registry helpers
# ---------------------------------------------------------------------------

class TestDecisionRegistry:
    def test_register_and_lookup(self):
        d = EnforcementDecision(
            decision_id="unique_abc",
            enforcement_state=EnforcementState.BLOCKED_WITH_PATH,
            violation_id="v", control_id="c",
            tier=ViolationTier.T2,
            resolution_type=ResolutionType.EXISTENCE,
            unblocking_conditions=tuple(),
            exception_eligible=True,
            authority_required="governance-authority",
            temporal_context=_utc_now(),
        )
        register_enforcement_decision(d)
        got = get_enforcement_decision("unique_abc")
        assert got is d

    def test_lookup_missing_raises(self):
        with pytest.raises(DecisionNotFoundError):
            get_enforcement_decision(f"nope_{uuid.uuid4().hex}")


# ---------------------------------------------------------------------------
# Truth Keeper regression (2026-04-16): Annex III classifier fail-closed.
#
# Prior bug: _check_annex_iii_applicable wrapped the classifier call in
# `except Exception: pass` and allowed the action to proceed when the
# classifier raised. On a P0 Art-14 oversight surface this is fail-open.
#
# Contract (post-fix):
#   1. Classifier raises -> Art14SurfaceNotApplicableError (action halted).
#   2. A mandatory art14_oversight_violation event is emitted to the
#      ImmutableEventLog with Art-14 binding and annex_iii_classifier_failure
#      violation_type.
#   3. Art-14 applicability is NEVER silently assumed on classifier failure.
# ---------------------------------------------------------------------------


class _RaisingClassifier:
    """Classifier stub whose classify() always raises — simulates Truth Keeper scenario."""

    def __init__(self, exc: Exception | None = None) -> None:
        self._exc = exc or RuntimeError("simulated annex III classifier failure")
        self.calls: int = 0

    def classify(self, *, system_id: str, use_case_descriptor: str):
        self.calls += 1
        raise self._exc


class _NonHighRiskResult:
    def __init__(self) -> None:
        from src.protocols.runtime.compliance.eu_ai_act.annex_iii_schema import AnnexIIICategory
        # Pick any category not in ANNEX_III_CATEGORIES if possible; otherwise
        # use a simple stand-in with a .value attribute.
        self.category = _NonHighRiskCategoryStub()


class _NonHighRiskCategoryStub:
    value = "not_high_risk"


class TestArt14AnnexIIIClassifierFailClosed:
    """Regression suite for Truth Keeper P0 finding on WQ-UNI-208 (2026-04-16)."""

    def _interpret_action(self, decision_id: str):
        return InterpretAction(
            action_id=f"art14_interpret_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=_fresh_trace(),
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="regression_classifier",
            decision_id=decision_id,
        )

    def test_classifier_raises_blocks_action_fail_closed(self, event_log, t2_decision):
        """Classifier error MUST NOT silently permit the action."""
        classifier = _RaisingClassifier()
        svc = OperatorSurfaceService(
            event_log=event_log,
            region=REGION,
            jurisdiction=JURISDICTION,
            annex_classifier=classifier,
        )
        with pytest.raises(Art14SurfaceNotApplicableError) as excinfo:
            svc.interpret_decision(self._interpret_action(t2_decision.decision_id))
        assert classifier.calls == 1
        # Error code must surface the Art-14 not-applicable semantics.
        assert excinfo.value.error_code == "ART14_NOT_APPLICABLE"
        # The original classifier error is chained, not swallowed.
        assert excinfo.value.__cause__ is not None

    def test_classifier_failure_emits_audit_event(self, event_log, t2_decision):
        """A mandatory art14_oversight_violation event MUST be emitted."""
        classifier = _RaisingClassifier(ValueError("boom"))
        svc = OperatorSurfaceService(
            event_log=event_log,
            region=REGION,
            jurisdiction=JURISDICTION,
            annex_classifier=classifier,
        )
        with pytest.raises(Art14SurfaceNotApplicableError):
            svc.interpret_decision(self._interpret_action(t2_decision.decision_id))

        # Replay events and confirm at least one classifier-failure violation.
        events = list(event_log.get_events())
        matches = [
            e for e in events
            if getattr(e, "event_type", None) == evt.art14_oversight_violation
            and getattr(e, "payload", {}).get("violation_type")
            == "annex_iii_classifier_failure"
        ]
        assert matches, "expected art14_oversight_violation event for classifier failure"
        payload = matches[-1].payload
        assert payload["art14_binding"] == "EU_AI_ACT_ART14"
        assert payload["control_id"] == t2_decision.control_id
        assert payload["classifier_error_type"] == "ValueError"
        assert "boom" in payload["classifier_error_message"]

    def test_applicability_not_silently_assumed_on_override(self, event_log, t2_decision):
        """Same fail-closed semantics apply to override_decision, not just interpret."""
        classifier = _RaisingClassifier()
        svc = OperatorSurfaceService(
            event_log=event_log,
            region=REGION,
            jurisdiction=JURISDICTION,
            annex_classifier=classifier,
        )
        action = OverrideAction(
            action_id=f"art14_override_{uuid.uuid4().hex[:8]}",
            operator_role=VALID_ROLE,
            trace_id=_fresh_trace(),
            turn_number=1,
            sequence=1,
            temporal_context=_utc_now(),
            consequence_owner=VALID_OWNER,
            accountability_basis="regression_classifier",
            decision_id=t2_decision.decision_id,
            justification="should not proceed",
        )
        with pytest.raises(Art14SurfaceNotApplicableError):
            svc.override_decision(action)
        # Classifier was invoked — applicability was NOT silently assumed.
        assert classifier.calls == 1

    def test_no_classifier_configured_still_permits_action(self, event_log, t2_decision):
        """Sanity: the fix must NOT regress the 'no classifier' bypass path."""
        svc = OperatorSurfaceService(
            event_log=event_log,
            region=REGION,
            jurisdiction=JURISDICTION,
            annex_classifier=None,
        )
        # Should not raise Art14SurfaceNotApplicableError from the gate.
        res = svc.interpret_decision(self._interpret_action(t2_decision.decision_id))
        assert res is not None
