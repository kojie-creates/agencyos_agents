"""
WQ-UNI-295.2 §7.4 — LedgerReader failure modes + mtime cache.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from src.protocols.runtime.dispatch.gate.ledger_reader import (
    LedgerReader,
    get_default_reader,
)
from src.protocols.runtime.dispatch.gate.rejection import LedgerUnavailable, LedgerUnsigned


def test_missing_file(tmp_path: Path):
    r = LedgerReader(log_path=tmp_path / "nope.jsonl", pubkey_dir=tmp_path)
    with pytest.raises(LedgerUnavailable, match="not found"):
        r.load_genesis()


def test_empty_file(tmp_path: Path):
    p = tmp_path / "ledger.jsonl"
    p.write_text("")
    pubdir = tmp_path / "pub"
    pubdir.mkdir()
    (pubdir / "product_steward-abc.pub").write_text("a" * 64)
    r = LedgerReader(log_path=p, pubkey_dir=pubdir)
    with pytest.raises(LedgerUnavailable, match="empty"):
        r.load_genesis()


def test_malformed_json(tmp_path: Path, populated_genesis, isolated_key_dirs):
    # Corrupt the signed ledger in place.
    raw = populated_genesis.read_text().splitlines()
    raw[1] = "{this is not json"
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnavailable, match="malformed JSON"):
        r.load_genesis()


def test_schema_violation(tmp_path: Path, populated_genesis, isolated_key_dirs):
    raw = populated_genesis.read_text().splitlines()
    bad = json.loads(raw[1])
    bad["invariant_id"] = "NOTVALID"
    raw[1] = json.dumps(bad)
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnavailable, match="schema violation"):
        r.load_genesis()


def test_chain_break(tmp_path: Path, populated_genesis, isolated_key_dirs):
    raw = populated_genesis.read_text().splitlines()
    bad = json.loads(raw[2])
    bad["prev_hash"] = "0" * 64  # wrong linkage
    raw[2] = json.dumps(bad)
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnavailable, match="chain verification failed"):
        r.load_genesis()


def test_signature_mismatch(populated_genesis, isolated_key_dirs):
    raw = populated_genesis.read_text().splitlines()
    bad = json.loads(raw[0])
    # Corrupt the signature by flipping a char.
    sig = list(bad["entry_signature"])
    sig[0] = "0" if sig[0] != "0" else "1"
    bad["entry_signature"] = "".join(sig)
    raw[0] = json.dumps(bad)
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnavailable, match="chain verification failed"):
        r.load_genesis()


def test_unsigned_entry(populated_genesis, isolated_key_dirs):
    raw = populated_genesis.read_text().splitlines()
    bad = json.loads(raw[0])
    bad["entry_signature"] = ""
    raw[0] = json.dumps(bad)
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnavailable, match="schema violation"):
        # Schema tightening rejects the empty signature before we even
        # reach LedgerUnsigned; this is consistent with design §5.1.
        r.load_genesis()


def test_unsigned_entry_schema_relaxed(populated_genesis, isolated_key_dirs, monkeypatch):
    """Exercise the LedgerUnsigned path when validate_entry is bypassed
    (simulates a schema that accepts empty signatures, matching the
    pre-tightening state). Confirms the purpose-named check still
    intercepts."""
    raw = populated_genesis.read_text().splitlines()
    bad = json.loads(raw[0])
    bad["entry_signature"] = ""
    raw[0] = json.dumps(bad)
    populated_genesis.write_text("\n".join(raw) + "\n")
    _, pub = isolated_key_dirs

    # Monkeypatch the validate_entry the reader imported.
    import runtime.dispatch.gate.ledger_reader as lr_mod

    def _noop(obj):
        return None

    monkeypatch.setattr(lr_mod, "validate_entry", _noop)
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    with pytest.raises(LedgerUnsigned):
        r.load_genesis()


def test_pubkey_registry_missing_dir(populated_genesis, tmp_path):
    r = LedgerReader(
        log_path=populated_genesis, pubkey_dir=tmp_path / "does-not-exist"
    )
    with pytest.raises(LedgerUnavailable, match="registry directory not found"):
        r.load_genesis()


def test_pubkey_registry_empty(populated_genesis, tmp_path):
    empty_dir = tmp_path / "empty_pub"
    empty_dir.mkdir()
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=empty_dir)
    with pytest.raises(LedgerUnavailable, match="no valid public keys"):
        r.load_genesis()


def test_pubkey_not_registered(populated_genesis, tmp_path):
    """A registry that exists but does not contain the keys used to sign
    the ledger must trigger a pubkey-mismatch."""
    rogue = tmp_path / "rogue_pub"
    rogue.mkdir()
    # Single plausible-looking but unrelated key.
    (rogue / "architect-deadbeef.pub").write_text(
        "deadbeef" + "0" * 56
    )
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=rogue)
    with pytest.raises(LedgerUnavailable, match="not present in the on-disk registry"):
        r.load_genesis()


def test_mtime_cache_short_circuits_second_read(
    populated_genesis, isolated_key_dirs, monkeypatch
):
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    entries_a = r.load_genesis()
    # Patch verify_entry to a sentinel that would fail — if cache is
    # respected, the second call must not invoke it.
    import runtime.dispatch.gate.ledger_reader as lr_mod

    def _sentinel(entry, prev):
        raise AssertionError("cache not respected")

    monkeypatch.setattr(lr_mod, "verify_entry", _sentinel)
    entries_b = r.load_genesis()
    assert entries_a == entries_b


def test_mtime_cache_invalidated_on_file_change(
    populated_genesis, isolated_key_dirs
):
    _, pub = isolated_key_dirs
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    _ = r.load_genesis()
    # Touch the file so mtime advances, leaving content intact.
    time.sleep(0.01)
    now_ns = time.time_ns()
    os.utime(populated_genesis, ns=(now_ns, now_ns))
    # Should re-verify without raising.
    entries = r.load_genesis()
    assert [e["invariant_id"] for e in entries] == [
        "G-meta",
        "G1",
        "G2",
        "G3",
        "G4",
        "G5",
        "G6",
        "G7",
    ]


def test_skip_blank_lines(populated_genesis, isolated_key_dirs):
    _, pub = isolated_key_dirs
    raw = populated_genesis.read_text()
    populated_genesis.write_text(raw + "\n\n")
    r = LedgerReader(log_path=populated_genesis, pubkey_dir=pub)
    entries = r.load_genesis()
    assert len(entries) == 8


def test_get_default_reader_idempotent():
    a = get_default_reader()
    b = get_default_reader()
    assert a is b
