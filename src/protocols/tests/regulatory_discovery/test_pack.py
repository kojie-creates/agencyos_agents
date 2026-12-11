"""Pack loading + semver tests (design §4)."""

import pytest

from src.protocols.runtime.regulatory_discovery.pack import PackVersion, RegulatoryPack


def test_pack_version_parse_basic():
    v = PackVersion.parse("2026.4.23+art52")
    assert (v.major, v.minor, v.patch, v.build) == (2026, 4, 23, "art52")
    assert str(v) == "2026.4.23+art52"
    assert v.as_tuple() == (2026, 4, 23, "art52")


def test_pack_version_parse_no_build():
    v = PackVersion.parse("1.0.0")
    assert v.build is None
    assert str(v) == "1.0.0"


def test_pack_version_invalid_raises():
    with pytest.raises(ValueError):
        PackVersion.parse("not-a-version")
    with pytest.raises(ValueError):
        PackVersion.parse("")
    with pytest.raises(ValueError):
        PackVersion.parse(None)  # type: ignore[arg-type]


def test_pack_from_dict_round_trip():
    raw = {
        "pack_id": "eu-ai-act",
        "pack_version": "2026.4.23+art52",
        "schema_version": "1.0.0",
        "jurisdiction": "EU",
        "regime_family": "ai",
        "effective_from": "2026-04-23",
        "effective_until": None,
        "applicability_rules": [{"field": "sector", "op": "eq", "value": "health"}],
        "precedence_hints": {"sectoral_over_horizontal": True},
        "controls_ref": "runtime/compliance/eu_ai_act/",
        "signature": "sig",
        "provenance": {"source_url": "https://example.invalid"},
    }
    pack = RegulatoryPack.from_dict(raw)
    assert pack.pack_id == "eu-ai-act"
    assert pack.regime_id() == "EU:ai:eu-ai-act"
    assert pack.applicability_rules[0]["field"] == "sector"
    assert pack.precedence_hints == {"sectoral_over_horizontal": True}


def test_pack_from_dict_with_effective_until_set():
    raw = {
        "pack_id": "p", "pack_version": "1.0.0", "schema_version": "1.0.0",
        "jurisdiction": "EU", "regime_family": "ai",
        "effective_from": "2026-01-01", "effective_until": "2027-01-01",
        "controls_ref": "x", "signature": "sig",
    }
    pack = RegulatoryPack.from_dict(raw)
    assert pack.effective_until == "2027-01-01"


def test_pack_from_dict_missing_required_raises():
    with pytest.raises(ValueError):
        RegulatoryPack.from_dict({"pack_id": "p"})


def test_pack_from_dict_rejects_non_list_rules():
    raw = {
        "pack_id": "p", "pack_version": "1.0.0", "schema_version": "1.0.0",
        "jurisdiction": "EU", "regime_family": "ai",
        "effective_from": "2026-01-01",
        "applicability_rules": "not-a-list",
        "controls_ref": "x", "signature": "sig",
    }
    with pytest.raises(ValueError):
        RegulatoryPack.from_dict(raw)
