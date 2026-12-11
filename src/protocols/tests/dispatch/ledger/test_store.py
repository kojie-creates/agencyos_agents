"""Tests for runtime/dispatch/ledger/store.py (WQ-UNI-295.1)."""

from __future__ import annotations

import inspect
import json
import os
from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.ledger.schema import SchemaError
from src.protocols.runtime.dispatch.ledger import store as store_module
from src.protocols.runtime.dispatch.ledger.store import DispatchLedgerStore


def _entry(invariant_id: str = "G1") -> dict:
    """
    WQ-UNI-295.2: schema tightening requires hex-shape values for
    entry_hash/entry_signature/public_key and the placeholder guard
    rejects empty. Fixture uses valid-shape values.
    """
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


def test_append_entry_writes_primary_and_removes_wal(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    wal = tmp_path / "wal"
    s = DispatchLedgerStore(log_path=log, wal_path=wal)
    ret = s.append_entry(_entry("G1"))
    assert ret == "G1"
    assert log.exists()
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["invariant_id"] == "G1"
    # WAL cleaned up after successful primary write
    assert not (wal / "G1.wal").exists()


def test_append_entry_validates_schema(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log)
    bad = _entry("G1")
    del bad["invariant_type"]
    with pytest.raises(SchemaError):
        s.append_entry(bad)
    # No file touched on validation failure
    assert not log.exists()


def test_append_multiple_then_get_entries(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log)
    s.append_entry(_entry("G1"))
    s.append_entry(_entry("G2"))
    entries = s.get_entries()
    assert [e["invariant_id"] for e in entries] == ["G1", "G2"]


def test_get_entries_empty_when_no_log(tmp_path: Path):
    s = DispatchLedgerStore(log_path=tmp_path / "missing.jsonl")
    assert s.get_entries() == []


def test_get_entry_found_and_not_found(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log)
    s.append_entry(_entry("G1"))
    assert s.get_entry("G1")["invariant_id"] == "G1"
    assert s.get_entry("G-nonexistent") is None


def test_get_entries_skips_blank_lines(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log)
    s.append_entry(_entry("G1"))
    # Append a blank line manually
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("\n")
    s.append_entry(_entry("G2"))
    ids = [e["invariant_id"] for e in s.get_entries()]
    assert ids == ["G1", "G2"]


def test_default_wal_dir_is_sibling_of_log(tmp_path: Path):
    log = tmp_path / "ledger.jsonl"
    s = DispatchLedgerStore(log_path=log)
    s.append_entry(_entry("G1"))
    # Default WAL dir created as sibling "wal"
    assert (tmp_path / "wal").exists()


def test_primary_write_failure_routes_to_fallback(tmp_path: Path, monkeypatch):
    log = tmp_path / "primary.jsonl"
    fallback = tmp_path / "fallback.jsonl"
    s = DispatchLedgerStore(log_path=log, fallback_path=fallback)

    real_open = open
    call_state = {"n": 0}

    def flaky_open(path, mode="r", *args, **kwargs):
        # First "a" open is WAL (inside wal dir); second is primary.
        # Fail only when opening the primary log file.
        if str(path) == str(log) and "a" in mode:
            raise OSError("disk full (simulated)")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(store_module, "open", flaky_open, raising=False)
    # If builtin open isn't shadowed via module attr, fallback to builtins patch:
    import builtins
    monkeypatch.setattr(builtins, "open", flaky_open)

    s.append_entry(_entry("G1"))
    # Fallback file written
    assert fallback.exists()
    fb_line = json.loads(fallback.read_text(encoding="utf-8").strip())
    assert fb_line["invariant_id"] == "G1"
    # Primary remains absent
    assert not log.exists()


def test_primary_and_fallback_failure_raises_ioerror(tmp_path: Path, monkeypatch):
    log = tmp_path / "primary.jsonl"
    fallback = tmp_path / "subdir" / "fallback.jsonl"
    s = DispatchLedgerStore(log_path=log, fallback_path=fallback)

    real_open = open

    def flaky_open(path, mode="r", *args, **kwargs):
        p = str(path)
        if p == str(log) and "a" in mode:
            raise OSError("primary fail")
        if p == str(fallback) and "a" in mode:
            raise OSError("fallback fail")
        return real_open(path, mode, *args, **kwargs)

    import builtins
    monkeypatch.setattr(builtins, "open", flaky_open)

    with pytest.raises(IOError, match="Primary write failed"):
        s.append_entry(_entry("G1"))


def test_primary_failure_without_fallback_raises_ioerror(tmp_path: Path, monkeypatch):
    log = tmp_path / "primary.jsonl"
    s = DispatchLedgerStore(log_path=log)

    real_open = open

    def flaky_open(path, mode="r", *args, **kwargs):
        if str(path) == str(log) and "a" in mode:
            raise OSError("primary fail")
        return real_open(path, mode, *args, **kwargs)

    import builtins
    monkeypatch.setattr(builtins, "open", flaky_open)

    with pytest.raises(IOError, match="no fallback configured"):
        s.append_entry(_entry("G1"))


def test_wal_unlink_failure_is_nonfatal(tmp_path: Path, monkeypatch):
    log = tmp_path / "ledger.jsonl"
    wal = tmp_path / "wal"
    s = DispatchLedgerStore(log_path=log, wal_path=wal)

    real_unlink = Path.unlink

    def flaky_unlink(self, *args, **kwargs):
        if self.name.endswith(".wal"):
            raise OSError("cannot remove (simulated)")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", flaky_unlink)
    # Should not raise
    s.append_entry(_entry("G1"))
    assert log.exists()


def test_fallback_parent_is_created(tmp_path: Path, monkeypatch):
    log = tmp_path / "primary.jsonl"
    fallback = tmp_path / "deep" / "nested" / "fallback.jsonl"
    s = DispatchLedgerStore(log_path=log, fallback_path=fallback)

    real_open = open

    def flaky_open(path, mode="r", *args, **kwargs):
        if str(path) == str(log) and "a" in mode:
            raise OSError("primary fail")
        return real_open(path, mode, *args, **kwargs)

    import builtins
    monkeypatch.setattr(builtins, "open", flaky_open)

    s.append_entry(_entry("G1"))
    assert fallback.exists()


def test_no_mutator_methods_exist():
    """DispatchLedgerStore must be strictly append-only — no mutators."""
    forbidden_prefixes = ("update_", "delete_", "overwrite_", "set_", "modify_")
    for name, _ in inspect.getmembers(DispatchLedgerStore, predicate=inspect.isfunction):
        assert not any(name.startswith(p) for p in forbidden_prefixes), (
            f"mutator method detected: {name}"
        )


def test_no_override_or_bypass_parameters():
    """append_entry must not accept override / bypass / force keywords."""
    sig = inspect.signature(DispatchLedgerStore.append_entry)
    forbidden = {"override", "bypass", "force", "skip_validation", "unsafe"}
    params = set(sig.parameters.keys())
    assert not (forbidden & params), (
        f"bypass parameter detected on append_entry: {forbidden & params}"
    )
