"""Tests for the stratum field added to EventRecord (WQ-UNI-295.1)."""

from __future__ import annotations

import json
from dataclasses import asdict, fields

from src.protocols.runtime.state.immutable_event_log import EventRecord


def _base_kwargs() -> dict:
    return {
        "event_id": "evt-1",
        "trace_id": "trace-1",
        "turn_number": 1,
        "sequence": 0,
        "event_type": "test_event",
        "payload": {"k": "v"},
        "timestamp": "2026-04-20T00:00:00Z",
        "ai_system_id": "ai-sys-1",
    }


def test_stratum_field_exists_on_event_record():
    names = {f.name for f in fields(EventRecord)}
    assert "stratum" in names


def test_stratum_defaults_to_none_when_omitted():
    rec = EventRecord(**_base_kwargs())
    assert rec.stratum is None


def test_stratum_can_be_set_explicitly():
    rec = EventRecord(**_base_kwargs(), stratum="dispatch")
    assert rec.stratum == "dispatch"


def test_stratum_accepts_all_three_values():
    for value in ("dispatch", "runtime", "witness"):
        rec = EventRecord(**_base_kwargs(), stratum=value)
        assert rec.stratum == value


def test_legacy_jsonl_without_stratum_loads_cleanly():
    """Backward compatibility: existing logs have no 'stratum' key."""
    legacy_line = json.dumps(_base_kwargs())
    parsed = json.loads(legacy_line)
    rec = EventRecord(**parsed)
    assert rec.stratum is None
    # ai_system_id preserved
    assert rec.ai_system_id == "ai-sys-1"


def test_asdict_serializes_stratum():
    rec = EventRecord(**_base_kwargs(), stratum="dispatch")
    d = asdict(rec)
    assert d["stratum"] == "dispatch"


def test_existing_fields_unchanged():
    """Ensure the 295.1 edit added only 'stratum' — no other field surgery."""
    expected_superset = {
        "event_id", "trace_id", "turn_number", "sequence", "event_type",
        "payload", "timestamp", "prev_hash", "entry_hash", "entry_signature",
        "public_key", "region", "jurisdiction", "ai_system_id", "stratum",
        "session_window", "session_id",
    }
    actual = {f.name for f in fields(EventRecord)}
    assert actual == expected_superset
