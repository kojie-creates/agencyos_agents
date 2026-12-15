"""
Tests for memory_store.session_events() — in-process session scoping (WQ-040).

Covers the four QA-required cases:
  1. First /verify in a session gets the why-label
  2. Second /verify in the same session does not
  3. First /verify in a new session (simulated) gets the label again
  4. Bounded retrieval horizon does not create false negatives or false positives
"""

from __future__ import annotations

import importlib
from unittest.mock import patch, MagicMock

from . import memory_store


def _reset_store(prior_events: list[dict] | None = None) -> None:
    """
    Reset _store and _session_start_index to simulate a fresh process start.

    If prior_events supplied, loads them as if they came from disk (prior session).
    New events appended after this call are treated as current-session events.
    """
    memory_store._store.clear()
    if prior_events:
        memory_store._store.extend(prior_events)
    memory_store._session_start_index = len(memory_store._store)


def _make_verify_event() -> dict:
    return {
        "what": "/verify executed and returned SYSTEM VERIFIED",
        "when": "2026-03-31T10:00:00+00:00",
        "why": "First verified proof of runtime behavioral correctness this session",
        "who": ["Router"],
        "where": "runtime/router/host_router.py",
        "how": "test path",
    }


def _make_other_event(n: int = 1) -> dict:
    return {
        "what": f"some other event {n}",
        "when": f"2026-03-31T0{n}:00:00+00:00",
        "why": f"reason {n}",
        "who": ["Router"],
        "where": "test/location",
        "how": f"test path {n}",
    }


# ---------------------------------------------------------------------------
# Case 1: first /verify in a session → label should be applied
# ---------------------------------------------------------------------------

def test_case1_first_verify_in_session_not_already_verified():
    """No prior /verify in current session → already_verified is False → label applied."""
    _reset_store()

    result = any(
        "/verify" in (e.get("what") or "")
        for e in memory_store.session_events()
    )
    assert result is False, "First /verify in session must not be suppressed"


# ---------------------------------------------------------------------------
# Case 2: second /verify in same session → label must be suppressed
# ---------------------------------------------------------------------------

def test_case2_second_verify_in_same_session_already_verified():
    """After one /verify appended this session → already_verified is True → label suppressed."""
    _reset_store()

    # Simulate first /verify being written this session
    verify_event = _make_verify_event()
    memory_store._store.append(verify_event)  # append directly, bypassing validation for test

    result = any(
        "/verify" in (e.get("what") or "")
        for e in memory_store.session_events()
    )
    assert result is True, "Second /verify in same session must be suppressed"


# ---------------------------------------------------------------------------
# Case 3: first /verify in new session after prior session had /verify
# ---------------------------------------------------------------------------

def test_case3_first_verify_in_new_session_not_suppressed_by_prior():
    """Prior session /verify exists on disk — new session starts — label must NOT be suppressed."""
    prior_verify = _make_verify_event()
    _reset_store(prior_events=[prior_verify])

    # No new events appended this session yet
    result = any(
        "/verify" in (e.get("what") or "")
        for e in memory_store.session_events()
    )
    assert result is False, (
        "First /verify in new session must not be suppressed by prior session events"
    )


# ---------------------------------------------------------------------------
# Case 4: bounded retrieval does not create false negatives or false positives
# ---------------------------------------------------------------------------

def test_case4_many_prior_session_events_no_false_suppression():
    """Even with 25 prior-session events (exceeding Tier 2 cap), no false suppression."""
    prior_events = [_make_other_event(i) for i in range(1, 24)]
    prior_events.append(_make_verify_event())  # prior session /verify at position 24
    _reset_store(prior_events=prior_events)

    result = any(
        "/verify" in (e.get("what") or "")
        for e in memory_store.session_events()
    )
    assert result is False, (
        "Prior session /verify beyond Tier 2 cap must not cause false suppression"
    )


def test_case4b_current_session_verify_found_regardless_of_prior_volume():
    """Current session /verify is found even when store has many prior-session events."""
    prior_events = [_make_other_event(i) for i in range(1, 24)]
    prior_events.append(_make_verify_event())  # prior session /verify
    _reset_store(prior_events=prior_events)

    # Append a /verify in the current session
    current_verify = _make_verify_event()
    memory_store._store.append(current_verify)

    result = any(
        "/verify" in (e.get("what") or "")
        for e in memory_store.session_events()
    )
    assert result is True, (
        "Current session /verify must be detected regardless of prior session volume"
    )
