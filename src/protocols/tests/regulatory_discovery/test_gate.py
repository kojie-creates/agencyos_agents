"""Gate end-to-end tests (design §8 — never silent empty)."""

import pytest

from src.protocols.runtime.regulatory_discovery.gate import (
    DiscoveryResult,
    InsufficientPacksError,
    NoRegimeApplicableError,
    RegulatoryDiscoveryGate,
)
from src.protocols.runtime.regulatory_discovery.registry import PackRegistry


def test_discover_returns_non_empty_when_applicable(tmp_path, eu_pack, base_intake):
    registry = PackRegistry(packs_dir=tmp_path)
    registry.add(eu_pack)
    gate = RegulatoryDiscoveryGate(registry=registry)

    result = gate.discover(base_intake)

    assert isinstance(result, DiscoveryResult)
    assert result.regimes == ("EU:ai:eu-ai-act",)
    assert len(result.matched_packs) == 1
    payload = result.to_dict()
    assert payload["regimes"] == ["EU:ai:eu-ai-act"]
    assert payload["matched_packs"][0]["jurisdiction"] == "EU"


def test_discover_raises_insufficient_packs_when_registry_empty(tmp_path, base_intake):
    registry = PackRegistry(packs_dir=tmp_path)  # empty dir
    gate = RegulatoryDiscoveryGate(registry=registry)
    with pytest.raises(InsufficientPacksError):
        gate.discover(base_intake)


def test_discover_raises_no_regime_when_no_match(tmp_path, eu_pack, base_intake):
    registry = PackRegistry(packs_dir=tmp_path)
    registry.add(eu_pack)
    gate = RegulatoryDiscoveryGate(registry=registry)
    intake = dict(base_intake)
    intake["deployment_jurisdictions"] = ["BR"]  # EU pack rule won't match

    with pytest.raises(NoRegimeApplicableError):
        gate.discover(intake)


def test_discover_rejects_non_dict_intake(tmp_path):
    gate = RegulatoryDiscoveryGate(registry=PackRegistry(packs_dir=tmp_path))
    with pytest.raises(TypeError):
        gate.discover("not-a-dict")  # type: ignore[arg-type]


def test_discover_orders_multi_jurisdiction_union(tmp_path, eu_pack, uk_pack, base_intake):
    registry = PackRegistry(packs_dir=tmp_path)
    registry.extend([uk_pack, eu_pack])  # add UK first; ordering must still be deterministic
    gate = RegulatoryDiscoveryGate(registry=registry)
    intake = dict(base_intake)
    intake["deployment_jurisdictions"] = ["EU", "UK"]

    result = gate.discover(intake)
    # EU sorts before UK alphabetically per precedence.order_matched_packs
    assert result.regimes == ("EU:ai:eu-ai-act", "UK:ai:uk-ai-reg")


def test_gate_registry_property_exposes_registry(tmp_path):
    registry = PackRegistry(packs_dir=tmp_path)
    gate = RegulatoryDiscoveryGate(registry=registry)
    assert gate.registry is registry


def test_gate_default_construction_uses_bundled_dir(tmp_path, monkeypatch):
    # Default ctor wires PackRegistry()/RuleClassifier()/PrecedenceResolver()
    gate = RegulatoryDiscoveryGate()
    assert gate.registry is not None
