"""
Tests for WQ-UNI-162 — OBEXGATE Condition Evaluators.

Coverage:
- Each of the 7 ConditionType values:
  - Satisfied path
  - Unsatisfied path
  - Missing required parameter raises ConditionEvaluationError
  - Missing context dependency (None) → unsatisfied with config reason (not error)
- Fail-closed: query exception → unsatisfied result, not raised
- evaluated_at and temporal_context always populated
- reason always non-empty
- Unknown ConditionType → ConditionEvaluationError
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from dataclasses import dataclass
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from src.protocols.runtime.compliance.invariant.enforcement_gate import (
    ConditionType,
    UnblockingCondition,
)
from src.protocols.runtime.compliance.invariant.condition_evaluator import (
    ConditionContext,
    ConditionEvaluationError,
    ConditionEvaluationResult,
    ConditionEvaluator,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FIXED_TIME = "2026-04-15T12:00:00+00:00"
PAST_TIME = "2025-01-01T00:00:00+00:00"
FUTURE_TIME = "2030-01-01T00:00:00+00:00"


def _make_condition(condition_type: ConditionType, parameters: dict) -> UnblockingCondition:
    return UnblockingCondition(
        condition_id="test-cond-001",
        condition_type=condition_type,
        parameters=parameters,
        description="test condition",
    )


def _fixed_context(**kwargs) -> ConditionContext:
    """Build a ConditionContext with current_time fixed for determinism."""
    return ConditionContext(current_time=FIXED_TIME, **kwargs)


evaluator = ConditionEvaluator()


# ---------------------------------------------------------------------------
# ATTESTATION_EXISTS
# ---------------------------------------------------------------------------

class TestAttestationExists(unittest.TestCase):

    def _write_attestation(self, directory: str, control_id: str, system_id: str) -> None:
        data = {
            "attestation_id": "att-001",
            "control_id": control_id,
            "system_id": system_id,
            "window_start": PAST_TIME,
            "window_end": FUTURE_TIME,
        }
        fname = f"attestation_{control_id}_{system_id}.json"
        with open(os.path.join(directory, fname), "w") as f:
            json.dump(data, f)

    def test_satisfied_file_exists(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_attestation(tmpdir, "ctrl-1", "sys-1")
            cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"control_id": "ctrl-1", "system_id": "sys-1"})
            ctx = _fixed_context(attestation_store_path=tmpdir)
            result = evaluator.evaluate(cond, ctx)
            self.assertTrue(result.satisfied)
            self.assertNotEqual(result.reason, "")
            self.assertEqual(result.evaluated_at, FIXED_TIME)
            self.assertEqual(result.temporal_context, FIXED_TIME)

    def test_unsatisfied_file_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"control_id": "ctrl-1", "system_id": "sys-1"})
            ctx = _fixed_context(attestation_store_path=tmpdir)
            result = evaluator.evaluate(cond, ctx)
            self.assertFalse(result.satisfied)
            self.assertNotEqual(result.reason, "")

    def test_missing_control_id_raises(self):
        cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"system_id": "sys-1"})
        ctx = _fixed_context(attestation_store_path="/some/path")
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_missing_system_id_raises(self):
        cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"control_id": "ctrl-1"})
        ctx = _fixed_context(attestation_store_path="/some/path")
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_store_path_unsatisfied(self):
        cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"control_id": "ctrl-1", "system_id": "sys-1"})
        ctx = _fixed_context(attestation_store_path=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_exception(self):
        cond = _make_condition(ConditionType.ATTESTATION_EXISTS, {"control_id": "ctrl-1", "system_id": "sys-1"})
        ctx = _fixed_context(attestation_store_path="/nonexistent/path/that/explodes")
        # Directory doesn't exist — scan won't find anything, returns unsatisfied (not raised)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertNotEqual(result.reason, "")


# ---------------------------------------------------------------------------
# ATTESTATION_NONEXPIRED
# ---------------------------------------------------------------------------

class TestAttestationNonexpired(unittest.TestCase):

    def _write_attestation(self, directory: str, control_id: str, system_id: str, window_end: str) -> None:
        data = {
            "attestation_id": "att-001",
            "control_id": control_id,
            "system_id": system_id,
            "window_start": PAST_TIME,
            "window_end": window_end,
        }
        fname = f"attestation_{control_id}_{system_id}.json"
        with open(os.path.join(directory, fname), "w") as f:
            json.dump(data, f)

    def test_satisfied_not_expired(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_attestation(tmpdir, "ctrl-1", "sys-1", FUTURE_TIME)
            cond = _make_condition(ConditionType.ATTESTATION_NONEXPIRED, {"control_id": "ctrl-1", "system_id": "sys-1"})
            ctx = _fixed_context(attestation_store_path=tmpdir)
            result = evaluator.evaluate(cond, ctx)
            self.assertTrue(result.satisfied)
            self.assertNotEqual(result.reason, "")

    def test_unsatisfied_expired(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write_attestation(tmpdir, "ctrl-1", "sys-1", PAST_TIME)
            cond = _make_condition(ConditionType.ATTESTATION_NONEXPIRED, {"control_id": "ctrl-1", "system_id": "sys-1"})
            ctx = _fixed_context(attestation_store_path=tmpdir)
            result = evaluator.evaluate(cond, ctx)
            self.assertFalse(result.satisfied)
            self.assertIn("expired", result.reason)

    def test_missing_params_raises(self):
        cond = _make_condition(ConditionType.ATTESTATION_NONEXPIRED, {"control_id": "ctrl-1"})
        ctx = _fixed_context(attestation_store_path="/some/path")
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_store_path_unsatisfied(self):
        cond = _make_condition(ConditionType.ATTESTATION_NONEXPIRED, {"control_id": "ctrl-1", "system_id": "sys-1"})
        ctx = _fixed_context(attestation_store_path=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_bad_window_end(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data = {
                "attestation_id": "att-001",
                "control_id": "ctrl-1",
                "system_id": "sys-1",
                "window_start": PAST_TIME,
                "window_end": "NOT_A_DATE",
            }
            fname = "attestation_ctrl-1_sys-1.json"
            with open(os.path.join(tmpdir, fname), "w") as f:
                json.dump(data, f)
            cond = _make_condition(ConditionType.ATTESTATION_NONEXPIRED, {"control_id": "ctrl-1", "system_id": "sys-1"})
            ctx = _fixed_context(attestation_store_path=tmpdir)
            result = evaluator.evaluate(cond, ctx)
            self.assertFalse(result.satisfied)
            self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# CONTROL_STATE_VALID
# ---------------------------------------------------------------------------

class TestControlStateValid(unittest.TestCase):

    def _mock_evaluator(self, passed: bool, reason: str = "test"):
        mock_ctrl_result = MagicMock()
        mock_ctrl_result.passed = passed
        mock_ctrl_result.reason = reason
        mock_eval = MagicMock()
        mock_eval.evaluate.return_value = mock_ctrl_result
        return mock_eval

    def test_satisfied(self):
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"control_id": "ctrl-1", "evaluation_context": '{"action": "run", "actor_id": "u1"}'}
        )
        ctx = _fixed_context(control_evaluator=self._mock_evaluator(True, "all good"))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)
        self.assertNotEqual(result.reason, "")

    def test_unsatisfied(self):
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"control_id": "ctrl-1", "evaluation_context": '{"action": "run", "actor_id": "u1"}'}
        )
        ctx = _fixed_context(control_evaluator=self._mock_evaluator(False, "failed"))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)

    def test_missing_control_id_raises(self):
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"evaluation_context": '{}'}
        )
        ctx = _fixed_context(control_evaluator=self._mock_evaluator(True))
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_missing_evaluation_context_raises(self):
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"control_id": "ctrl-1"}
        )
        ctx = _fixed_context(control_evaluator=self._mock_evaluator(True))
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_evaluator_unsatisfied(self):
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"control_id": "ctrl-1", "evaluation_context": '{}'}
        )
        ctx = _fixed_context(control_evaluator=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_query_exception(self):
        mock_eval = MagicMock()
        mock_eval.evaluate.side_effect = RuntimeError("database down")
        cond = _make_condition(
            ConditionType.CONTROL_STATE_VALID,
            {"control_id": "ctrl-1", "evaluation_context": '{}'}
        )
        ctx = _fixed_context(control_evaluator=mock_eval)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# ACTOR_ROLE_ASSIGNED
# ---------------------------------------------------------------------------

class TestActorRoleAssigned(unittest.TestCase):

    def _make_user(self, roles_values: list[str]):
        user = MagicMock()
        role_mocks = []
        for v in roles_values:
            r = MagicMock()
            r.value = v
            role_mocks.append(r)
        user.roles = role_mocks
        return user

    def _make_actor_store(self, user):
        store = MagicMock()
        store.get_user.return_value = user
        return store

    def test_satisfied(self):
        user = self._make_user(["compliance-officer", "admin"])
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1", "required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=self._make_actor_store(user))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)
        self.assertNotEqual(result.reason, "")

    def test_unsatisfied_role_not_present(self):
        user = self._make_user(["viewer"])
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1", "required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=self._make_actor_store(user))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)

    def test_unsatisfied_user_not_found(self):
        store = MagicMock()
        store.get_user.return_value = None
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1", "required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=store)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not found", result.reason)

    def test_missing_actor_id_raises(self):
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_missing_required_role_raises(self):
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1"}
        )
        ctx = _fixed_context(actor_store=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_actor_store_unsatisfied(self):
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1", "required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_query_exception(self):
        store = MagicMock()
        store.get_user.side_effect = ConnectionError("store unreachable")
        cond = _make_condition(
            ConditionType.ACTOR_ROLE_ASSIGNED,
            {"actor_id": "user-1", "required_role": "admin"}
        )
        ctx = _fixed_context(actor_store=store)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# ACTION_REVERSED
# ---------------------------------------------------------------------------

class TestActionReversed(unittest.TestCase):

    def _make_event_log(self, events: list):
        log = MagicMock()
        log.get_events.return_value = events
        return log

    def _make_event(self, event_type: str, action_id: str):
        evt = MagicMock()
        evt.event_type = event_type
        evt.payload = {"action_id": action_id}
        return evt

    def test_satisfied_reversal_found(self):
        evt = self._make_event("action_reversed", "act-001")
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        ctx = _fixed_context(event_log=self._make_event_log([evt]))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)
        self.assertNotEqual(result.reason, "")

    def test_unsatisfied_no_reversal(self):
        evt = self._make_event("rule_applied", "act-001")
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        ctx = _fixed_context(event_log=self._make_event_log([evt]))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)

    def test_unsatisfied_empty_log(self):
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        ctx = _fixed_context(event_log=self._make_event_log([]))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)

    def test_missing_action_id_raises(self):
        cond = _make_condition(ConditionType.ACTION_REVERSED, {})
        ctx = _fixed_context(event_log=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_event_log_unsatisfied(self):
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        ctx = _fixed_context(event_log=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_query_exception(self):
        log = MagicMock()
        log.get_events.side_effect = IOError("log file locked")
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        ctx = _fixed_context(event_log=log)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# FRAMEWORK_REGISTERED
# ---------------------------------------------------------------------------

class TestFrameworkRegistered(unittest.TestCase):

    def _make_framework(self, framework_id: str, expires_at=None):
        fw = MagicMock()
        fw.framework_id = framework_id
        fw.expires_at = expires_at
        return fw

    def _make_fw_store(self, framework):
        store = MagicMock()
        store.get_current.return_value = framework
        return store

    def test_satisfied_no_expiry(self):
        fw = self._make_framework("gdpr", expires_at=None)
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=self._make_fw_store(fw))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)
        self.assertNotEqual(result.reason, "")

    def test_satisfied_not_expired(self):
        fw = self._make_framework("gdpr", expires_at=FUTURE_TIME)
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=self._make_fw_store(fw))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)

    def test_unsatisfied_expired(self):
        fw = self._make_framework("gdpr", expires_at=PAST_TIME)
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=self._make_fw_store(fw))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("expired", result.reason)

    def test_unsatisfied_not_registered(self):
        store = MagicMock()
        store.get_current.return_value = None
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=store)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not registered", result.reason)

    def test_missing_framework_id_raises(self):
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_missing_system_id_raises(self):
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr"}
        )
        ctx = _fixed_context(framework_store=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_framework_store_unsatisfied(self):
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_query_exception(self):
        store = MagicMock()
        store.get_current.side_effect = RuntimeError("store unavailable")
        cond = _make_condition(
            ConditionType.FRAMEWORK_REGISTERED,
            {"framework_id": "gdpr", "system_id": "sys-1"}
        )
        ctx = _fixed_context(framework_store=store)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# ALGORITHM_COMPLIANT
# ---------------------------------------------------------------------------

class TestAlgorithmCompliant(unittest.TestCase):

    def _make_registry(self, algorithm_id: str, phase_value: str):
        from src.protocols.runtime.secrets_management.crypto_timeline import AlgorithmPhase
        record = MagicMock()
        record.phase_at.return_value = AlgorithmPhase(phase_value)
        registry = MagicMock()
        registry.get.return_value = record
        return registry

    def _make_registry_none(self):
        registry = MagicMock()
        registry.get.return_value = None
        return registry

    def test_satisfied_active(self):
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "AES-256-GCM"}
        )
        ctx = _fixed_context(algorithm_registry=self._make_registry("AES-256-GCM", "active"))
        result = evaluator.evaluate(cond, ctx)
        self.assertTrue(result.satisfied)
        self.assertIn("ACTIVE", result.reason)

    def test_unsatisfied_deprecated(self):
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "RSA-1024"}
        )
        ctx = _fixed_context(algorithm_registry=self._make_registry("RSA-1024", "deprecated"))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("deprecated", result.reason)

    def test_unsatisfied_forbidden(self):
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "MD5"}
        )
        ctx = _fixed_context(algorithm_registry=self._make_registry("MD5", "forbidden"))
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("forbidden", result.reason)

    def test_unsatisfied_algorithm_not_registered(self):
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "UNKNOWN-ALG"}
        )
        ctx = _fixed_context(algorithm_registry=self._make_registry_none())
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not registered", result.reason)

    def test_missing_algorithm_id_raises(self):
        cond = _make_condition(ConditionType.ALGORITHM_COMPLIANT, {})
        ctx = _fixed_context(algorithm_registry=MagicMock())
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_none_algorithm_registry_unsatisfied(self):
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "AES-256-GCM"}
        )
        ctx = _fixed_context(algorithm_registry=None)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("not configured", result.reason)

    def test_fail_closed_on_query_exception(self):
        registry = MagicMock()
        registry.get.side_effect = RuntimeError("registry failure")
        cond = _make_condition(
            ConditionType.ALGORITHM_COMPLIANT,
            {"algorithm_id": "AES-256-GCM"}
        )
        ctx = _fixed_context(algorithm_registry=registry)
        result = evaluator.evaluate(cond, ctx)
        self.assertFalse(result.satisfied)
        self.assertIn("evaluation failed", result.reason)


# ---------------------------------------------------------------------------
# Cross-cutting invariants
# ---------------------------------------------------------------------------

class TestCrossCuttingInvariants(unittest.TestCase):

    def test_unknown_condition_type_raises(self):
        """Passing an unregistered ConditionType-like value raises ConditionEvaluationError."""
        cond = MagicMock()
        cond.condition_type = "TOTALLY_UNKNOWN_TYPE"
        cond.condition_id = "cond-999"
        cond.parameters = {}
        ctx = _fixed_context()
        with self.assertRaises(ConditionEvaluationError):
            evaluator.evaluate(cond, ctx)

    def test_evaluated_at_always_populated(self):
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        log = MagicMock()
        log.get_events.return_value = []
        ctx = _fixed_context(event_log=log)
        result = evaluator.evaluate(cond, ctx)
        self.assertNotEqual(result.evaluated_at, "")
        self.assertIsNotNone(result.evaluated_at)

    def test_temporal_context_always_populated(self):
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        log = MagicMock()
        log.get_events.return_value = []
        ctx = _fixed_context(event_log=log)
        result = evaluator.evaluate(cond, ctx)
        self.assertNotEqual(result.temporal_context, "")
        self.assertIsNotNone(result.temporal_context)

    def test_reason_always_non_empty(self):
        """Verify reason is non-empty for satisfied, unsatisfied, and config-missing paths."""
        cases = [
            # ACTION_REVERSED unsatisfied (no event)
            (
                _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"}),
                _fixed_context(event_log=MagicMock(**{"get_events.return_value": []})),
            ),
            # ACTION_REVERSED config missing
            (
                _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"}),
                _fixed_context(event_log=None),
            ),
        ]
        for cond, ctx in cases:
            result = evaluator.evaluate(cond, ctx)
            self.assertNotEqual(result.reason, "", f"Empty reason for {cond.condition_type}")

    def test_current_time_uses_context_time(self):
        """Evaluator uses context.current_time for temporal fields when set."""
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        log = MagicMock()
        log.get_events.return_value = []
        ctx = ConditionContext(event_log=log, current_time=FIXED_TIME)
        result = evaluator.evaluate(cond, ctx)
        self.assertEqual(result.evaluated_at, FIXED_TIME)
        self.assertEqual(result.temporal_context, FIXED_TIME)

    def test_result_is_frozen(self):
        """ConditionEvaluationResult is immutable (frozen dataclass)."""
        cond = _make_condition(ConditionType.ACTION_REVERSED, {"action_id": "act-001"})
        log = MagicMock()
        log.get_events.return_value = []
        ctx = _fixed_context(event_log=log)
        result = evaluator.evaluate(cond, ctx)
        with self.assertRaises((AttributeError, TypeError)):
            result.satisfied = True  # type: ignore


if __name__ == "__main__":
    unittest.main()
