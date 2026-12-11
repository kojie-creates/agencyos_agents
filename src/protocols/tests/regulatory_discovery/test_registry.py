"""Pack registry tests (design §4.2)."""

import json

import pytest

from src.protocols.runtime.regulatory_discovery.pack import PackVersion, RegulatoryPack
from src.protocols.runtime.regulatory_discovery.registry import PackRegistry, verify_signature


def _write_pack(dirpath, name="eu.pack.json", sig="ok"):
    raw = {
        "pack_id": "eu-ai-act",
        "pack_version": "1.0.0",
        "schema_version": "1.0.0",
        "jurisdiction": "EU",
        "regime_family": "ai",
        "effective_from": "2026-04-23",
        "applicability_rules": [{"field": "x", "op": "true"}],
        "controls_ref": "runtime/compliance/eu_ai_act/",
        "signature": sig,
    }
    p = dirpath / name
    p.write_text(json.dumps(raw), encoding="utf-8")
    return p


def test_load_from_directory(tmp_path):
    _write_pack(tmp_path)
    reg = PackRegistry(packs_dir=tmp_path)
    packs = reg.load()
    assert len(packs) == 1
    assert packs[0].pack_id == "eu-ai-act"


def test_missing_directory_is_handled(tmp_path):
    missing = tmp_path / "does_not_exist"
    reg = PackRegistry(packs_dir=missing)
    assert reg.load() == []
    assert reg.all_packs() == []


def test_non_pack_files_are_ignored(tmp_path):
    (tmp_path / "README.md").write_text("ignored", encoding="utf-8")
    _write_pack(tmp_path)
    reg = PackRegistry(packs_dir=tmp_path)
    assert len(reg.load()) == 1


def test_invalid_json_is_skipped(tmp_path):
    (tmp_path / "bad.pack.json").write_text("{not-json", encoding="utf-8")
    _write_pack(tmp_path, name="good.pack.json")
    reg = PackRegistry(packs_dir=tmp_path)
    assert len(reg.load()) == 1


def test_invalid_pack_schema_is_skipped(tmp_path):
    (tmp_path / "incomplete.pack.json").write_text('{"pack_id": "x"}', encoding="utf-8")
    _write_pack(tmp_path, name="good.pack.json")
    reg = PackRegistry(packs_dir=tmp_path)
    assert len(reg.load()) == 1


def test_unsigned_pack_is_quarantined(tmp_path):
    _write_pack(tmp_path, sig="")
    reg = PackRegistry(packs_dir=tmp_path)
    assert reg.load() == []


def test_all_packs_loads_lazily(tmp_path):
    _write_pack(tmp_path)
    reg = PackRegistry(packs_dir=tmp_path)
    # all_packs() should trigger load() automatically
    assert len(reg.all_packs()) == 1


def test_add_and_extend(tmp_path):
    reg = PackRegistry(packs_dir=tmp_path)
    pack = RegulatoryPack(
        pack_id="p", pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction="EU", regime_family="ai",
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=(), precedence_hints={},
        controls_ref="x", signature="sig",
    )
    reg.add(pack)
    reg.extend([pack])
    assert len(reg.all_packs()) == 2


def test_add_rejects_unsigned_pack(tmp_path):
    reg = PackRegistry(packs_dir=tmp_path)
    bad = RegulatoryPack(
        pack_id="p", pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction="EU", regime_family="ai",
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=(), precedence_hints={},
        controls_ref="x", signature="",
    )
    with pytest.raises(ValueError):
        reg.add(bad)


def test_verify_signature_accepts_non_empty_and_ignores_pubkey():
    pack = RegulatoryPack(
        pack_id="p", pack_version=PackVersion.parse("1.0.0"),
        schema_version=PackVersion.parse("1.0.0"),
        jurisdiction="EU", regime_family="ai",
        effective_from="2026-04-23", effective_until=None,
        applicability_rules=(), precedence_hints={},
        controls_ref="x", signature="sig",
    )
    assert verify_signature(pack) is True
    assert verify_signature(pack, public_key=b"unused") is True


def test_packs_dir_property_and_default(tmp_path):
    reg = PackRegistry(packs_dir=tmp_path)
    assert reg.packs_dir == tmp_path
    default_reg = PackRegistry()
    assert default_reg.packs_dir.name == "packs"
