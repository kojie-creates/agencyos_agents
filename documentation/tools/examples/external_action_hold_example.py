"""
How external integrations use the hold seam (WQ-207).

An integration registers once at bind time by calling register_integration() with an ID,
a consequence window in seconds, and a rollback handler. When execution approaches a runtime
boundary, the caller invokes hold_external_action() with that ID and a human-readable description.
The call blocks until an external party confirms or denies the hold, or until the consequence
window expires and auto-deny fires. On confirm, hold_external_action() returns decision='confirmed'
and execution proceeds. On deny (explicit or timeout), the rollback handler is called automatically
and the hold returns decision='denied', allowing the caller to abort or compensate. Proof events
are emitted at each transition via a registered emit function, enabling audit trails without
modifying the runtime proof emitter.
"""

from __future__ import annotations

import sys
import threading
import time

# Add project root to path so runtime package is importable as a standalone script
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.protocols.runtime.admissibility.external_action_hold import ExternalActionHoldRegistry, ExternalActionHold


def _make_registry(emit_collector: list) -> ExternalActionHoldRegistry:
    """Return a fresh registry wired to a list-based emit collector."""
    registry = ExternalActionHoldRegistry()
    registry.set_emit_fn(lambda name, fields: emit_collector.append((name, fields)))
    return registry


def run_confirm_path() -> dict:
    """
    Confirm path: hold fires, external party confirms before timeout.
    Proof sequence: external_action_held -> external_action_confirmed
    """
    emitted = []
    rollback_calls = []

    def rollback(hold: ExternalActionHold) -> None:
        rollback_calls.append(hold.hold_id)

    registry = _make_registry(emitted)
    registry.register("example_confirm", consequence_window_seconds=5.0, rollback_fn=rollback)

    # Confirmer thread: waits briefly then confirms the active hold
    def _confirmer():
        time.sleep(0.05)
        with registry._lock:
            hold_ids = list(registry._active_holds.keys())
        if hold_ids:
            registry.confirm(hold_ids[0])

    t = threading.Thread(target=_confirmer, daemon=True)
    t.start()

    result = registry.hold("example_confirm", "write record to external CRM")
    t.join(timeout=2)

    return {
        "path": "confirm",
        "decision": result.decision,
        "skipped": result.skipped,
        "proof_events": [e[0] for e in emitted],
        "rollback_called": len(rollback_calls) > 0,
    }


def run_deny_path() -> dict:
    """
    Deny path: hold fires, external party explicitly denies.
    Proof sequence: external_action_held -> external_action_denied -> external_action_rolled_back
    Rollback handler is called.
    """
    emitted = []
    rollback_calls = []

    def rollback(hold: ExternalActionHold) -> None:
        rollback_calls.append(hold.hold_id)

    registry = _make_registry(emitted)
    registry.register("example_deny", consequence_window_seconds=5.0, rollback_fn=rollback)

    hold_ids_captured = []

    def _denier():
        time.sleep(0.05)
        with registry._lock:
            hold_ids_captured.extend(registry._active_holds.keys())
        if hold_ids_captured:
            registry.deny(hold_ids_captured[0])

    t = threading.Thread(target=_denier, daemon=True)
    t.start()

    result = registry.hold("example_deny", "send email via external provider")
    t.join(timeout=2)

    return {
        "path": "deny",
        "decision": result.decision,
        "skipped": result.skipped,
        "proof_events": [e[0] for e in emitted],
        "rollback_called": len(rollback_calls) > 0,
    }


def run_timeout_path() -> dict:
    """
    Timeout path: hold fires, nothing confirms within the consequence window.
    Auto-deny fires, rollback is called.
    Proof sequence: external_action_held -> external_action_denied (cause: timeout)
                    -> external_action_rolled_back
    """
    emitted = []
    rollback_calls = []

    def rollback(hold: ExternalActionHold) -> None:
        rollback_calls.append(hold.hold_id)

    registry = _make_registry(emitted)
    # Short window so test completes quickly
    registry.register("example_timeout", consequence_window_seconds=0.2, rollback_fn=rollback)

    # No confirmer — let it time out
    result = registry.hold("example_timeout", "push data to external warehouse")

    denied_event = next((e for e in emitted if e[0] == "external_action_denied"), None)
    timeout_reason = denied_event[1].get("reason") if denied_event else None

    return {
        "path": "timeout",
        "decision": result.decision,
        "skipped": result.skipped,
        "proof_events": [e[0] for e in emitted],
        "rollback_called": len(rollback_calls) > 0,
        "timeout_reason": timeout_reason,
    }


def main() -> None:
    print("=" * 60)
    print("External Action Hold Seam — Reference Integration Example")
    print("=" * 60)

    print("\n[1] CONFIRM PATH")
    confirm = run_confirm_path()
    print(f"    decision      : {confirm['decision']}")
    print(f"    skipped       : {confirm['skipped']}")
    print(f"    proof events  : {confirm['proof_events']}")
    print(f"    rollback called: {confirm['rollback_called']}")

    print("\n[2] DENY PATH")
    deny = run_deny_path()
    print(f"    decision      : {deny['decision']}")
    print(f"    skipped       : {deny['skipped']}")
    print(f"    proof events  : {deny['proof_events']}")
    print(f"    rollback called: {deny['rollback_called']}")

    print("\n[3] TIMEOUT PATH")
    timeout = run_timeout_path()
    print(f"    decision      : {timeout['decision']}")
    print(f"    skipped       : {timeout['skipped']}")
    print(f"    proof events  : {timeout['proof_events']}")
    print(f"    timeout reason: {timeout['timeout_reason']}")
    print(f"    rollback called: {timeout['rollback_called']}")

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    all_results = [confirm, deny, timeout]
    paths_ran = [r["path"] for r in all_results]
    print(f"  Paths ran       : {paths_ran}")
    print(f"  Confirm events  : {confirm['proof_events']}")
    print(f"  Deny events     : {deny['proof_events']}")
    print(f"  Timeout events  : {timeout['proof_events']}")
    print(f"  Rollback on deny   : {deny['rollback_called']}")
    print(f"  Rollback on timeout: {timeout['rollback_called']}")

    # Assertions — fail loudly if anything is wrong
    assert confirm["decision"] == "confirmed", "Confirm path must resolve confirmed"
    assert not confirm["rollback_called"], "Rollback must not fire on confirm"
    assert "external_action_held" in confirm["proof_events"]
    assert "external_action_confirmed" in confirm["proof_events"]

    assert deny["decision"] == "denied", "Deny path must resolve denied"
    assert deny["rollback_called"], "Rollback must fire on explicit deny"
    assert "external_action_held" in deny["proof_events"]
    assert "external_action_denied" in deny["proof_events"]

    assert timeout["decision"] == "denied", "Timeout path must resolve denied"
    assert timeout["rollback_called"], "Rollback must fire on timeout"
    assert timeout["timeout_reason"] == "timeout"
    assert "external_action_held" in timeout["proof_events"]
    assert "external_action_denied" in timeout["proof_events"]

    print("\nAll assertions passed.")


if __name__ == "__main__":
    main()
