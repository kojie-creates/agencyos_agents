"""
Tests for runtime/compliance/uk/duaa/secretary_powers.py -- WQ-UNI-3469.
"""

from __future__ import annotations

import json
import os
import tempfile

import pytest

from src.protocols.runtime.compliance.uk.duaa.secretary_powers import (
    SecretaryOfStateRegulations,
    get_applicable_regulations,
    load_active_regulations,
)


class TestLoadActiveRegulations:
    """Tests for load_active_regulations()."""

    def test_returns_empty_list_for_current_date(self):
        """Future-dated SIs do not activate at current date."""
        result = load_active_regulations()
        assert result == []
        assert isinstance(result, list)

    def test_returns_two_instruments_for_future_date(self):
        """load_active_regulations("2027-09-01") returns both SIs."""
        result = load_active_regulations("2027-09-01")
        assert len(result) == 2
        refs = [r.instrument_reference for r in result]
        assert "SI 2027/0001" in refs
        assert "SI 2027/0002" in refs

    def test_returns_one_instrument_for_between_date(self):
        """load_active_regulations("2027-07-01") returns only SI 2027/0001."""
        result = load_active_regulations("2027-07-01")
        assert len(result) == 1
        assert result[0].instrument_reference == "SI 2027/0001"

    def test_date_boundary_inclusive(self):
        """in_force_at exactly equals as_of -- entry IS active."""
        result = load_active_regulations("2027-06-01")
        assert len(result) == 1
        assert result[0].instrument_reference == "SI 2027/0001"

    def test_all_instruments(self):
        """With sufficiently far-future date, all entries returned."""
        result = load_active_regulations("2028-01-01")
        assert len(result) == 2

    def test_none_as_of_uses_current_date(self):
        """as_of=None uses current UTC date (no future SIs active)."""
        result = load_active_regulations(None)
        assert isinstance(result, list)
        assert result == []


class TestMissingOrMalformedRegistry:
    """Tests for graceful failure when registry is missing or malformed."""

    def test_missing_file_returns_empty_list(self, monkeypatch):
        """Non-existent path yields empty list."""
        import runtime.compliance.uk.duaa.secretary_powers as sp

        def _fake_path():
            return os.path.join(tempfile.gettempdir(), "_nonexistent_duaa_test_registry.json")

        monkeypatch.setattr(sp, "_registry_path", _fake_path)
        # Ensure temp file does not exist
        temp_path = _fake_path()
        if os.path.isfile(temp_path):
            os.remove(temp_path)

        result = load_active_regulations("2027-09-01")
        assert isinstance(result, list)
        assert result == []

    def test_malformed_json_returns_empty_list(self, monkeypatch):
        """Malformed JSON logs a warning and returns empty list."""
        import runtime.compliance.uk.duaa.secretary_powers as sp

        def _fake_path():
            return os.path.join(tempfile.gettempdir(), "_nonexistent_duaa_test_registry.json")

        monkeypatch.setattr(sp, "_registry_path", _fake_path)

        # Write malformed JSON to a temp file
        temp_path = _fake_path()
        with open(temp_path, "w") as f:
            f.write("{not valid json")

        try:
            result = load_active_regulations("2027-09-01")
            assert isinstance(result, list)
            assert result == []
        finally:
            if os.path.isfile(temp_path):
                os.remove(temp_path)

    def test_valid_json_no_instruments_returns_empty(self, monkeypatch):
        """Registry with no instruments key returns empty list."""
        import runtime.compliance.uk.duaa.secretary_powers as sp

        def _fake_path():
            return os.path.join(tempfile.gettempdir(), "_empty_duaa_test_registry.json")

        monkeypatch.setattr(sp, "_registry_path", _fake_path)
        temp_path = _fake_path()
        with open(temp_path, "w") as f:
            json.dump({"description": "Empty registry"}, f)

        try:
            result = load_active_regulations("2027-09-01")
            assert isinstance(result, list)
            assert result == []
        finally:
            if os.path.isfile(temp_path):
                os.remove(temp_path)


class TestSecretaryOfStateRegulations:
    """Tests for the extended dataclass."""

    def test_construction_with_new_fields(self):
        """Can construct with category_additions and safeguard_specifications."""
        reg = SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Test Regulations",
            issued_at="2026-01-01",
            in_force_at="2026-06-01",
            summary="Test summary",
            category_additions=("housing_assistance", "social_welfare_eligibility"),
            safeguard_specifications={"additional_safeguards": ["enhanced_contest"]},
        )
        assert reg.category_additions == ("housing_assistance", "social_welfare_eligibility")
        assert reg.safeguard_specifications == {"additional_safeguards": ["enhanced_contest"]}

    def test_construction_with_defaults(self):
        """New fields default to empty when not provided."""
        reg = SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Test",
            issued_at="2026-01-01",
            in_force_at="2026-06-01",
            summary="Test",
        )
        assert reg.category_additions == ()
        assert reg.safeguard_specifications == {}

    def test_frozen_immutability(self):
        """Dataclass is frozen -- cannot set attributes."""
        reg = SecretaryOfStateRegulations(
            instrument_reference="SI 2026/9999",
            title="Test",
            issued_at="2026-01-01",
            in_force_at="2026-06-01",
            summary="Test",
        )
        with pytest.raises(Exception):
            reg.instrument_reference = "changed"  # type: ignore[misc]

    def test_equality(self):
        """Same fields produce equal records."""
        a = SecretaryOfStateRegulations(instrument_reference="X", title="T", issued_at="2026-01-01", in_force_at="2026-01-01", summary="S")
        b = SecretaryOfStateRegulations(instrument_reference="X", title="T", issued_at="2026-01-01", in_force_at="2026-01-01", summary="S")
        assert a == b

    def test_existing_fields_preserved(self):
        """Original 5 fields still work with positional args."""
        reg = SecretaryOfStateRegulations("REF", "Title", "2026-01-01", "2026-06-01", "Summary")
        assert reg.instrument_reference == "REF"
        assert reg.title == "Title"
        assert reg.issued_at == "2026-01-01"
        assert reg.in_force_at == "2026-06-01"
        assert reg.summary == "Summary"
        # New fields receive defaults
        assert reg.category_additions == ()
        assert reg.safeguard_specifications == {}


class TestSirRegistryRoundTrip:
    """Tests verifying the real si_registry.json on disk."""

    def test_registry_file_exists(self):
        """The si_registry.json file exists alongside secretary_powers.py."""
        import runtime.compliance.uk.duaa.secretary_powers as sp
        assert os.path.isfile(sp._registry_path())

    def test_registry_is_valid_json(self):
        """The registry file parses as valid JSON."""
        import runtime.compliance.uk.duaa.secretary_powers as sp
        with open(sp._registry_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        assert "instruments" in data
        assert isinstance(data["instruments"], list)
        assert len(data["instruments"]) == 2

    def test_registry_entries_round_trip(self):
        """Each instrument entry in the registry can be loaded."""
        import runtime.compliance.uk.duaa.secretary_powers as sp
        with open(sp._registry_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for entry in data["instruments"]:
            reg = SecretaryOfStateRegulations(
                instrument_reference=entry.get("instrument_reference", ""),
                title=entry.get("title", ""),
                issued_at=entry.get("issued_at", ""),
                in_force_at=entry.get("in_force_at", ""),
                summary=entry.get("summary", ""),
                category_additions=tuple(entry.get("category_additions", [])),
                safeguard_specifications=entry.get("safeguard_specifications", {}),
            )
            assert reg.instrument_reference != ""
            assert reg.in_force_at != ""
            # category_additions is a tuple
            assert isinstance(reg.category_additions, tuple)
            # safeguard_specifications is a dict
            assert isinstance(reg.safeguard_specifications, dict)

    def test_si_0002_has_safeguard_specs(self):
        """SI 2027/0002 specifies additional safeguards."""
        result = load_active_regulations("2027-09-01")
        si2 = [r for r in result if r.instrument_reference == "SI 2027/0002"]
        assert len(si2) == 1
        assert si2[0].safeguard_specifications == {
            "additional_safeguards": ["enhanced_contest_mechanism", "independent_review_board"],
        }

    def test_si_0001_has_category_additions(self):
        """SI 2027/0001 adds housing_assistance and social_welfare_eligibility."""
        result = load_active_regulations("2027-09-01")
        si1 = [r for r in result if r.instrument_reference == "SI 2027/0001"]
        assert len(si1) == 1
        assert "housing_assistance" in si1[0].category_additions
        assert "social_welfare_eligibility" in si1[0].category_additions


class TestGetApplicableRegulations:
    """Tests for get_applicable_regulations()."""

    def test_returns_list(self):
        """get_applicable_regulations returns a list (never None)."""
        result = get_applicable_regulations()
        assert isinstance(result, list)
        assert result == []
