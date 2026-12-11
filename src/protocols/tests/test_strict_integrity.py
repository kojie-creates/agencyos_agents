#!/usr/bin/env python3
"""
Strict mode integrity test — WQ-053 validation.

Tests two paths:
  1. Normal path   — /help should pass cleanly (integrity status: pass)
  2. Forced mismatch — simulated command_name drift should block with
     blocked_stage="integrity_check_failed"

Run from innerlight_v_next/:
    python test_strict_integrity.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Ensure innerlight_v_next is on sys.path.
PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.protocols.runtime.router.host_router import HostRouter
from src.protocols.runtime.router.app_state import IntegrityResult, IntegritySnapshot


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

SEPARATOR = "-" * 60


def _make_router(integrity_mode: str = "strict") -> HostRouter:
    """Create a fresh HostRouter with no model executor (command-only)."""
    return HostRouter(
        PROJECT_ROOT,
        integrity_mode=integrity_mode,
    )


def _report(label: str, passed: bool, detail: str = "") -> None:
    status = "PASS ✓" if passed else "FAIL ✗"
    print(f"  [{status}] {label}")
    if detail:
        print(f"           {detail}")


# ---------------------------------------------------------------------------
# Test 1: Normal path — /help should pass cleanly
# ---------------------------------------------------------------------------

def test_normal_pass() -> bool:
    print(f"\n{SEPARATOR}")
    print("TEST 1 — Normal path: /help with integrity_mode='strict'")
    print(SEPARATOR)

    router = _make_router(integrity_mode="strict")
    result = router.route("/help")

    integrity = router.app_state.last_integrity_result

    checks = {
        "result is not None": result is not None,
        "not blocked by integrity": result.payload.get("blocked_stage") != "integrity_check_failed",
        "integrity result is set": integrity is not None,
        "integrity status is 'pass'": integrity is not None and integrity.status == "pass",
        "mismatch_fields is empty": integrity is not None and integrity.mismatch_fields == (),
        "approved command_name = '/help'": integrity is not None and integrity.approved.command_name == "/help",
        "outbound command_name = '/help'": integrity is not None and integrity.outbound.command_name == "/help",
        "outbound has response_hash": integrity is not None and integrity.outbound.response_hash is not None,
        "approved response_hash is None": integrity is not None and integrity.approved.response_hash is None,
    }

    all_passed = True
    for label, passed in checks.items():
        _report(label, passed)
        if not passed:
            all_passed = False

    print(f"\n  integrity_mode : {router.integrity_mode}")
    print(f"  status         : {integrity.status if integrity else 'none'}")
    print(f"  mismatch_fields: {list(integrity.mismatch_fields) if integrity else 'none'}")
    print(f"  blocked_stage  : {result.payload.get('blocked_stage', 'none')}")
    if integrity:
        print(f"  response_hash  : {integrity.outbound.response_hash[:16]}..." if integrity.outbound.response_hash else "  response_hash  : none")

    assert all_passed


# ---------------------------------------------------------------------------
# Test 2: Forced mismatch — simulated command_name drift should block
# ---------------------------------------------------------------------------

def test_forced_mismatch() -> bool:
    print(f"\n{SEPARATOR}")
    print("TEST 2 — Forced mismatch: command_name drift should block in strict mode")
    print(SEPARATOR)

    router = _make_router(integrity_mode="strict")

    # Monkey-patch _capture_integrity_snapshot so the outbound capture
    # returns a different command_name, simulating drift after approval.
    original_capture = router._capture_integrity_snapshot
    call_count = [0]

    def patched_capture(command_name: str, response_text: str | None = None) -> IntegritySnapshot:
        call_count[0] += 1
        if call_count[0] == 1:
            # First call = approved snapshot. Normal.
            return original_capture(command_name=command_name, response_text=response_text)
        else:
            # Second call = outbound snapshot. Simulate drift.
            return original_capture(
                command_name="/DRIFTED_COMMAND",
                response_text=response_text,
            )

    router._capture_integrity_snapshot = patched_capture  # type: ignore[method-assign]

    result = router.route("/help")

    integrity = router.app_state.last_integrity_result

    # Check the memory event was emitted (search route_log)
    mismatch_events = [
        e for e in router.route_log
        if e.get("event") == "router.integrity_mismatch"
    ]

    checks = {
        "result is not None": result is not None,
        "blocked by integrity check": result.payload.get("blocked_stage") == "integrity_check_failed",
        "integrity result is set": integrity is not None,
        "integrity status is 'fail'": integrity is not None and integrity.status == "fail",
        "'command_name' in mismatch_fields": integrity is not None and "command_name" in integrity.mismatch_fields,
        "approved command_name = '/help'": integrity is not None and integrity.approved.command_name == "/help",
        "outbound command_name = '/DRIFTED_COMMAND'": integrity is not None and integrity.outbound.command_name == "/DRIFTED_COMMAND",
        "memory event emitted": len(mismatch_events) > 0,
    }

    all_passed = True
    for label, passed in checks.items():
        _report(label, passed)
        if not passed:
            all_passed = False

    print(f"\n  integrity_mode : {router.integrity_mode}")
    print(f"  status         : {integrity.status if integrity else 'none'}")
    print(f"  mismatch_fields: {list(integrity.mismatch_fields) if integrity else 'none'}")
    print(f"  blocked_stage  : {result.payload.get('blocked_stage', 'none')}")
    print(f"  memory events  : {len(mismatch_events)} integrity_mismatch event(s)")

    assert all_passed


# ---------------------------------------------------------------------------
# Test 3: Skip path — conversation input produces status='skip', no block
# ---------------------------------------------------------------------------

def test_skip_path() -> bool:
    print(f"\n{SEPARATOR}")
    print("TEST 3 — Skip path: conversation input produces status='skip'")
    print(SEPARATOR)

    router = _make_router(integrity_mode="strict")
    result = router.route("hello, what is InnerLight?")

    integrity = router.app_state.last_integrity_result

    checks = {
        "result is not None": result is not None,
        "not blocked by integrity": result.payload.get("blocked_stage") != "integrity_check_failed",
        "integrity result is set": integrity is not None,
        "integrity status is 'skip'": integrity is not None and integrity.status == "skip",
        "mismatch_fields is empty": integrity is not None and integrity.mismatch_fields == (),
    }

    all_passed = True
    for label, passed in checks.items():
        _report(label, passed)
        if not passed:
            all_passed = False

    print(f"\n  mode   : {result.mode}")
    print(f"  status : {integrity.status if integrity else 'none'}")

    assert all_passed


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("InnerLight — Strict Mode Integrity Test")
    print("WQ-053: approved vs outbound state verification")
    print("=" * 60)

    results = {
        "test_normal_pass":    test_normal_pass(),
        "test_forced_mismatch": test_forced_mismatch(),
        "test_skip_path":      test_skip_path(),
    }

    print(f"\n{'=' * 60}")
    print("SUMMARY")
    print("=" * 60)

    all_passed = True
    for name, passed in results.items():
        status = "PASS ✓" if passed else "FAIL ✗"
        print(f"  [{status}] {name}")
        if not passed:
            all_passed = False

    print()
    if all_passed:
        print("  Overall: PASS — strict mode integrity check holds ✓")
    else:
        print("  Overall: FAIL — review failures above")

    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
