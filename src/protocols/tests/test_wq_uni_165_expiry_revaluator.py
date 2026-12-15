"""
Tests for WQ-UNI-165 — OBEXGATE Expiry Re-evaluation Loop

Covers:
  1. Resolved path: all conditions satisfied → record_resolution called, ratchet reset
  2. Unresolved path: conditions not satisfied → ratchet advances
  3. Re-evaluation records outcome in RevaluationRecord
  4. revaluate_expired() triggers scan of all expired exceptions
  5. No condition templates defined → outcome="unresolved" (not "resolved")
  6. Re-evaluation is idempotent (session tracks already-revaluated ids)
  7. record_expired_unresolved() increments escalation counter correctly
  8. get_all_records() returns defensive copy of all records
  9. revaluate_single() raises KeyError for unknown exception_id
 10. Auto-trigger via authorize_exception(revaluator=...) re-evaluates prior expired
"""

from __future__ import annotations

import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.invariant.exception_registry import (
    AttestationRecord,
    ExceptionEscalationState,
    ExceptionRegistry,
    JustificationType,
)
from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ConditionType,
    ResolutionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionEvaluationResult,
    ConditionEvaluator,
)
from src.protocols.runtime.compliance.invariant.expiry_revaluator import (
    ExpiryRevaluator,
    RevaluationRecord,
    _lookup_condition_templates,
    _resolve_template_params,
)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

PAST_TIME = "2020-01-01T00:00:00+00:00"
FUTURE_TIME = "2099-12-31T23:59:59+00:00"
CURRENT_TIME = "2026-04-15T12:00:00+00:00"

CONTROL_ID = "UCL-003"    # T2/T3 — exception-eligible
VIOLATION_ID = "viol-test-165"


def _remediation_fields() -> dict:
    return {
        "target_condition_id": "cond-001",
        "responsible_actor": "actor-eng-1",
        "expected_resolution_time": "2026-05-01T00:00:00+00:00",
    }


def _authorize(
    registry: ExceptionRegistry,
    violation_id: str = VIOLATION_ID,
    control_id: str = CONTROL_ID,
    expires_at: str = PAST_TIME,
) -> AttestationRecord:
    return registry.authorize_exception(
        violation_id=violation_id,
        control_id=control_id,
        resolution_type=ResolutionType.EXISTENCE,
        justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
        justification_fields=_remediation_fields(),
        authorized_by="Architect",
        authority_basis="governance-authority",
        expires_at=expires_at,
        scope="test-scope",
        consequence_owner="engineering",
        accountable_role="architect",
        ownership_basis="test harness binding",
    )


def _make_satisfied_evaluator() -> ConditionEvaluator:
    """Return a ConditionEvaluator whose evaluate() always returns satisfied=True."""
    evaluator = MagicMock(spec=ConditionEvaluator)
    evaluator.evaluate.return_value = ConditionEvaluationResult(
        condition_id="cond-mock",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        satisfied=True,
        reason="mock satisfied",
        evaluated_at=CURRENT_TIME,
        temporal_context=CURRENT_TIME,
    )
    return evaluator


def _make_unsatisfied_evaluator() -> ConditionEvaluator:
    """Return a ConditionEvaluator whose evaluate() always returns satisfied=False."""
    evaluator = MagicMock(spec=ConditionEvaluator)
    evaluator.evaluate.return_value = ConditionEvaluationResult(
        condition_id="cond-mock",
        condition_type=ConditionType.ATTESTATION_EXISTS,
        satisfied=False,
        reason="mock unsatisfied",
        evaluated_at=CURRENT_TIME,
        temporal_context=CURRENT_TIME,
    )
    return evaluator


def _make_context() -> ConditionContext:
    return ConditionContext()


def _build_revaluator(registry, evaluator) -> ExpiryRevaluator:
    return ExpiryRevaluator(
        exception_registry=registry,
        condition_evaluator=evaluator,
        condition_context=_make_context(),
    )


# ---------------------------------------------------------------------------
# RevaluationRecord — frozen dataclass
# ---------------------------------------------------------------------------

class TestRevaluationRecordSchema:
    """RevaluationRecord must be a frozen dataclass with required fields."""

    def test_is_frozen(self):
        """RevaluationRecord must be frozen — mutation raises FrozenInstanceError."""
        import dataclasses
        registry = ExceptionRegistry()
        record = _authorize(registry, expires_at=PAST_TIME)

        # Build a mock revaluation record to inspect freezing
        rv = RevaluationRecord(
            revaluation_id="abc",
            exception_id="eid",
            violation_id="vid",
            control_id="UCL-003",
            conditions_evaluated=(),
            all_conditions_satisfied=False,
            outcome="unresolved",
            escalation_state_after=ExceptionEscalationState.NOMINAL,
            revaluated_at=CURRENT_TIME,
            temporal_context=CURRENT_TIME,
        )
        with pytest.raises((dataclasses.FrozenInstanceError, AttributeError, TypeError)):
            rv.outcome = "resolved"  # type: ignore[misc]

    def test_required_fields_present(self):
        rv = RevaluationRecord(
            revaluation_id="r1",
            exception_id="e1",
            violation_id="v1",
            control_id="UCL-003",
            conditions_evaluated=(),
            all_conditions_satisfied=False,
            outcome="unresolved",
            escalation_state_after=ExceptionEscalationState.NOMINAL,
            revaluated_at=CURRENT_TIME,
            temporal_context=CURRENT_TIME,
        )
        assert rv.revaluation_id == "r1"
        assert rv.outcome == "unresolved"
        assert isinstance(rv.conditions_evaluated, tuple)


# ---------------------------------------------------------------------------
# Test 1 — Resolved path resets ratchet
# ---------------------------------------------------------------------------

class TestResolvedPath:
    """When all conditions are satisfied, record_resolution is called and ratchet resets."""

    def test_resolved_path_resets_ratchet(self):
        registry = ExceptionRegistry()
        # Authorize and expire two exceptions to build up the counter
        _authorize(registry, expires_at=PAST_TIME)
        _authorize(registry, expires_at=PAST_TIME)
        # Counter should be 2 after two authorizations
        assert registry.get_escalation_state(CONTROL_ID, VIOLATION_ID) == ExceptionEscalationState.NOMINAL

        evaluator = _make_satisfied_evaluator()

        with patch.object(
            registry.__class__,
            "get_all_records",
            wraps=registry.get_all_records,
        ):
            # Patch _lookup_condition_templates to return one template
            from src.protocols.runtime.compliance.invariant.violation_control_map import (
                UnblockingConditionTemplate,
            )
            tmpl = UnblockingConditionTemplate(
                condition_type=ConditionType.ATTESTATION_EXISTS,
                parameter_template={"control_id": "UCL-003", "system_id": "sys-1"},
                description_template="test",
            )
            with patch(
                "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
                return_value=(tmpl,),
            ):
                revaluator = _build_revaluator(registry, evaluator)
                results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) >= 1
        # All outcomes should be resolved
        for rv in results:
            assert rv.outcome == "resolved"
            assert rv.all_conditions_satisfied is True

        # Ratchet should now be reset
        assert registry.get_escalation_state(CONTROL_ID, VIOLATION_ID) == ExceptionEscalationState.NOMINAL
        # Counter should be 0 after resolution
        with registry._lock:
            count = registry._escalation_counters.get((CONTROL_ID, VIOLATION_ID), 0)
        assert count == 0

    def test_resolved_outcome_calls_record_resolution(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)

        evaluator = _make_satisfied_evaluator()
        from src.protocols.runtime.compliance.invariant.violation_control_map import (
            UnblockingConditionTemplate,
        )
        tmpl = UnblockingConditionTemplate(
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameter_template={"control_id": "UCL-003", "system_id": "sys-1"},
            description_template="test",
        )
        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(tmpl,),
        ):
            with patch.object(registry, "record_resolution", wraps=registry.record_resolution) as mock_res:
                revaluator = _build_revaluator(registry, evaluator)
                revaluator.revaluate_expired(CURRENT_TIME)
                mock_res.assert_called_with(VIOLATION_ID)


# ---------------------------------------------------------------------------
# Test 2 — Unresolved path advances ratchet
# ---------------------------------------------------------------------------

class TestUnresolvedPath:
    """When conditions are not satisfied, escalation counter increments."""

    def test_unresolved_path_advances_ratchet(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)

        # Get baseline counter
        with registry._lock:
            before = registry._escalation_counters.get((CONTROL_ID, VIOLATION_ID), 0)

        evaluator = _make_unsatisfied_evaluator()
        from src.protocols.runtime.compliance.invariant.violation_control_map import (
            UnblockingConditionTemplate,
        )
        tmpl = UnblockingConditionTemplate(
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameter_template={"control_id": "UCL-003", "system_id": "sys-1"},
            description_template="test",
        )
        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(tmpl,),
        ):
            revaluator = _build_revaluator(registry, evaluator)
            results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) >= 1
        for rv in results:
            assert rv.outcome == "unresolved"
            assert rv.all_conditions_satisfied is False

        with registry._lock:
            after = registry._escalation_counters.get((CONTROL_ID, VIOLATION_ID), 0)

        assert after == before + 1

    def test_record_expired_unresolved_increments_counter(self):
        registry = ExceptionRegistry()
        registry.record_expired_unresolved(violation_id="viol-x", control_id="UCL-003")
        registry.record_expired_unresolved(violation_id="viol-x", control_id="UCL-003")
        with registry._lock:
            count = registry._escalation_counters.get(("UCL-003", "viol-x"), 0)
        assert count == 2


# ---------------------------------------------------------------------------
# Test 3 — Re-evaluation records outcome
# ---------------------------------------------------------------------------

class TestRevaluationRecordOutcome:
    """RevaluationRecord captures correct outcome, exception_id, violation_id."""

    def test_record_has_correct_exception_id(self):
        registry = ExceptionRegistry()
        rec = _authorize(registry, expires_at=PAST_TIME)

        evaluator = _make_unsatisfied_evaluator()
        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, evaluator)
            results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) == 1
        rv = results[0]
        assert rv.exception_id == rec.exception_id
        assert rv.violation_id == VIOLATION_ID
        assert rv.control_id == CONTROL_ID
        assert rv.outcome == "unresolved"
        assert isinstance(rv.revaluation_id, str) and len(rv.revaluation_id) > 0

    def test_conditions_evaluated_populated(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)

        evaluator = _make_satisfied_evaluator()
        from src.protocols.runtime.compliance.invariant.violation_control_map import (
            UnblockingConditionTemplate,
        )
        tmpl = UnblockingConditionTemplate(
            condition_type=ConditionType.ATTESTATION_EXISTS,
            parameter_template={"control_id": "UCL-003", "system_id": "sys-1"},
            description_template="test",
        )
        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(tmpl,),
        ):
            revaluator = _build_revaluator(registry, evaluator)
            results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) == 1
        rv = results[0]
        assert len(rv.conditions_evaluated) == 1
        assert rv.conditions_evaluated[0].satisfied is True


# ---------------------------------------------------------------------------
# Test 4 — revaluate_expired scans all expired exceptions
# ---------------------------------------------------------------------------

class TestRevaluateExpiredScans:
    """revaluate_expired processes multiple expired exceptions."""

    def test_scans_multiple_expired_exceptions(self):
        registry = ExceptionRegistry()
        _authorize(registry, violation_id="viol-a", expires_at=PAST_TIME)
        _authorize(registry, violation_id="viol-b", expires_at=PAST_TIME)
        # Active exception — should NOT be scanned
        _authorize(registry, violation_id="viol-c", expires_at=FUTURE_TIME)

        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, _make_unsatisfied_evaluator())
            results = revaluator.revaluate_expired(CURRENT_TIME)

        # Only the 2 expired exceptions should be revaluated
        revaluated_violation_ids = {rv.violation_id for rv in results}
        assert "viol-a" in revaluated_violation_ids
        assert "viol-b" in revaluated_violation_ids
        assert "viol-c" not in revaluated_violation_ids

    def test_skips_active_exceptions(self):
        registry = ExceptionRegistry()
        rec = _authorize(registry, expires_at=FUTURE_TIME)

        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, _make_unsatisfied_evaluator())
            results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) == 0


# ---------------------------------------------------------------------------
# Test 5 — No condition templates → outcome="unresolved"
# ---------------------------------------------------------------------------

class TestNoConditionTemplates:
    """When no templates exist for a control_id, outcome must be 'unresolved'."""

    def test_no_templates_produces_unresolved(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)

        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, _make_satisfied_evaluator())
            results = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(results) == 1
        rv = results[0]
        assert rv.outcome == "unresolved"
        assert rv.all_conditions_satisfied is False
        assert rv.conditions_evaluated == ()


# ---------------------------------------------------------------------------
# Test 6 — Idempotency (session-level deduplication)
# ---------------------------------------------------------------------------

class TestIdempotency:
    """Re-evaluating the same expired exception twice in a session: second call is skipped."""

    def test_revaluate_expired_skips_already_revaluated(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)

        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, _make_unsatisfied_evaluator())
            first = revaluator.revaluate_expired(CURRENT_TIME)
            second = revaluator.revaluate_expired(CURRENT_TIME)

        assert len(first) == 1
        # Second call on same revaluator instance: already revaluated → skip
        assert len(second) == 0

    def test_revaluate_single_produces_new_record_each_call(self):
        """revaluate_single always runs — idempotency is for revaluate_expired only."""
        registry = ExceptionRegistry()
        rec = _authorize(registry, expires_at=PAST_TIME)

        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, _make_unsatisfied_evaluator())
            rv1 = revaluator.revaluate_single(rec.exception_id, CURRENT_TIME)
            rv2 = revaluator.revaluate_single(rec.exception_id, CURRENT_TIME)

        assert rv1.revaluation_id != rv2.revaluation_id


# ---------------------------------------------------------------------------
# Test 7 — record_expired_unresolved escalation counter
# ---------------------------------------------------------------------------

class TestRecordExpiredUnresolved:
    """record_expired_unresolved increments counter and advances ratchet state."""

    def test_advances_to_elevated(self):
        """After ESCALATION_THRESHOLD (3) calls, state is ELEVATED."""
        registry = ExceptionRegistry()
        threshold = registry.ESCALATION_THRESHOLD
        for _ in range(threshold):
            registry.record_expired_unresolved("viol-ramp", "UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-ramp")
        assert state == ExceptionEscalationState.ELEVATED

    def test_advances_to_exhausted(self):
        """After EXHAUSTION_THRESHOLD (5) calls, state is EXHAUSTED."""
        registry = ExceptionRegistry()
        threshold = registry.EXHAUSTION_THRESHOLD
        for _ in range(threshold):
            registry.record_expired_unresolved("viol-exhaust", "UCL-003")
        state = registry.get_escalation_state("UCL-003", "viol-exhaust")
        assert state == ExceptionEscalationState.EXHAUSTED

    def test_does_not_reset_on_repeated_calls(self):
        """Counter only goes up — record_expired_unresolved never resets."""
        registry = ExceptionRegistry()
        registry.record_expired_unresolved("viol-y", "UCL-003")
        registry.record_expired_unresolved("viol-y", "UCL-003")
        with registry._lock:
            count = registry._escalation_counters.get(("UCL-003", "viol-y"), 0)
        assert count == 2


# ---------------------------------------------------------------------------
# Test 8 — get_all_records returns defensive copy
# ---------------------------------------------------------------------------

class TestGetAllRecords:
    def test_returns_all_records(self):
        registry = ExceptionRegistry()
        r1 = _authorize(registry, violation_id="viol-1", expires_at=PAST_TIME)
        r2 = _authorize(registry, violation_id="viol-2", expires_at=FUTURE_TIME)
        all_records = registry.get_all_records()
        ids = {r.exception_id for r in all_records}
        assert r1.exception_id in ids
        assert r2.exception_id in ids

    def test_returns_defensive_copy(self):
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)
        copy1 = registry.get_all_records()
        copy1.clear()
        copy2 = registry.get_all_records()
        assert len(copy2) == 1


# ---------------------------------------------------------------------------
# Test 9 — revaluate_single raises KeyError for unknown id
# ---------------------------------------------------------------------------

class TestRevaluateSingleUnknownId:
    def test_raises_key_error(self):
        registry = ExceptionRegistry()
        revaluator = _build_revaluator(registry, _make_unsatisfied_evaluator())
        with pytest.raises(KeyError):
            revaluator.revaluate_single("nonexistent-id", CURRENT_TIME)


# ---------------------------------------------------------------------------
# Test 10 — Auto-trigger via authorize_exception(revaluator=...)
# ---------------------------------------------------------------------------

class TestAutoTriggerOnAuthorize:
    """When revaluator is passed to authorize_exception, prior expired exceptions
    for the same violation_id are re-evaluated before the new authorization."""

    def test_auto_trigger_calls_revaluate_single(self):
        registry = ExceptionRegistry()
        # Authorize and expire one exception
        expired_rec = _authorize(registry, expires_at=PAST_TIME)

        evaluator = _make_unsatisfied_evaluator()
        with patch(
            "runtime.compliance.invariant.expiry_revaluator._lookup_condition_templates",
            return_value=(),
        ):
            revaluator = _build_revaluator(registry, evaluator)
            with patch.object(
                revaluator, "revaluate_single", wraps=revaluator.revaluate_single
            ) as mock_single:
                # Authorize a new exception for the same violation — should trigger revaluation
                registry.authorize_exception(
                    violation_id=VIOLATION_ID,
                    control_id=CONTROL_ID,
                    resolution_type=ResolutionType.EXISTENCE,
                    justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
                    justification_fields=_remediation_fields(),
                    authorized_by="Architect",
                    authority_basis="governance-authority",
                    expires_at=FUTURE_TIME,
                    scope="test-scope",
                    revaluator=revaluator,
                    consequence_owner="engineering",
                    accountable_role="architect",
                    ownership_basis="test harness binding",
                )
                mock_single.assert_called_once_with(expired_rec.exception_id, pytest.approx(mock_single.call_args[0][1], rel=1))

    def test_auto_trigger_no_revaluator_unchanged(self):
        """Without revaluator, authorize_exception behaves as before."""
        registry = ExceptionRegistry()
        _authorize(registry, expires_at=PAST_TIME)
        # Should not raise
        new_rec = registry.authorize_exception(
            violation_id=VIOLATION_ID,
            control_id=CONTROL_ID,
            resolution_type=ResolutionType.EXISTENCE,
            justification_type=JustificationType.REMEDIATION_IN_PROGRESS,
            justification_fields=_remediation_fields(),
            authorized_by="Architect",
            authority_basis="governance-authority",
            expires_at=FUTURE_TIME,
            scope="test-scope",
            consequence_owner="engineering",
            accountable_role="architect",
            ownership_basis="test harness binding",
        )
        assert new_rec.exception_id is not None
