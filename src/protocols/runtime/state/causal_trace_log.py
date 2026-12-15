"""
Decision Trace Retrieval API — WQ-241.

Append-only persistent log for causal trace events (WQ-198 / causal_trace_schema.md).
Storage: runtime_state/causal_trace.jsonl — one JSON record per line.
No update, no delete. Schema is read-only projection of TraceEvent records.

Design decisions:
  - Append-only: traces are written once per turn on TraceEmitter.reset()
  - On startup, reloads all trace records into the in-memory registry so traces
    survive server restarts (idempotent — caller is always the same process)
  - Fire-and-forget: the turn must proceed even if trace logging fails
  - Thread-unsafe: turns are synchronous in the single-worker FastAPI server
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_LOG_FILENAME = "causal_trace.jsonl"


def _default_log_path() -> Path:
    root = os.environ.get("INNERLIGHT_ROOT", "")
    if root:
        return Path(root) / "runtime_state" / _LOG_FILENAME
    return Path(__file__).resolve().parents[2] / "runtime_state" / _LOG_FILENAME


@dataclass(frozen=True)
class CausalTraceRecord:
    """
    Persistent trace record matching TraceEvent fields from causal_trace_schema.md.

    Fields:
        trace_id:     str   — trace_{turn_number}_{sequence}
        turn_number:  int
        sequence:     int   — monotonic within turn (1-indexed)
        timestamp:    str   — ISO8601 UTC
        event_type:   str   — from EVENT_TYPES
        actor:        str   — component that produced the transition
        input_state:  dict  — state at transition entry
        output_state: dict  — state at transition exit
        verdict:      str   — pass | block | error | degrade
        cause:           str | None — failure cause label, null when verdict=pass
        rule_version_id: str | None — references versioned rule registry (WQ-257);
                         null outside rule evaluation context or for legacy traces
    """

    trace_id: str
    turn_number: int
    sequence: int
    timestamp: str
    event_type: str
    actor: str
    input_state: dict
    output_state: dict
    verdict: str
    cause: str | None
    rule_version_id: Optional[str] = None


# ---------------------------------------------------------------------------
# Module-level registry (reloaded from disk on startup)
# ---------------------------------------------------------------------------

# trace_id → list of CausalTraceRecord, ordered by sequence
_trace_by_id: dict[str, list[CausalTraceRecord]] = {}
# turn_number → list of trace_ids for that turn
_trace_ids_by_turn: dict[int, list[str]] = {}

_LOG_PATH: Path | None = None


def _log_path() -> Path:
    global _LOG_PATH
    if _LOG_PATH is None:
        _LOG_PATH = _default_log_path()
    return _LOG_PATH


# ---------------------------------------------------------------------------
# Startup reload
# ---------------------------------------------------------------------------

def _reload() -> None:
    """Reload all trace records from the JSONL log into the in-memory registry."""
    _trace_by_id.clear()
    _trace_ids_by_turn.clear()
    p = _log_path()
    if not p.exists():
        return
    with open(p, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = CausalTraceRecord(**json.loads(line))
            if rec.trace_id not in _trace_by_id:
                _trace_by_id[rec.trace_id] = []
            _trace_by_id[rec.trace_id].append(rec)
            if rec.turn_number not in _trace_ids_by_turn:
                _trace_ids_by_turn[rec.turn_number] = []
            if rec.trace_id not in _trace_ids_by_turn[rec.turn_number]:
                _trace_ids_by_turn[rec.turn_number].append(rec.trace_id)


# Reload on module import so traces are available immediately after server start.
_reload()


# ---------------------------------------------------------------------------
# Write path (called by TraceEmitter.reset())
# ---------------------------------------------------------------------------

def append_trace_events(events: list[dict[str, Any]]) -> None:
    """
    Append trace events to the persistent JSONL log.

    Args:
        events: List of event dicts with keys matching CausalTraceRecord fields
                (as produced by TraceEvent.__dict__ or asdict()).

    Fire-and-forget: errors are logged but do not propagate — the turn must proceed.
    """
    p = _log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(p, "a", encoding="utf-8") as fh:
            for ev in events:
                rec = CausalTraceRecord(
                    trace_id=str(ev.get("trace_id", "")),
                    turn_number=int(ev.get("turn_number", 0)),
                    sequence=int(ev.get("sequence", 0)),
                    timestamp=str(ev.get("timestamp", "")),
                    event_type=str(ev.get("event_type", "")),
                    actor=str(ev.get("actor", "")),
                    input_state=dict(ev.get("input_state", {})),
                    output_state=dict(ev.get("output_state", {})),
                    verdict=str(ev.get("verdict", "")),
                    cause=ev.get("cause"),
                    rule_version_id=ev.get("rule_version_id"),
                )
                fh.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")
                # Update in-memory registry
                if rec.trace_id not in _trace_by_id:
                    _trace_by_id[rec.trace_id] = []
                _trace_by_id[rec.trace_id].append(rec)
                if rec.turn_number not in _trace_ids_by_turn:
                    _trace_ids_by_turn[rec.turn_number] = []
                if rec.trace_id not in _trace_ids_by_turn[rec.turn_number]:
                    _trace_ids_by_turn[rec.turn_number].append(rec.trace_id)
    except Exception:
        # Fire-and-forget: never block the execution path.
        pass


# ---------------------------------------------------------------------------
# Query path (read-only)
# ---------------------------------------------------------------------------

def get_trace_events(
    turn_number: int | None = None,
    trace_id: str | None = None,
) -> list[CausalTraceRecord]:
    """
    Retrieve causal trace events ordered by sequence.

    At least one filter must be provided.

    Args:
        turn_number: Return all events for this turn number.
        trace_id:    Return all events for this trace_id.

    Returns:
        List of CausalTraceRecord ordered by sequence ascending.
        Empty list if no matching events found.
    """
    if turn_number is None and trace_id is None:
        return []

    if trace_id is not None:
        records = _trace_by_id.get(trace_id, [])
        return sorted(records, key=lambda r: r.sequence)

    # turn_number filter
    trace_ids = _trace_ids_by_turn.get(turn_number, [])
    all_records: list[CausalTraceRecord] = []
    for tid in trace_ids:
        all_records.extend(_trace_by_id.get(tid, []))
    return sorted(all_records, key=lambda r: r.sequence)


def get_first_failure(
    turn_number: int | None = None,
    trace_id: str | None = None,
) -> CausalTraceRecord | None:
    """
    Return the first trace event with a non-pass verdict.

    Returns None if all events pass or no matching events exist.

    Per causal_trace_schema.md Section 4.3 — the first non-pass event
    identifies the causal break; sequence is a total order so it is unambiguous.
    """
    events = get_trace_events(turn_number=turn_number, trace_id=trace_id)
    for ev in events:
        if ev.verdict != "pass":
            return ev
    return None
