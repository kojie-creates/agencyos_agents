"""
WQ-207 — Test suite for external_action_hold.py and execution_boundary_gate.py modifications.

Test cases:
  1. hold fires before boundary (hold blocks until event set)
  2. timeout auto-denies
  3. confirm proceeds
  4. rollback executes on deny
  5. standalone inert (unregistered integration_id = skipped=True, no threads)
  6. existing gate behavior unchanged (_wrap_handler still executes handler on confirmed proof)
  7. proof emission events (all four in correct order)
  8. rollback executes within consequence window on explicit deny
"""

from __future__ import annotations

import threading
import time
import unittest
from unittest.mock import MagicMock, patch

# Import from the new module directly for unit-level tests
from src.protocols.runtime.admissibility.external_action_hold import (
    ExternalActionHold,
    ExternalActionHoldRegistry,
    HoldResult,
    _HOLD_REGISTRY,
    hold_external_action,
    confirm_hold,
    deny_hold,
    register_integration,
    set_emit_fn,
)


def _fresh_registry() -> ExternalActionHoldRegistry:
    """Return a new, isolated registry for each test."""
    return ExternalActionHoldRegistry()


class TestHoldFires(unittest.TestCase):
    """Test 1: hold blocks until event is set."""

    def test_hold_blocks_until_resolved(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_a", consequence_window_seconds=5.0, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        results = []

        def _confirmer():
            # Wait briefly so hold() is already blocking
            time.sleep(0.05)
            # Find the active hold and confirm it
            with registry._lock:
                hold_ids = list(registry._active_holds.keys())
            self.assertEqual(len(hold_ids), 1)
            registry.confirm(hold_ids[0])

        t = threading.Thread(target=_confirmer, daemon=True)
        t.start()

        result = registry.hold("svc_a", "write to external db")
        t.join(timeout=2)

        self.assertFalse(result.skipped)
        self.assertEqual(result.decision, "confirmed")
        self.assertIsNotNone(result.hold_id)


class TestTimeoutAutoDenies(unittest.TestCase):
    """Test 2: held action is denied when consequence window expires."""

    def test_timeout_auto_denies(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_timeout", consequence_window_seconds=0.1, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        result = registry.hold("svc_timeout", "call external api")

        self.assertFalse(result.skipped)
        self.assertEqual(result.decision, "denied")
        # Rollback must have been called by auto_deny
        rollback.assert_called_once()


class TestConfirmProceeds(unittest.TestCase):
    """Test 3: explicit confirm resolves hold with 'confirmed'."""

    def test_confirm_resolves_hold(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_b", consequence_window_seconds=5.0, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        confirmed_hold_id = []

        def _worker():
            result = registry.hold("svc_b", "send notification")
            confirmed_hold_id.append((result.decision, result.hold_id))

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        time.sleep(0.05)

        with registry._lock:
            hold_ids = list(registry._active_holds.keys())
        self.assertEqual(len(hold_ids), 1)
        registry.confirm(hold_ids[0])

        t.join(timeout=2)

        self.assertEqual(len(confirmed_hold_id), 1)
        decision, _ = confirmed_hold_id[0]
        self.assertEqual(decision, "confirmed")
        # Rollback must NOT be called on confirm
        rollback.assert_not_called()


class TestRollbackExecutesOnDeny(unittest.TestCase):
    """Test 4: explicit deny triggers rollback handler."""

    def test_rollback_called_on_explicit_deny(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_c", consequence_window_seconds=5.0, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        deny_target = []

        def _worker():
            result = registry.hold("svc_c", "write file externally")
            deny_target.append(result)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        time.sleep(0.05)

        with registry._lock:
            hold_ids = list(registry._active_holds.keys())
        registry.deny(hold_ids[0])

        t.join(timeout=2)

        self.assertEqual(len(deny_target), 1)
        self.assertEqual(deny_target[0].decision, "denied")
        rollback.assert_called_once()
        # Rollback called with an ExternalActionHold
        call_arg = rollback.call_args[0][0]
        self.assertIsInstance(call_arg, ExternalActionHold)
        self.assertEqual(call_arg.integration_id, "svc_c")


class TestStandaloneInert(unittest.TestCase):
    """Test 5: unregistered integration_id returns skipped=True with zero side effects."""

    def test_unregistered_integration_skips(self):
        registry = _fresh_registry()
        # No registration for 'unknown_svc'
        result = registry.hold("unknown_svc", "some action")

        self.assertTrue(result.skipped)
        self.assertIsNone(result.decision)
        self.assertIsNone(result.hold_id)
        # No active holds created
        self.assertEqual(len(registry._active_holds), 0)

    def test_no_threads_started_when_skipped(self):
        """Verify no timer thread is spawned for unregistered integration."""
        registry = _fresh_registry()
        before = threading.active_count()
        result = registry.hold("ghost_svc", "action")
        after = threading.active_count()

        self.assertTrue(result.skipped)
        # Thread count must not increase
        self.assertEqual(before, after)


class TestExistingGateBehaviorUnchanged(unittest.TestCase):
    """Test 6: _wrap_handler still executes handler on confirmed execution proof."""

    def test_wrap_handler_executes_on_confirmed_proof(self):
        """The existing gate wraps handlers with execution proof checks.
        Importing external_action_hold must not break this."""
        from src.protocols.runtime.admissibility.execution_boundary_gate import _wrap_handler
        from pathlib import Path

        mock_handler = MagicMock(return_value="handler_output")
        mock_proof = MagicMock()
        mock_proof.state = "confirmed"
        mock_proof.detail = ""

        mock_app_state = MagicMock()
        app_state_ref = lambda: mock_app_state  # noqa: E731

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            return_value=mock_proof,
        ):
            wrapped = _wrap_handler(mock_handler, Path("/fake/state"), app_state_ref)
            output = wrapped({"key": "value"})

        mock_handler.assert_called_once_with({"key": "value"})
        self.assertEqual(output, "handler_output")

    def test_wrap_handler_blocks_on_denied_proof(self):
        """The existing gate must still fail-closed on non-confirmed proof."""
        from src.protocols.runtime.admissibility.execution_boundary_gate import _wrap_handler
        from pathlib import Path

        mock_handler = MagicMock(return_value="should_not_reach")
        mock_proof = MagicMock()
        mock_proof.state = "denied"
        mock_proof.detail = "test denial"

        mock_app_state = MagicMock()
        app_state_ref = lambda: mock_app_state  # noqa: E731

        with patch(
            "runtime.admissibility.execution_boundary_gate.run_execution_proof",
            return_value=mock_proof,
        ):
            wrapped = _wrap_handler(mock_handler, Path("/fake/state"), app_state_ref)
            output = wrapped({"key": "value"})

        mock_handler.assert_not_called()
        self.assertEqual(output, "")  # fail-closed sentinel


class TestProofEmissionEvents(unittest.TestCase):
    """Test 7: all four attestation events emitted in correct order with required fields."""

    def test_hold_confirm_emits_held_and_confirmed(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_emit", consequence_window_seconds=5.0, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        emitted = []
        registry.set_emit_fn(lambda name, fields: emitted.append((name, fields)))

        def _worker():
            registry.hold("svc_emit", "emit test action")

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        time.sleep(0.05)

        with registry._lock:
            hold_ids = list(registry._active_holds.keys())
        registry.confirm(hold_ids[0])
        t.join(timeout=2)

        event_names = [e[0] for e in emitted]
        self.assertIn("external_action_held", event_names)
        self.assertIn("external_action_confirmed", event_names)
        # held must come before confirmed
        self.assertLess(
            event_names.index("external_action_held"),
            event_names.index("external_action_confirmed"),
        )

        # Check held fields
        held_event = next(e for e in emitted if e[0] == "external_action_held")
        held_fields = held_event[1]
        self.assertIn("hold_id", held_fields)
        self.assertIn("integration_id", held_fields)
        self.assertIn("action_description", held_fields)
        self.assertIn("consequence_window_seconds", held_fields)
        self.assertIn("held_at", held_fields)
        self.assertEqual(held_fields["integration_id"], "svc_emit")

        # Check confirmed fields
        confirmed_event = next(e for e in emitted if e[0] == "external_action_confirmed")
        confirmed_fields = confirmed_event[1]
        self.assertIn("hold_id", confirmed_fields)
        self.assertIn("integration_id", confirmed_fields)
        self.assertIn("confirmed_at", confirmed_fields)

    def test_timeout_emits_denied_and_rolled_back(self):
        registry = _fresh_registry()
        rollback = MagicMock()
        registry.register("svc_emit_timeout", consequence_window_seconds=0.1, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        emitted = []
        registry.set_emit_fn(lambda name, fields: emitted.append((name, fields)))

        registry.hold("svc_emit_timeout", "timeout emit test")

        event_names = [e[0] for e in emitted]
        self.assertIn("external_action_held", event_names)
        self.assertIn("external_action_denied", event_names)
        self.assertIn("external_action_rolled_back", event_names)

        denied_event = next(e for e in emitted if e[0] == "external_action_denied")
        self.assertEqual(denied_event[1]["reason"], "timeout")
        self.assertIn("denied_at", denied_event[1])

        rolled_event = next(e for e in emitted if e[0] == "external_action_rolled_back")
        self.assertIn("rolled_back_at", rolled_event[1])


class TestRollbackWithinConsequenceWindow(unittest.TestCase):
    """Test 8: rollback completes before consequence window expires on explicit deny."""

    def test_rollback_completes_within_window(self):
        registry = _fresh_registry()
        rollback_completed_at = []

        def _rollback(hold: ExternalActionHold) -> None:
            rollback_completed_at.append(time.monotonic())

        window = 2.0
        registry.register("svc_rollback_window", consequence_window_seconds=window, rollback_fn=_rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        hold_started_at = time.monotonic()
        hold_ids_captured = []

        def _worker():
            result = registry.hold("svc_rollback_window", "test rollback window")
            return result

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        time.sleep(0.05)

        with registry._lock:
            hold_ids_captured = list(registry._active_holds.keys())
        registry.deny(hold_ids_captured[0])

        t.join(timeout=window + 1)

        self.assertEqual(len(rollback_completed_at), 1)
        elapsed = rollback_completed_at[0] - hold_started_at
        self.assertLess(
            elapsed,
            window,
            f"Rollback took {elapsed:.3f}s, must complete within window={window}s",
        )


if __name__ == "__main__":
    unittest.main()
