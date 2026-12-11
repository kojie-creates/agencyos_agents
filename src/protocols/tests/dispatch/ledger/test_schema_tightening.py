"""
WQ-UNI-295.2 §5.1 — schema-tightening boundary tests.

Per design §7.6: one test (or small parametrize group) per tightened
field × (valid, empty-where-forbidden, wrong-length, non-hex,
uppercase-hex, non-ISO created_at, wrong pattern).
"""

from __future__ import annotations

import pytest

from src.protocols.runtime.dispatch.ledger.schema import (
    INVARIANT_ID_PATTERN,
    OPTIONAL_HEX64_PATTERN,
    RATIONALE_LINK_PATTERN,
    REQUIRED_HEX64_PATTERN,
    REQUIRED_HEX128_PATTERN,
    SchemaError,
    validate_entry,
)


_HEX64 = "a" * 64
_HEX64_B = "b" * 64
_HEX128 = "c" * 128


def _base_entry() -> dict:
    return {
        "invariant_id": "G1",
        "invariant_type": "attestation_field",
        "stratum": "dispatch",
        "predicate": {"kind": "must_contain_field", "args": {"fields": ["x"]}},
        "violation_class": "attestation_field_absent",
        "rationale_link": "memory:x.md",
        "created_by": {"role": "product_steward", "public_key": ""},
        "created_at": "2026-04-20T00:00:00+00:00",
        "supersedes": None,
        "prev_hash": "",
        "entry_hash": _HEX64,
        "entry_signature": _HEX128,
        "public_key": _HEX64_B,
    }


# -- invariant_id ----------------------------------------------------------

@pytest.mark.parametrize("good", ["G1", "G7", "G-meta", "G12.a", "G3.x9"])
def test_invariant_id_valid_shapes(good):
    e = _base_entry()
    e["invariant_id"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad",
    ["g1", "G", "H1", "G1.A", "G1-meta", "meta", "G1 ", " G1"],
)
def test_invariant_id_invalid_shapes(bad):
    e = _base_entry()
    e["invariant_id"] = bad
    with pytest.raises(SchemaError, match="invariant_id"):
        validate_entry(e)


# -- rationale_link --------------------------------------------------------

@pytest.mark.parametrize(
    "good", ["memory:x.md", "ticket:WQ-UNI-1", "artifact:team/handoffs/x.md"]
)
def test_rationale_link_valid_prefixes(good):
    e = _base_entry()
    e["rationale_link"] = good
    validate_entry(e)


@pytest.mark.parametrize("bad", ["http://x", "file:x", "", "memory", "memory-x"])
def test_rationale_link_invalid_prefixes(bad):
    e = _base_entry()
    e["rationale_link"] = bad
    with pytest.raises(SchemaError, match="rationale_link"):
        validate_entry(e)


# -- created_by.role -------------------------------------------------------

@pytest.mark.parametrize("good", ["product_steward", "architect"])
def test_created_by_role_allowed(good):
    e = _base_entry()
    e["created_by"] = {"role": good, "public_key": ""}
    validate_entry(e)


@pytest.mark.parametrize(
    "bad", ["engineering", "qa_tester", "ADMIN", "product_steward "]
)
def test_created_by_role_rejected(bad):
    e = _base_entry()
    e["created_by"] = {"role": bad, "public_key": ""}
    with pytest.raises(SchemaError, match="created_by.role"):
        validate_entry(e)


# -- created_by.public_key -------------------------------------------------

@pytest.mark.parametrize("good", ["", "a" * 64, "0" * 64, "f" * 64])
def test_created_by_public_key_valid(good):
    e = _base_entry()
    e["created_by"] = {"role": "product_steward", "public_key": good}
    validate_entry(e)


@pytest.mark.parametrize(
    "bad",
    [
        "A" * 64,         # uppercase hex
        "a" * 63,         # wrong length
        "a" * 65,         # wrong length
        "g" * 64,         # non-hex
        "0x" + "a" * 62,  # prefix
    ],
)
def test_created_by_public_key_invalid(bad):
    e = _base_entry()
    e["created_by"] = {"role": "product_steward", "public_key": bad}
    with pytest.raises(SchemaError, match="created_by.public_key"):
        validate_entry(e)


def test_created_by_public_key_non_string():
    e = _base_entry()
    e["created_by"] = {"role": "product_steward", "public_key": 42}
    with pytest.raises(SchemaError, match="created_by.public_key"):
        validate_entry(e)


# -- created_at ------------------------------------------------------------

@pytest.mark.parametrize(
    "good",
    [
        "2026-04-20T00:00:00+00:00",
        "2026-04-20T12:34:56.789012+00:00",
        "2026-04-20",
    ],
)
def test_created_at_iso_parseable(good):
    e = _base_entry()
    e["created_at"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad", ["not-a-date", "2026-13-01T00:00:00+00:00", "yesterday"]
)
def test_created_at_not_iso(bad):
    e = _base_entry()
    e["created_at"] = bad
    with pytest.raises(SchemaError, match="created_at"):
        validate_entry(e)


# -- supersedes ------------------------------------------------------------

def test_supersedes_none_ok():
    e = _base_entry()
    e["supersedes"] = None
    validate_entry(e)


@pytest.mark.parametrize("good", ["G1", "G-meta", "G3.b"])
def test_supersedes_valid_invariant_id(good):
    e = _base_entry()
    e["supersedes"] = good
    validate_entry(e)


@pytest.mark.parametrize("bad", ["g1", "H1", "arbitrary", ""])
def test_supersedes_invalid_pattern(bad):
    e = _base_entry()
    e["supersedes"] = bad
    with pytest.raises(SchemaError, match="supersedes"):
        validate_entry(e)


# -- prev_hash -------------------------------------------------------------

@pytest.mark.parametrize("good", ["", "a" * 64, "0" * 64])
def test_prev_hash_valid(good):
    e = _base_entry()
    e["prev_hash"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad", ["A" * 64, "a" * 63, "a" * 65, "g" * 64]
)
def test_prev_hash_invalid(bad):
    e = _base_entry()
    e["prev_hash"] = bad
    with pytest.raises(SchemaError, match="prev_hash"):
        validate_entry(e)


# -- entry_hash (REQUIRED, no empty) ---------------------------------------

@pytest.mark.parametrize("good", ["a" * 64, "0" * 64, "f" * 64])
def test_entry_hash_valid(good):
    e = _base_entry()
    e["entry_hash"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad",
    ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64],
)
def test_entry_hash_invalid(bad):
    e = _base_entry()
    e["entry_hash"] = bad
    with pytest.raises(SchemaError, match="entry_hash"):
        validate_entry(e)


# -- entry_signature (REQUIRED, no empty) ----------------------------------

@pytest.mark.parametrize("good", ["c" * 128, "0" * 128, "f" * 128])
def test_entry_signature_valid(good):
    e = _base_entry()
    e["entry_signature"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad",
    ["", "c" * 127, "c" * 129, "C" * 128, "g" * 128, "a" * 64],
)
def test_entry_signature_invalid(bad):
    e = _base_entry()
    e["entry_signature"] = bad
    with pytest.raises(SchemaError, match="entry_signature"):
        validate_entry(e)


# -- public_key (REQUIRED, no empty) ---------------------------------------

@pytest.mark.parametrize("good", ["b" * 64, "0" * 64])
def test_public_key_valid(good):
    e = _base_entry()
    e["public_key"] = good
    validate_entry(e)


@pytest.mark.parametrize(
    "bad",
    ["", "b" * 63, "b" * 65, "B" * 64, "z" * 64],
)
def test_public_key_invalid(bad):
    e = _base_entry()
    e["public_key"] = bad
    with pytest.raises(SchemaError, match="public_key"):
        validate_entry(e)


# -- compiled pattern regression ------------------------------------------

def test_compiled_patterns_present():
    """Module exposes compiled patterns as frozen constants."""
    import re

    assert isinstance(INVARIANT_ID_PATTERN, re.Pattern)
    assert isinstance(RATIONALE_LINK_PATTERN, re.Pattern)
    assert isinstance(OPTIONAL_HEX64_PATTERN, re.Pattern)
    assert isinstance(REQUIRED_HEX64_PATTERN, re.Pattern)
    assert isinstance(REQUIRED_HEX128_PATTERN, re.Pattern)
