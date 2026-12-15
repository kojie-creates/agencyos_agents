# WQ-UNI-021
"""
Pytest test suite for CBOMExpander (runtime/secrets/cbom_expander.py).

Covers:
- enumerate_new_surfaces() returns 6 or more entries
- All returned entries are CBOMEntry instances with the correct cbom_id sequence
- validate_entry() passes for every valid entry
- validate_entry() raises ValueError for entries missing required fields
- validate_entry() raises TypeError for non-CBOMEntry arguments
"""

import pytest

from src.protocols.runtime.secrets_management.cbom_expander import CBOMEntry, CBOMExpander


@pytest.fixture
def expander() -> CBOMExpander:
    return CBOMExpander()


@pytest.fixture
def entries(expander: CBOMExpander):
    return expander.enumerate_new_surfaces()


# ---------------------------------------------------------------------------
# enumerate_new_surfaces
# ---------------------------------------------------------------------------

class TestEnumerateNewSurfaces:
    def test_returns_at_least_six_entries(self, entries):
        assert len(entries) >= 6, (
            f"Expected at least 6 CBOM entries, got {len(entries)}"
        )

    def test_all_entries_are_cbom_entry_instances(self, entries):
        for entry in entries:
            assert isinstance(entry, CBOMEntry), (
                f"Expected CBOMEntry, got {type(entry)}"
            )

    def test_cbom_ids_span_031_to_036(self, entries):
        ids = [e.cbom_id for e in entries]
        for expected_id in [
            "CBOM-031", "CBOM-032", "CBOM-033", "CBOM-034", "CBOM-035", "CBOM-036"
        ]:
            assert expected_id in ids, f"{expected_id} missing from enumerated surfaces"

    def test_all_entries_reference_wq_uni_021(self, entries):
        for entry in entries:
            assert "WQ-UNI-021" in entry.wq_ticket, (
                f"{entry.cbom_id} has unexpected wq_ticket: {entry.wq_ticket!r}"
            )

    def test_no_duplicate_cbom_ids(self, entries):
        ids = [e.cbom_id for e in entries]
        assert len(ids) == len(set(ids)), "Duplicate cbom_id values found"

    def test_entries_are_frozen(self, entries):
        """CBOMEntry must be immutable (frozen dataclass)."""
        entry = entries[0]
        with pytest.raises((AttributeError, TypeError)):
            entry.cbom_id = "MUTATED"  # type: ignore[misc]

    def test_risk_levels_are_valid(self, entries):
        valid_levels = {"low", "medium", "high"}
        for entry in entries:
            assert entry.risk_level in valid_levels, (
                f"{entry.cbom_id} has invalid risk_level: {entry.risk_level!r}"
            )


# ---------------------------------------------------------------------------
# validate_entry — passing cases
# ---------------------------------------------------------------------------

class TestValidateEntryPassingCases:
    def test_validate_passes_for_all_enumerated_entries(self, expander, entries):
        for entry in entries:
            result = expander.validate_entry(entry)
            assert result is True, (
                f"validate_entry returned {result!r} for {entry.cbom_id}"
            )

    def test_validate_passes_for_manually_constructed_valid_entry(self, expander):
        entry = CBOMEntry(
            cbom_id="CBOM-099",
            surface="runtime.test.surface",
            algorithm="SHA-256",
            library="hashlib (stdlib)",
            key_size="N/A — hash only",
            usage="hashlib.sha256(data).hexdigest()",
            risk_level="low",
            wq_ticket="WQ-UNI-021",
        )
        assert expander.validate_entry(entry) is True


# ---------------------------------------------------------------------------
# validate_entry — failure cases
# ---------------------------------------------------------------------------

class TestValidateEntryFailureCases:
    @pytest.mark.parametrize("missing_field", [
        "cbom_id",
        "surface",
        "algorithm",
        "library",
        "key_size",
        "usage",
        "risk_level",
        "wq_ticket",
    ])
    def test_validate_raises_value_error_on_empty_field(self, expander, missing_field):
        """An entry with any required field set to an empty string must fail validation."""
        kwargs = {
            "cbom_id": "CBOM-099",
            "surface": "runtime.test.surface",
            "algorithm": "SHA-256",
            "library": "hashlib (stdlib)",
            "key_size": "N/A",
            "usage": "hashlib.sha256(data).hexdigest()",
            "risk_level": "low",
            "wq_ticket": "WQ-UNI-021",
        }
        kwargs[missing_field] = ""
        entry = CBOMEntry(**kwargs)
        with pytest.raises(ValueError, match=missing_field):
            expander.validate_entry(entry)

    def test_validate_raises_type_error_for_non_cbom_entry(self, expander):
        with pytest.raises(TypeError):
            expander.validate_entry({"cbom_id": "CBOM-099"})  # type: ignore[arg-type]

    def test_validate_raises_type_error_for_none(self, expander):
        with pytest.raises(TypeError):
            expander.validate_entry(None)  # type: ignore[arg-type]

    def test_validate_raises_type_error_for_plain_string(self, expander):
        with pytest.raises(TypeError):
            expander.validate_entry("CBOM-031")  # type: ignore[arg-type]
