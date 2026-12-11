"""Tests for runtime/dispatch/ledger/chain.py (WQ-UNI-295.1)."""

from __future__ import annotations

import json

import pytest

from src.protocols.runtime.dispatch.ledger.chain import (
    GENESIS_PREV_HASH,
    canonical_form_for_hash,
    sign_entry,
    verify_entry,
)
from src.protocols.runtime.state.crypto_signer import CryptoSigner


def _base_entry(invariant_id: str = "G1", prev_hash: str = "") -> dict:
    return {
        "invariant_id": invariant_id,
        "invariant_type": "attestation_field",
        "stratum": "dispatch",
        "predicate": {"kind": "must_contain_field", "args": {"fields": ["x"]}},
        "violation_class": "attestation_field_absent",
        "rationale_link": "memory:x.md",
        "created_by": {"role": "product_steward", "public_key": ""},
        "created_at": "2026-04-20T00:00:00Z",
        "supersedes": None,
        "prev_hash": prev_hash,
        "entry_hash": "",
        "entry_signature": "",
        "public_key": "",
    }


def test_canonical_form_is_deterministic_utf8_bytes():
    e = _base_entry()
    b1 = canonical_form_for_hash(e)
    b2 = canonical_form_for_hash(dict(reversed(list(e.items()))))
    assert isinstance(b1, bytes)
    assert b1 == b2


def test_canonical_form_excludes_hash_and_signature_fields():
    e = _base_entry()
    e["entry_hash"] = "deadbeef"
    e["entry_signature"] = "cafef00d"
    e["public_key"] = "abc123"
    b = canonical_form_for_hash(e)
    assert b"deadbeef" not in b
    assert b"cafef00d" not in b
    assert b"abc123" not in b


def test_canonical_form_uses_sort_keys_and_compact_separators():
    e = _base_entry()
    b = canonical_form_for_hash(e)
    text = b.decode("utf-8")
    # Compact separators — no ", " or ": "
    assert ", " not in text
    assert ": " not in text
    # Validity — round-trips via json
    parsed = json.loads(text)
    assert parsed["invariant_id"] == "G1"


def test_sign_entry_populates_hash_signature_pubkey():
    e = _base_entry()
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    assert signed["entry_hash"] != ""
    assert len(signed["entry_hash"]) == 64
    assert signed["entry_signature"] != ""
    assert signed["public_key"] == signer.public_key_hex
    # Original not mutated
    assert e["entry_hash"] == ""


def test_verify_entry_accepts_freshly_signed_genesis():
    e = _base_entry(prev_hash=GENESIS_PREV_HASH)
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert ok, failures


def test_verify_entry_rejects_genesis_with_nonempty_prev_hash():
    e = _base_entry(prev_hash="not-empty")
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert not ok
    assert any("Genesis" in f for f in failures)


def test_verify_entry_rejects_prev_hash_mismatch():
    e = _base_entry(prev_hash="aa" * 32)
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    ok, failures = verify_entry(signed, prev_entry_hash="bb" * 32)
    assert not ok
    assert any("prev_hash mismatch" in f for f in failures)


def test_verify_entry_rejects_tampered_hash():
    e = _base_entry()
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    signed["entry_hash"] = "0" * 64
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert not ok
    assert any("entry_hash mismatch" in f for f in failures)


def test_verify_entry_rejects_tampered_predicate():
    e = _base_entry()
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    signed["predicate"] = {"kind": "tampered", "args": {}}
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert not ok


def test_verify_entry_rejects_missing_public_key():
    e = _base_entry()
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    signed["public_key"] = ""
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert not ok
    assert any("public_key absent" in f or "signature" in f for f in failures)


def test_verify_entry_rejects_missing_signature():
    e = _base_entry()
    signer = CryptoSigner()
    signed = sign_entry(e, signer)
    signed["entry_signature"] = ""
    ok, failures = verify_entry(signed, prev_entry_hash=None)
    assert not ok


def test_chain_verification_across_two_entries():
    signer = CryptoSigner()
    g = _base_entry("G-meta", prev_hash="")
    g_signed = sign_entry(g, signer)
    g1 = _base_entry("G1", prev_hash=g_signed["entry_hash"])
    g1_signed = sign_entry(g1, signer)
    ok0, f0 = verify_entry(g_signed, prev_entry_hash=None)
    ok1, f1 = verify_entry(g1_signed, prev_entry_hash=g_signed["entry_hash"])
    assert ok0, f0
    assert ok1, f1
