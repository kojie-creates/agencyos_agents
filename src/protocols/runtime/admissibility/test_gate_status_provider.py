"""Tests for the standing gate-status provider (WQ-WIRE-01)."""

import importlib

import pytest

from src.protocols.runtime.admissibility import gate_status_provider as gsp


def test_registry_has_seven_real_gates():
    names = [s.name for s in gsp.GATE_REGISTRY]
    assert names == [
        "pre_routing",
        "commit_boundary",
        "adversarial_input",
        "external_action_hold",
        "execution_boundary",
        "cap_enforcer",
        "queue_ingestion",
    ]


def test_every_registered_symbol_is_really_importable():
    # Anti-fabrication: each spec must cite a symbol that actually exists.
    for spec in gsp.GATE_REGISTRY:
        module = importlib.import_module(spec.module)
        assert hasattr(module, spec.symbol), f"{spec.module}.{spec.symbol} missing"


def test_gate_status_all_available_returns_default_posture():
    result = gsp.gate_status()
    assert set(result) == {"gates"}
    gates = {g["name"]: g for g in result["gates"]}
    assert len(gates) == 7
    # All real symbols import, so none should be unavailable.
    for g in result["gates"]:
        assert g["available"] is True
        assert g["status"] != "unavailable"
        assert g["symbol"].startswith("runtime.admissibility.")
    assert gates["pre_routing"]["status"] == "active"
    assert gates["adversarial_input"]["status"] == "monitoring"
    assert gates["external_action_hold"]["status"] == "monitoring"
    assert gates["cap_enforcer"]["status"] == "active"


def test_unavailable_symbol_reports_unavailable(monkeypatch):
    def fake_import(name, *args, **kwargs):
        raise ImportError("simulated missing module")

    monkeypatch.setattr(gsp.importlib, "import_module", fake_import)
    result = gsp.gate_status()
    for g in result["gates"]:
        assert g["available"] is False
        assert g["status"] == "unavailable"


def test_missing_symbol_on_present_module_reports_unavailable(monkeypatch):
    class _Empty:
        pass

    monkeypatch.setattr(gsp.importlib, "import_module", lambda *a, **k: _Empty())
    result = gsp.gate_status()
    assert all(g["available"] is False for g in result["gates"])
    assert all(g["status"] == "unavailable" for g in result["gates"])


def test_is_available_true_for_real_spec():
    spec = gsp.GATE_REGISTRY[0]
    assert gsp._is_available(spec) is True
