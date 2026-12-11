"""Regression tests for ImmutableEventLog hash-chain defects (found by review)."""
import json
import pytest
from datetime import datetime, timezone, timedelta

import runtime.state.immutable_event_log as iel
from runtime.state.immutable_event_log import ImmutableEventLog, EventRecord
from runtime.state.integrity_breach_handler import get_breach_handler
from runtime.state.chain_verifier import ChainVerifier

KW = dict(region="EU", jurisdiction="EU", ai_system_id="test-sys")


@pytest.fixture(autouse=True)
def _reset_breach():
    bh = get_breach_handler()
    bh._breached = False
    bh._breach_record = None
    yield
    bh._breached = False
    bh._breach_record = None


@pytest.fixture
def log(tmp_path):
    return ImmutableEventLog(tmp_path / "log.jsonl")


def _rows(log):
    return [json.loads(l) for l in open(log._log_path, encoding="utf-8") if l.strip()]


def test_baseline_append_chain_ok(log):
    for i in range(3):
        log.append_event("t1", 1, i + 1, "system_log", {"i": i}, **KW)
    assert log.audit_integrity().passed


def test_defect2_co_create_must_be_chained(log):
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, **KW)
    trace_ev = EventRecord(
        event_id="e-trace", trace_id="t1", turn_number=1, sequence=2,
        event_type="system_log", payload={"x": 1},
        timestamp=datetime.now(timezone.utc).isoformat(),
        region="EU", jurisdiction="EU", ai_system_id="test-sys",
    )
    log.co_create_governance_decision(
        [trace_ev],
        {"trace_id": "t1", "turn_number": 1, "governance_action": "a",
         "binding_invariant": "b", "authoritative_artifact": "c",
         "created_at": datetime.now(timezone.utc).isoformat()},
    )
    rows = _rows(log)
    assert all(r["entry_hash"] and r["entry_signature"] and r["public_key"] for r in rows)
    assert log.audit_integrity().passed


def test_defect3_verify_append_matches_write_path(log):
    for i in range(3):
        log.append_event("t1", 1, i + 1, "system_log", {"i": i}, **KW)
    v = ChainVerifier()
    v._last_sequence = 0  # sequences start at 1 in this fixture
    for r in _rows(log):
        ok, why = v.verify_append(
            r["event_id"], r["trace_id"], r["turn_number"], r["sequence"],
            r["event_type"], r["payload"], r["timestamp"], r["prev_hash"],
            r["entry_hash"], r["entry_signature"], r["public_key"],
            region=r.get("region") or "", jurisdiction=r.get("jurisdiction") or "",
            ai_system_id=r.get("ai_system_id") or "",
        )
        assert ok, why


def test_defect4_clock_rollback_not_a_breach(tmp_path, monkeypatch):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    stamps = iter([base + timedelta(seconds=10), base, base + timedelta(seconds=20)])

    class FakeDT:
        @staticmethod
        def now(tz=None):
            return next(stamps)

    monkeypatch.setattr(iel, "datetime", FakeDT)
    log = ImmutableEventLog(tmp_path / "log.jsonl")
    for i in range(3):
        log.append_event("t1", 1, i + 1, "system_log", {"i": i}, **KW)
    assert log.audit_integrity().passed


def test_defect5_append_does_not_reparse_whole_log(log, monkeypatch):
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, **KW)
    calls = {"n": 0}
    orig = log._read_all_ordered

    def counting():
        calls["n"] += 1
        return orig()

    monkeypatch.setattr(log, "_read_all_ordered", counting)
    log.append_event("t1", 1, 2, "system_log", {"i": 1}, **KW)
    assert calls["n"] == 0


@pytest.mark.xfail(reason="KNOWN GAP: stratum/session_id/session_window not in hash canonical form", strict=False)
def test_known_gap_unhashed_fields_tamper_detected(log):
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, stratum="runtime", **KW)
    rows = _rows(log)
    rows[0]["stratum"] = "TAMPERED"
    with open(log._log_path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    from runtime.state.integrity_breach_handler import EventLogIntegrityError
    with pytest.raises(EventLogIntegrityError):
        ImmutableEventLog(log._log_path).audit_integrity()
