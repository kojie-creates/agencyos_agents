"""
WQ-213 — Integration tests for the external action hold seam (WQ-207).

Uses isolated ExternalActionHoldRegistry instances. Does not depend on
global state from the example script.
"""

from __future__ import annotations

import threading
import time
import unittest

from src.protocols.runtime.admissibility.external_action_hold import (
    ExternalActionHold,
    ExternalActionHoldRegistry,
)


def _fresh_registry(emitted: list | None = None) -> ExternalActionHoldRegistry:
    registry = ExternalActionHoldRegistry()
    if emitted is not None:
        registry.set_emit_fn(lambda name, fields: emitted.append((name, fields)))
    return registry


def _noop_rollback(hold: ExternalActionHold) -> None:
    pass


class TestConfirmPathEmitsHeldAndConfirmed(unittest.TestCase):
    """Test 1: confirm path produces held then confirmed proof events in order."""

    def test_confirm_path_emits_held_and_confirmed(self):
        emitted = []
        registry = _fresh_registry(emitted)
        registry.register("integ_confirm", consequence_window_seconds=5.0, rollback_fn=_noop_rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        def _confirmer():
            time.sleep(0.05)
            with registry._lock:
                hold_ids = list(registry._active_holds.keys())
            if hold_ids:
                registry.confirm(hold_ids[0])

        t = threading.Thread(target=_confirmer, daemon=True)
        t.start()
        result = registry.hold("integ_confirm", "test confirm action")
        t.join(timeout=2)

        event_names = [e[0] for e in emitted]
        self.assertIn("external_action_held", event_names)
        self.assertIn("external_action_confirmed", event_names)
        self.assertLess(
            event_names.index("external_action_held"),
            event_names.index("external_action_confirmed"),
            "external_action_held must precede external_action_confirmed",
        )
        self.assertEqual(result.decision, "confirmed")
        self.assertFalse(result.skipped)


class TestDenyPathEmitsHeldAndDenied(unittest.TestCase):
    """Test 2: deny path produces held then denied proof events."""

    def test_deny_path_emits_held_and_denied(self):
        emitted = []
        registry = _fresh_registry(emitted)
        registry.register("integ_deny", consequence_window_seconds=5.0, rollback_fn=_noop_rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        def _denier():
            time.sleep(0.05)
            with registry._lock:
                hold_ids = list(registry._active_holds.keys())
            if hold_ids:
                registry.deny(hold_ids[0])

        t = threading.Thread(target=_denier, daemon=True)
        t.start()
        result = registry.hold("integ_deny", "test deny action")
        t.join(timeout=2)

        event_names = [e[0] for e in emitted]
        self.assertIn("external_action_held", event_names)
        self.assertIn("external_action_denied", event_names)
        self.assertLess(
            event_names.index("external_action_held"),
            event_names.index("external_action_denied"),
            "external_action_held must precede external_action_denied",
        )
        self.assertEqual(result.decision, "denied")
        self.assertFalse(result.skipped)


class TestDenyPathCallsRollback(unittest.TestCase):
    """Test 3: rollback handler is called on explicit deny."""

    def test_deny_path_calls_rollback(self):
        rollback_calls = []

        def rollback(hold: ExternalActionHold) -> None:
            rollback_calls.append(hold.hold_id)

        registry = _fresh_registry()
        registry.register("integ_deny_rb", consequence_window_seconds=5.0, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        def _denier():
            time.sleep(0.05)
            with registry._lock:
                hold_ids = list(registry._active_holds.keys())
            if hold_ids:
                registry.deny(hold_ids[0])

        t = threading.Thread(target=_denier, daemon=True)
        t.start()
        result = registry.hold("integ_deny_rb", "test rollback on deny")
        t.join(timeout=2)

        self.assertEqual(result.decision, "denied")
        self.assertEqual(len(rollback_calls), 1, "Rollback must be called exactly once on deny")
        # hold_id in rollback call must match the result
        self.assertEqual(rollback_calls[0], result.hold_id)


class TestTimeoutAutoDenies(unittest.TestCase):
    """Test 4: nothing confirms within window — auto-deny fires and rollback is called."""

    def test_timeout_auto_denies(self):
        rollback_calls = []

        def rollback(hold: ExternalActionHold) -> None:
            rollback_calls.append(hold.hold_id)

        emitted = []
        registry = _fresh_registry(emitted)
        # Very short window — no confirmer thread
        registry.register("integ_timeout", consequence_window_seconds=0.1, rollback_fn=rollback, consequence_owner="engineering", accountable_role="architect", ownership_basis="test harness binding")

        result = registry.hold("integ_timeout", "test auto-deny on timeout")

        self.assertFalse(result.skipped)
        self.assertEqual(result.decision, "denied")
        self.assertEqual(len(rollback_calls), 1, "Rollback must be called on timeout")

        event_names = [e[0] for e in emitted]
        self.assertIn("external_action_denied", event_names)
        denied_event = next(e for e in emitted if e[0] == "external_action_denied")
        self.assertEqual(denied_event[1]["reason"], "timeout")


class TestNoHoldWhenUnregistered(unittest.TestCase):
    """Test 5: unknown integration_id skips hold — no proof events, skipped=True."""

    def test_no_hold_when_unregistered(self):
        emitted = []
        registry = _fresh_registry(emitted)
        # Deliberately do NOT register "unknown_integ"

        result = registry.hold("unknown_integ", "some boundary-crossing action")

        self.assertTrue(result.skipped)
        self.assertIsNone(result.decision)
        self.assertIsNone(result.hold_id)
        self.assertEqual(len(emitted), 0, "No proof events must be emitted for unregistered integration")
        self.assertEqual(len(registry._active_holds), 0, "No active holds must be created")


if __name__ == "__main__":
    unittest.main()
