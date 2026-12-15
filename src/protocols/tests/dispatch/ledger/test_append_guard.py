"""
WQ-UNI-295.2 §5.2 — placeholder guard on DispatchLedgerStore.append_entry.

Per design §7.7: signed-entry happy path; empty signature / hash /
public_key each rejected; file untouched on guard failure (no WAL
sidecar either).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger.schema import SchemaError
from src.protocols.runtime.dispatch.ledger.store import DispatchLedgerStore


def _signed_entry(invariant_id: str = "G1") -> dict:
    return {
        "invariant_id": invariant_id,
        "invariant_type": "attestation_field",
        "stratum": "dispatch",
        "predicate": {"kind": "must_contain_field", "args": {"fields": ["x"]}},
        "violation_class": "attestation_field_absent",
        "rationale_link": "memory:x.md",
        "created_by": {"role": "product_steward", "public_key": ""},
        "created_at": "2026-04-20T00:00:00+00:00",
        "supersedes": None,
        "prev_hash": "",
        "entry_hash": "a" * 64,
        "entry_signature": "c" * 128,
        "public_key": "b" * 64,
    }


def test_signed_entry_appends(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log, wal_path=tmp_path / "wal")
    ret = s.append_entry(_signed_entry("G1"))
    assert ret == "G1"
    assert log.exists()
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1


@pytest.mark.parametrize(
    "empty_field",
    ["entry_signature", "entry_hash", "public_key"],
)
def test_append_entry_rejects_empty_crypto_field_via_schema(
    tmp_path: Path, empty_field
):
    """
    §5.1 tightening rejects empty hex fields at schema validation time.
    The purpose-named §5.2 guard is technically redundant with schema
    enforcement for empty values but is exercised when the schema check
    is bypassed (see test below with a bypass shim).
    """
    log = tmp_path / "ledger.jsonl"
    wal_dir = tmp_path / "wal"
    s = DispatchLedgerStore(log_path=log, wal_path=wal_dir)
    entry = _signed_entry("G1")
    entry[empty_field] = ""
    with pytest.raises(SchemaError):
        s.append_entry(entry)

    # Neither primary log nor WAL sidecar should exist on guard failure.
    assert not log.exists()
    assert not (wal_dir / "G1.wal").exists()


@pytest.mark.parametrize(
    "empty_field",
    ["entry_signature", "entry_hash", "public_key"],
)
def test_purpose_named_guard_raises_when_schema_bypassed(
    tmp_path: Path, empty_field, monkeypatch
):
    """
    Directly exercise the §5.2 named error by monkeypatching
    :func:`validate_entry` to a no-op — confirms the guard catches
    empty crypto fields with the purpose-named SchemaError message
    distinct from the shape-regex message.
    """
    log = tmp_path / "ledger.jsonl"
    wal_dir = tmp_path / "wal"
    s = DispatchLedgerStore(log_path=log, wal_path=wal_dir)

    import runtime.dispatch.ledger.store as store_mod

    monkeypatch.setattr(store_mod, "validate_entry", lambda _obj: None)

    entry = _signed_entry("G1")
    entry[empty_field] = ""
    with pytest.raises(SchemaError, match="rejects unsigned or unhashed entry"):
        s.append_entry(entry)

    assert not log.exists()
    assert not (wal_dir / "G1.wal").exists()


def test_purpose_named_guard_uses_unknown_when_invariant_id_missing(
    tmp_path: Path, monkeypatch
):
    """Edge: invariant_id missing + schema bypassed → guard still fires."""
    log = tmp_path / "ledger.jsonl"
    wal_dir = tmp_path / "wal"
    s = DispatchLedgerStore(log_path=log, wal_path=wal_dir)

    import runtime.dispatch.ledger.store as store_mod

    monkeypatch.setattr(store_mod, "validate_entry", lambda _obj: None)

    entry = _signed_entry("G1")
    entry["entry_signature"] = ""
    del entry["invariant_id"]
    with pytest.raises(SchemaError, match="<unknown>"):
        s.append_entry(entry)
