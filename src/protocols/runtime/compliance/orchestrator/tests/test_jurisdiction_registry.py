"""WQ-UNI-3110 — sidecar registry tests."""

from src.protocols.runtime.compliance.orchestrator.jurisdiction_registry import (
    JURISDICTION_REGISTRY,
    jurisdictions_for,
)


def test_known_framework_returns_jurisdictions():
    assert "EU" in jurisdictions_for("gdpr_art22")
    assert "UK" in jurisdictions_for("gdpr_art22")


def test_unknown_framework_returns_empty():
    assert jurisdictions_for("totally_made_up") == frozenset()


def test_registry_values_are_frozensets():
    for fid, juris in JURISDICTION_REGISTRY.items():
        assert isinstance(juris, frozenset), fid
        for tag in juris:
            assert isinstance(tag, str)
