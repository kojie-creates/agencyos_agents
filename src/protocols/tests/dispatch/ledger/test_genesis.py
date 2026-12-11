"""Tests for runtime/dispatch/ledger/genesis.py (WQ-UNI-295.1)."""

from __future__ import annotations

import pytest

from src.protocols.runtime.dispatch.ledger import genesis as genesis_module
from src.protocols.runtime.dispatch.ledger.chain import sign_entry, verify_entry
from src.protocols.runtime.dispatch.ledger.genesis import (
    GENESIS_CHAIN_ORDER,
    G_META,
    G1,
    G2,
    G3,
    G4,
    G5,
    G6,
    G7,
)
from src.protocols.runtime.dispatch.ledger.schema import validate_entry
from src.protocols.runtime.state.crypto_signer import CryptoSigner


ALL_GENESIS = [G_META, G1, G2, G3, G4, G5, G6, G7]


@pytest.mark.parametrize("entry", ALL_GENESIS)
def test_every_genesis_entry_validates_once_signed(entry):
    """
    WQ-UNI-295.2 tightening: raw genesis bodies carry placeholder strings for
    ``created_at``, ``entry_hash``, ``entry_signature``, ``public_key`` and
    thus no longer satisfy :func:`validate_entry` as-is. Signing populates
    these fields; the signed form validates. This test constructs the signed
    form via the same path :mod:`scripts.sign_genesis_chain` uses.
    """
    import copy
    from src.protocols.runtime.dispatch.ledger.chain import canonical_form_for_hash
    from src.protocols.runtime.state.crypto_signer import CryptoSigner, sha256_hex

    signer = CryptoSigner()
    working = copy.deepcopy(entry)
    working["created_at"] = "2026-04-20T00:00:00+00:00"
    working["created_by"] = dict(working["created_by"])
    working["created_by"]["public_key"] = signer.public_key_hex
    working["prev_hash"] = ""
    working["entry_hash"] = ""
    working["entry_signature"] = ""
    working["public_key"] = ""
    canonical = canonical_form_for_hash(working)
    working["entry_hash"] = sha256_hex(canonical)
    working["entry_signature"] = signer.sign(canonical)
    working["public_key"] = signer.public_key_hex
    validate_entry(working)


@pytest.mark.parametrize("entry", ALL_GENESIS)
def test_every_genesis_entry_has_dispatch_stratum(entry):
    assert entry["stratum"] == "dispatch"


@pytest.mark.parametrize("entry", ALL_GENESIS)
def test_every_genesis_entry_created_by_product_steward(entry):
    assert entry["created_by"]["role"] == "product_steward"


@pytest.mark.parametrize("entry", ALL_GENESIS)
def test_every_genesis_entry_supersedes_is_none(entry):
    assert entry["supersedes"] is None


@pytest.mark.parametrize("entry", ALL_GENESIS)
def test_every_genesis_entry_signature_and_pubkey_empty(entry):
    """295.2 populates these — they MUST be empty strings at this stage."""
    assert entry["entry_signature"] == ""
    assert entry["public_key"] == ""


def test_g_meta_is_chain_genesis():
    assert G_META["prev_hash"] == ""
    assert G_META["invariant_id"] == "G-meta"
    assert G_META["invariant_type"] == "meta"


def test_g_meta_ratifies_all_seven():
    ratified = G_META["predicate"]["args"]["ratifies_entries"]
    assert ratified == ["G1", "G2", "G3", "G4", "G5", "G6", "G7"]


def test_invariant_ids_are_unique():
    ids = [e["invariant_id"] for e in ALL_GENESIS]
    assert len(ids) == len(set(ids))


def test_chain_order_starts_with_g_meta():
    assert GENESIS_CHAIN_ORDER[0] is G_META
    assert [e["invariant_id"] for e in GENESIS_CHAIN_ORDER] == [
        "G-meta", "G1", "G2", "G3", "G4", "G5", "G6", "G7",
    ]


def test_expected_invariant_types():
    assert G1["invariant_type"] == "attestation_field"
    assert G2["invariant_type"] == "attestation_field"
    assert G3["invariant_type"] == "scope_fence"
    assert G4["invariant_type"] == "coverage_threshold"
    assert G5["invariant_type"] == "vocabulary_firewall"
    assert G6["invariant_type"] == "brief_format_structural"
    assert G7["invariant_type"] == "dispatch_completeness"
    assert G_META["invariant_type"] == "meta"


def test_g5_enumerates_banned_terms():
    terms = G5["predicate"]["args"]["terms_case_insensitive"]
    assert len(terms) >= 9
    # Sanity: the ratified firewall list is non-empty and all strings
    assert all(isinstance(t, str) and t for t in terms)


def test_g7_has_blacklist_and_required_item_fields():
    args = G7["predicate"]["args"]
    assert "blacklist_terms_case_insensitive" in args
    assert args["each_item_requires"] == ["path", "purpose"]
    assert args["single_delimited_block"] is True


def test_g6_required_sections_present():
    sections = G6["predicate"]["args"]["sections"]
    for required in ["GROUND TRUTH", "JOB", "ATTESTATION TEMPLATE",
                     "READ DISCIPLINE", "DO NOT", "DONE WHEN"]:
        assert required in sections


def test_g4_requires_coverage_pct_field_equals_100():
    args = G4["predicate"]["args"]
    assert args["field"] == "coverage_pct"
    assert args["value"] == 100


def test_full_chain_signs_and_verifies_end_to_end(tmp_path):
    """Placeholder-signed genesis fixture: chain signs + verifies cleanly."""
    signer = CryptoSigner()
    prev_hash = ""
    prev_entry_hash = None
    verified_entries = []
    for entry in GENESIS_CHAIN_ORDER:
        working = dict(entry)
        working["prev_hash"] = prev_hash
        # Normalize stub strings that are not yet fillable fields but are
        # part of the hash canonical form.
        working["created_at"] = "2026-04-20T00:00:00Z"
        signed = sign_entry(working, signer)
        ok, failures = verify_entry(signed, prev_entry_hash=prev_entry_hash)
        assert ok, f"{entry['invariant_id']}: {failures}"
        verified_entries.append(signed)
        prev_hash = signed["entry_hash"]
        prev_entry_hash = signed["entry_hash"]
    assert len(verified_entries) == 8


def test_rationale_links_point_to_memory_files():
    for entry in ALL_GENESIS:
        assert entry["rationale_link"].startswith("memory:")


def test_module_exports_present():
    assert hasattr(genesis_module, "GENESIS_CHAIN_ORDER")
    for name in ("G_META", "G1", "G2", "G3", "G4", "G5", "G6", "G7"):
        assert hasattr(genesis_module, name)
