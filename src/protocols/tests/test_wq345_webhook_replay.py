"""
Tests for WQ-345: Webhook Replay Attack Protection.

Coverage:
1. WebhookReplayDecision dataclass fields
2. check() accepts fresh event within timestamp window
3. check() rejects duplicate event_id via NormalizedEventStore.is_duplicate()
4. check() rejects event with timestamp outside window (too old)
5. check() rejects event with unparseable timestamp
6. is_duplicate() returns False for never-seen event_id
7. is_duplicate() returns True after event registered
8. Durable JSONL storage is written on registration
9. WebhookReplayGuard exports via runtime.evidence
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.protocols.runtime.evidence.webhook_replay_guard import (
    WebhookReplayDecision,
    WebhookReplayGuard,
    WEBHOOK_REPLAY_WINDOW_SECONDS,
    WEBHOOK_REPLAY_TOLERANCE_SECONDS,
)
from src.protocols.runtime.evidence.store import NormalizedEventStore


def _now_ts() -> str:
    """Return current UTC timestamp as ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _past_ts(seconds_ago: int) -> str:
    """Return a UTC timestamp N seconds in the past."""
    dt = datetime.now(timezone.utc).replace(microsecond=0)
    dt = datetime.fromtimestamp(dt.timestamp() - seconds_ago, tz=timezone.utc)
    return dt.isoformat()


# ---------------------------------------------------------------------------
# 1. WebhookReplayDecision dataclass fields
# ---------------------------------------------------------------------------

def test_decision_accept():
    d = WebhookReplayDecision(event_id="evt-1", accepted=True, reason="")
    assert d.event_id == "evt-1"
    assert d.accepted is True
    assert d.reason == ""


def test_decision_reject_duplicate():
    d = WebhookReplayDecision(event_id="evt-dup", accepted=False, reason="duplicate event ID")
    assert d.accepted is False
    assert d.reason == "duplicate event ID"


def test_decision_reject_timestamp():
    d = WebhookReplayDecision(event_id="evt-old", accepted=False, reason="timestamp outside allowed window")
    assert d.accepted is False
    assert d.reason == "timestamp outside allowed window"


# ---------------------------------------------------------------------------
# 2. check() accepts fresh event within timestamp window
# ---------------------------------------------------------------------------

def test_check_accepts_fresh_event(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    guard_path = tmp_path / "webhook_replay_guard.jsonl"
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=guard_path,
        window_seconds=300,
        tolerance_seconds=30,
    )

    event_id = f"webhook-{uuid.uuid4()}"
    occurred_at = _now_ts()

    decision = guard.check(event_id, occurred_at)
    assert decision.accepted is True
    assert decision.event_id == event_id
    assert decision.reason == ""


# ---------------------------------------------------------------------------
# 3. check() rejects duplicate event_id via NormalizedEventStore.is_duplicate()
# ---------------------------------------------------------------------------

def test_check_rejects_duplicate(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    guard_path = tmp_path / "webhook_replay_guard.jsonl"
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=guard_path,
    )

    event_id = f"dup-{uuid.uuid4()}"
    occurred_at = _now_ts()

    # First call accepted
    d1 = guard.check(event_id, occurred_at)
    assert d1.accepted is True

    # Second call rejected via NormalizedEventStore.is_duplicate()
    d2 = guard.check(event_id, occurred_at)
    assert d2.accepted is False
    assert d2.reason == "duplicate event ID"


# ---------------------------------------------------------------------------
# 4. check() rejects event with timestamp outside window (too old)
# ---------------------------------------------------------------------------

def test_check_rejects_stale_event(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=tmp_path / "webhook_replay_guard.jsonl",
        window_seconds=300,
        tolerance_seconds=30,
    )

    # Event timestamp is 600 seconds in the past — outside 300s window
    old_ts = _past_ts(600)
    event_id = f"stale-{uuid.uuid4()}"

    decision = guard.check(event_id, old_ts)
    assert decision.accepted is False
    assert decision.reason == "timestamp outside allowed window"


# ---------------------------------------------------------------------------
# 5. check() rejects event with unparseable timestamp
# ---------------------------------------------------------------------------

def test_check_rejects_unparseable_timestamp(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=tmp_path / "webhook_replay_guard.jsonl",
    )

    decision = guard.check(f"bad-ts-{uuid.uuid4()}", "not-a-timestamp")
    assert decision.accepted is False
    assert decision.reason == "timestamp outside allowed window"


# ---------------------------------------------------------------------------
# 6. is_duplicate() returns False for never-seen event_id
# ---------------------------------------------------------------------------

def test_is_duplicate_false_for_new_event(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=tmp_path / "webhook_replay_guard.jsonl",
    )
    assert guard.is_duplicate(f"never-seen-{uuid.uuid4()}") is False


# ---------------------------------------------------------------------------
# 7. is_duplicate() returns True after event registered
# ---------------------------------------------------------------------------

def test_is_duplicate_true_after_register(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    guard_path = tmp_path / "webhook_replay_guard.jsonl"
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=guard_path,
    )

    event_id = f"reg-{uuid.uuid4()}"
    occurred_at = _now_ts()

    guard.check(event_id, occurred_at)
    assert guard.is_duplicate(event_id) is True


# ---------------------------------------------------------------------------
# 8. Durable JSONL storage is written on registration
# ---------------------------------------------------------------------------

def test_durable_jsonl_written(tmp_path):
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    store_path = tmp_path / "evidence_store.jsonl"
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=store_path,
    )
    guard_path = tmp_path / "webhook_replay_guard.jsonl"
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=guard_path,
    )

    event_id = f"durable-{uuid.uuid4()}"
    guard.check(event_id, _now_ts())

    assert guard_path.exists()
    records = [json.loads(l) for l in guard_path.read_text().splitlines() if l.strip()]
    assert len(records) == 1
    assert records[0]["event_id"] == event_id


# ---------------------------------------------------------------------------
# 9. WebhookReplayGuard exports via runtime.evidence
# ---------------------------------------------------------------------------

def test_exports_from_runtime_evidence():
    from src.protocols.runtime.evidence import WebhookReplayGuard as ImportedGuard
    from src.protocols.runtime.evidence import WebhookReplayDecision as ImportedDecision
    assert ImportedGuard is WebhookReplayGuard
    assert ImportedDecision is WebhookReplayDecision


# ---------------------------------------------------------------------------
# Success-criteria validation
# ---------------------------------------------------------------------------

def test_replay_attack_cannot_trigger_duplicate_action(tmp_path):
    """
    WQ-345 success criteria: Replay attacks cannot trigger duplicate actions.

    Simulate a replay attack: attacker replays the same event_id multiple times.
    Only the first should be accepted; subsequent replays must be rejected.
    """
    mock_log = MagicMock()
    mock_resolver = MagicMock(return_value=[])
    event_store = NormalizedEventStore(
        event_log=mock_log,
        causal_trace_resolver=mock_resolver,
        store_path=tmp_path / "evidence_store.jsonl",
    )
    guard = WebhookReplayGuard(
        event_store=event_store,
        store_path=tmp_path / "webhook_replay_guard.jsonl",
    )

    attacker_event_id = f"attacker-{uuid.uuid4()}"
    attacker_ts = _now_ts()

    # First attempt: legitimate — accepted
    d1 = guard.check(attacker_event_id, attacker_ts)
    assert d1.accepted is True

    # Replay attempt 1: rejected as duplicate
    d2 = guard.check(attacker_event_id, attacker_ts)
    assert d2.accepted is False
    assert d2.reason == "duplicate event ID"

    # Replay attempt 2: also rejected
    d3 = guard.check(attacker_event_id, attacker_ts)
    assert d3.accepted is False

    # Only one action should have been registered
    with open(tmp_path / "webhook_replay_guard.jsonl") as fh:
        lines = [l.strip() for l in fh if l.strip()]
    assert len(lines) == 1
