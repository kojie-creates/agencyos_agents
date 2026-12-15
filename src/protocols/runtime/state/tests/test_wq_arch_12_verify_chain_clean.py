"""
WQ-ARCH-12 — chain_verifier.verify_chain on a REAL ImmutableEventLog chain.

Regression coverage for the two bugs that let a CLEAN chain false-fail:
  1. verify_chain's verify_entry(...) call omitted ai_system_id (the write path
     includes it in entry_hash) → recomputed a different hash → false mismatch.
  2. verify_chain used dict .get() but _read_all_ordered() yields EventRecord
     frozen dataclasses (no .get()) → AttributeError on the real call path.

These tests build a REAL ImmutableEventLog (enable_crypto=True), append REAL
events, and assert:
  - clean chain  -> verify_chain == (True, {}); audit_integrity() does NOT raise.
  - tampered chain -> verify_chain == (False, non-empty); audit_integrity RAISES
    EventLogIntegrityError (fail-closed still fires on real tampering).
  - backward-compat: verify_chain still accepts plain dict records.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.protocols.runtime.state.chain_verifier import verify_chain
from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
from src.protocols.runtime.state.integrity_breach_handler import (
    EventLogIntegrityError,
    get_breach_handler,
)


@pytest.fixture(autouse=True)
def _reset_breach_handler():
    """The breach handler is a module-level singleton; reset it around each
    test so a tamper test in one case cannot poison a clean-chain assertion in
    another (and vice versa)."""
    get_breach_handler().reset(acknowledged_by="WQ-ARCH-12-test-setup")
    yield
    get_breach_handler().reset(acknowledged_by="WQ-ARCH-12-test-teardown")


def _build_real_log(tmp_path: Path) -> ImmutableEventLog:
    """Build a real crypto-enabled ImmutableEventLog and append 3 real events.

    append_event requires region + jurisdiction (WQ-UNI-204) and a non-empty
    ai_system_id (WQ-UNI-238a), and computes prev_hash/entry_hash/signature on
    the write path.
    """
    log = ImmutableEventLog(
        log_path=tmp_path / "events.jsonl",
        fallback_path=tmp_path / "events.fallback.jsonl",
        wal_path=tmp_path / "wal",
        enable_crypto=True,
    )
    for i in range(3):
        log.append_event(
            trace_id="trace-arch12",
            turn_number=1,
            sequence=i + 1,
            event_type="governance_decision",
            payload={"step": i, "detail": f"event-{i}"},
            region="EU",
            jurisdiction="EU",
            ai_system_id="arch12-system",
        )
    return log


def test_verify_chain_clean_real_chain_passes(tmp_path):
    """A clean real chain must verify as (True, {}).

    FAILS on the buggy code (ai_system_id omitted + EventRecord type mismatch);
    PASSES after the fix.
    """
    log = _build_real_log(tmp_path)
    records = log._read_all_ordered()
    assert len(records) == 3

    all_valid, failures_by_seq = verify_chain(records)

    assert all_valid is True, f"clean chain falsely failed: {failures_by_seq}"
    assert failures_by_seq == {}


def test_audit_integrity_clean_real_chain_does_not_raise(tmp_path):
    """audit_integrity() on a clean chain must NOT raise (no false breach)."""
    log = _build_real_log(tmp_path)

    report = log.audit_integrity()

    assert report.passed is True
    assert report.chain_verification_failures == {}
    assert report.entries_verified == 3
    assert get_breach_handler().is_breached() is False


def test_verify_chain_detects_tampering(tmp_path):
    """Mutating a logged payload must be detected: verify_chain -> (False, …)."""
    log = _build_real_log(tmp_path)
    log_path = tmp_path / "events.jsonl"

    lines = log_path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["payload"] = {"step": 999, "detail": "TAMPERED"}  # entry_hash now stale
    lines[1] = json.dumps(rec, ensure_ascii=False)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    fresh = ImmutableEventLog(
        log_path=log_path,
        fallback_path=tmp_path / "events.fallback.jsonl",
        wal_path=tmp_path / "wal",
        enable_crypto=True,
    )
    records = fresh._read_all_ordered()

    all_valid, failures_by_seq = verify_chain(records)

    assert all_valid is False
    assert failures_by_seq, "tampered chain must report at least one failing sequence"


def test_audit_integrity_raises_on_tampering(tmp_path):
    """audit_integrity() must RAISE EventLogIntegrityError on real tampering."""
    log = _build_real_log(tmp_path)
    log_path = tmp_path / "events.jsonl"

    lines = log_path.read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[2])
    rec["payload"] = {"step": -1, "detail": "TAMPERED"}
    lines[2] = json.dumps(rec, ensure_ascii=False)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    fresh = ImmutableEventLog(
        log_path=log_path,
        fallback_path=tmp_path / "events.fallback.jsonl",
        wal_path=tmp_path / "wal",
        enable_crypto=True,
    )

    with pytest.raises(EventLogIntegrityError):
        fresh.audit_integrity()


def test_verify_chain_backward_compat_with_dict_records(tmp_path):
    """verify_chain must still accept plain dict records (not just EventRecord).

    Build a real chain, serialize EventRecords to dicts (as a legacy dict-based
    caller would pass), and confirm verification still passes on the clean chain.
    """
    log = _build_real_log(tmp_path)
    log_path = tmp_path / "events.jsonl"

    dict_records = [
        json.loads(line)
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    dict_records.sort(key=lambda r: r["timestamp"])

    all_valid, failures_by_seq = verify_chain(dict_records)

    assert all_valid is True, f"dict-record clean chain falsely failed: {failures_by_seq}"
    assert failures_by_seq == {}
