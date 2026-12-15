"""Tests for runtime/dispatch/ledger/schema.py (WQ-UNI-295.1)."""

from __future__ import annotations

import copy

import pytest

from src.protocols.runtime.dispatch.ledger.schema import (
    ALLOWED_INVARIANT_TYPES,
    ALLOWED_STRATA,
    DispatchInvariantLedgerEntry,
    REQUIRED_FIELDS,
    SchemaError,
    validate_entry,
)


_HEX64_A = "a" * 64
_HEX64_B = "b" * 64
_HEX128 = "c" * 128


def _valid_entry() -> dict:
    """
    WQ-UNI-295.2: entries must now satisfy hex-field tightening. Fixture
    uses valid-shape placeholders for the cryptographic fields so it
    passes :func:`validate_entry`.
    """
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
        "entry_hash": _HEX64_A,
        "entry_signature": _HEX128,
        "public_key": _HEX64_B,
    }


def test_valid_entry_validates_cleanly():
    validate_entry(_valid_entry())


def test_dataclass_round_trip():
    e = _valid_entry()
    entry = DispatchInvariantLedgerEntry(**e)
    assert entry.to_dict() == e


def test_rejects_non_dict():
    with pytest.raises(SchemaError, match="must be a dict"):
        validate_entry("not-a-dict")  # type: ignore[arg-type]


@pytest.mark.parametrize("field_name", list(REQUIRED_FIELDS))
def test_rejects_missing_required_field(field_name):
    e = _valid_entry()
    del e[field_name]
    with pytest.raises(SchemaError, match="missing required field"):
        validate_entry(e)


def test_rejects_empty_invariant_id():
    e = _valid_entry()
    e["invariant_id"] = ""
    with pytest.raises(SchemaError, match="invariant_id"):
        validate_entry(e)


def test_rejects_non_string_invariant_id():
    e = _valid_entry()
    e["invariant_id"] = 42
    with pytest.raises(SchemaError, match="invariant_id"):
        validate_entry(e)


def test_rejects_invalid_invariant_type():
    e = _valid_entry()
    e["invariant_type"] = "not-a-real-type"
    with pytest.raises(SchemaError, match="invariant_type"):
        validate_entry(e)


def test_rejects_invalid_stratum():
    e = _valid_entry()
    e["stratum"] = "galaxy"
    with pytest.raises(SchemaError, match="stratum"):
        validate_entry(e)


def test_accepts_all_allowed_invariant_types():
    for t in ALLOWED_INVARIANT_TYPES:
        e = _valid_entry()
        e["invariant_type"] = t
        validate_entry(e)


def test_accepts_all_allowed_strata():
    for s in ALLOWED_STRATA:
        e = _valid_entry()
        e["stratum"] = s
        validate_entry(e)


def test_rejects_non_dict_predicate():
    e = _valid_entry()
    e["predicate"] = "x"
    with pytest.raises(SchemaError, match="predicate"):
        validate_entry(e)


def test_rejects_predicate_missing_kind():
    e = _valid_entry()
    e["predicate"] = {"args": {}}
    with pytest.raises(SchemaError, match="'kind'"):
        validate_entry(e)


def test_rejects_predicate_missing_args():
    e = _valid_entry()
    e["predicate"] = {"kind": "x"}
    with pytest.raises(SchemaError, match="'args'"):
        validate_entry(e)


def test_rejects_non_string_violation_class():
    e = _valid_entry()
    e["violation_class"] = 42
    with pytest.raises(SchemaError, match="violation_class"):
        validate_entry(e)


def test_rejects_non_string_rationale_link():
    e = _valid_entry()
    e["rationale_link"] = 42
    with pytest.raises(SchemaError, match="rationale_link"):
        validate_entry(e)


def test_rejects_non_dict_created_by():
    e = _valid_entry()
    e["created_by"] = "x"
    with pytest.raises(SchemaError, match="created_by"):
        validate_entry(e)


def test_rejects_created_by_missing_role():
    e = _valid_entry()
    e["created_by"] = {"public_key": ""}
    with pytest.raises(SchemaError, match="'role'"):
        validate_entry(e)


def test_rejects_created_by_missing_public_key():
    e = _valid_entry()
    e["created_by"] = {"role": "x"}
    with pytest.raises(SchemaError, match="'public_key'"):
        validate_entry(e)


def test_rejects_non_string_created_at():
    e = _valid_entry()
    e["created_at"] = 42
    with pytest.raises(SchemaError, match="created_at"):
        validate_entry(e)


def test_rejects_non_string_supersedes():
    e = _valid_entry()
    e["supersedes"] = 42
    with pytest.raises(SchemaError, match="supersedes"):
        validate_entry(e)


def test_accepts_string_supersedes():
    e = _valid_entry()
    e["supersedes"] = "G-meta"
    validate_entry(e)


@pytest.mark.parametrize(
    "hash_field",
    ["prev_hash", "entry_hash", "entry_signature", "public_key"],
)
def test_rejects_non_string_hash_field(hash_field):
    e = _valid_entry()
    e[hash_field] = 42
    with pytest.raises(SchemaError, match=hash_field):
        validate_entry(e)


def test_valid_entry_not_mutated_by_validation():
    e = _valid_entry()
    snapshot = copy.deepcopy(e)
    validate_entry(e)
    assert e == snapshot
