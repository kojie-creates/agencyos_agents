"""
WQ-UNI-295.3 §7 — DispatchLedgerStore.audit_completeness() sub-checks.

Covers:
    - passing report on a clean ledger (no WAL residue, no fallback spill,
      intact chain, witness-separation verified)
    - WAL residue surfacing
    - fallback spill detection
    - chain-linkage gap detection
    - witness-separation: G-meta self-sign allowlisted; synthetic self-sign
      on a non-G-meta entry fails
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from src.protocols.runtime.dispatch.ledger.store import (
    DispatchLedgerStore,
    LedgerAuditReport,
)


def _signed_entry(
    invariant_id: str,
    *,
    prev_hash: str,
    entry_hash: str,
    author_pk: str = "a" * 64,
    signer_pk: str = "b" * 64,
) -> Dict[str, Any]:
    return {
        "invariant_id": invariant_id,
        "invariant_type": "attestation_field",
        "stratum": "dispatch",
        "predicate": {"kind": "must_contain_field", "args": {"fields": ["x"]}},
        "violation_class": "attestation_field_absent",
        "rationale_link": "memory:x.md",
        "created_by": {"role": "product_steward", "public_key": author_pk},
        "created_at": "2026-04-20T00:00:00+00:00",
        "supersedes": None,
        "prev_hash": prev_hash,
        "entry_hash": entry_hash,
        "entry_signature": "c" * 128,
        "public_key": signer_pk,
    }


def _write_ledger(path: Path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(e) for e in entries) + "\n", encoding="utf-8"
    )


def test_clean_ledger_report_passes(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    g_meta = _signed_entry(
        "G-meta",
        prev_hash="",
        entry_hash="e" * 64,
        author_pk="a" * 64,
        signer_pk="a" * 64,   # allowlisted self-sign
    )
    g1 = _signed_entry(
        "G1", prev_hash="e" * 64, entry_hash="f" * 64,
        author_pk="a" * 64, signer_pk="b" * 64,
    )
    _write_ledger(log, [g_meta, g1])
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    report = s.audit_completeness()
    assert isinstance(report, LedgerAuditReport)
    assert report.passed is True
    assert report.wal_residue == ()
    assert report.fallback_spill == ()
    assert report.chain_linkage_gaps == ()
    assert report.witness_separation_verified is True
    assert report.self_signed_entries == ("G-meta",)


def test_wal_residue_surfaces(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    _write_ledger(log, [
        _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                      author_pk="a" * 64, signer_pk="a" * 64),
    ])
    wal_dir = tmp_path / "wal"
    wal_dir.mkdir()
    (wal_dir / "G1.wal").write_text("stale", encoding="utf-8")
    (wal_dir / "G2.wal").write_text("stale", encoding="utf-8")
    s = DispatchLedgerStore(log_path=log, wal_path=wal_dir)
    report = s.audit_completeness()
    assert report.passed is False
    assert set(report.wal_residue) == {"G1", "G2"}


def test_fallback_spill_detected(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    _write_ledger(log, [
        _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                      author_pk="a" * 64, signer_pk="a" * 64),
    ])
    fallback = tmp_path / "fallback.jsonl"
    fallback.write_text(
        json.dumps(_signed_entry("G1", prev_hash="e" * 64, entry_hash="f" * 64))
        + "\n"
        # malformed line should be ignored:
        + "{not json\n"
        + "\n",
        encoding="utf-8",
    )
    s = DispatchLedgerStore(
        log_path=log, wal_path=tmp_path / "wal", fallback_path=fallback
    )
    report = s.audit_completeness()
    assert report.passed is False
    assert report.fallback_spill == ("G1",)


def test_fallback_spill_excludes_entries_also_in_primary(tmp_path: Path):
    """Entries present in both primary and fallback are not spills."""
    log = tmp_path / "ledger.jsonl"
    g_meta = _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                           author_pk="a" * 64, signer_pk="a" * 64)
    g1 = _signed_entry("G1", prev_hash="e" * 64, entry_hash="f" * 64)
    _write_ledger(log, [g_meta, g1])
    fallback = tmp_path / "fallback.jsonl"
    fallback.write_text(json.dumps(g1) + "\n", encoding="utf-8")
    s = DispatchLedgerStore(
        log_path=log, wal_path=tmp_path / "wal", fallback_path=fallback
    )
    report = s.audit_completeness()
    assert report.fallback_spill == ()


def test_fallback_not_configured_no_spill(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    _write_ledger(log, [
        _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                      author_pk="a" * 64, signer_pk="a" * 64),
    ])
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    report = s.audit_completeness()
    assert report.fallback_spill == ()


def test_chain_linkage_gap(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    g_meta = _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                           author_pk="a" * 64, signer_pk="a" * 64)
    # bad prev_hash — does not match g_meta.entry_hash
    g1 = _signed_entry("G1", prev_hash="0" * 64, entry_hash="f" * 64)
    _write_ledger(log, [g_meta, g1])
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    report = s.audit_completeness()
    assert report.passed is False
    assert report.chain_linkage_gaps == (("e" * 64, "0" * 64),)


def test_witness_separation_synthetic_self_sign_fails(tmp_path: Path):
    """A non-G-meta entry whose author_pk == signer_pk fails."""
    log = tmp_path / "ledger.jsonl"
    g_meta = _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                           author_pk="a" * 64, signer_pk="a" * 64)
    g1 = _signed_entry(
        "G1", prev_hash="e" * 64, entry_hash="f" * 64,
        author_pk="b" * 64, signer_pk="b" * 64,   # synthetic self-sign
    )
    _write_ledger(log, [g_meta, g1])
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    report = s.audit_completeness()
    assert report.witness_separation_verified is False
    assert "G1" in report.self_signed_entries
    assert "G-meta" in report.self_signed_entries
    assert report.passed is False


def test_empty_ledger_report_passes(tmp_path: Path):
    """No entries: tuples empty, witness_separation trivially True."""
    log = tmp_path / "ledger.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    report = s.audit_completeness()
    assert report.passed is True
    assert report.wal_residue == ()
    assert report.chain_linkage_gaps == ()
    assert report.witness_separation_verified is True


def test_wal_dir_absent_no_residue(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    _write_ledger(log, [
        _signed_entry("G-meta", prev_hash="", entry_hash="e" * 64,
                      author_pk="a" * 64, signer_pk="a" * 64),
    ])
    # Point wal_path at a directory that does not exist.
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "no-such-wal")
    report = s.audit_completeness()
    assert report.wal_residue == ()
    assert report.passed is True
