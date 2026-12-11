"""
WQ-184 — Tests for delivery_artifact_gate.py

Verifies:
  1. Plain profile dicts (no source_provenance) pass through unchanged.
  2. Dicts with source_provenance but empty provenance_chain are blocked (None).
  3. Dicts with valid source_provenance and chain pass through.
  4. install_delivery_gate wires correctly onto a router stub.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional

import pytest

from src.protocols.runtime.admissibility.delivery_artifact_gate import (
    _wrap_profile_resolver,
    install_delivery_gate,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_resolver(profile: Optional[dict[str, Any]]):
    """Return a resolver callable that always returns *profile*."""

    def _resolver(slug: str) -> Optional[dict[str, Any]]:
        return profile

    return _resolver


def _valid_artifact_payload() -> dict[str, Any]:
    """Minimal valid derived artifact dict that passes DerivedArtifactConstructionGate."""
    return {
        "object_id": "art-001",
        "created_at": "2026-04-07T00:00:00Z",
        "admissibility_class": "constructable-authoritative",
        "artifact_type": "computed_output",
        "source_artifacts": ["src-001"],
        "derivation_method": "profile_hydration",
        "source_provenance": {
            "source_id": "sp-001",
            "authority_class": "derived",
            "produced_at": "2026-04-07T00:00:00Z",
            "provenance_chain": [
                {
                    "source_id": "context/governance/bind_time_constraint_layer.md",
                    "authority_class": "context",
                },
            ],
        },
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPlainProfilePassthrough:
    """Plain profile dicts with no source_provenance pass through."""

    def test_plain_dict_passes(self):
        profile = {"name": "alice", "profession": "engineer"}
        resolver = _wrap_profile_resolver(_make_resolver(profile))
        result = resolver("alice")
        assert result is profile

    def test_none_from_resolver_passes(self):
        resolver = _wrap_profile_resolver(_make_resolver(None))
        result = resolver("missing")
        assert result is None

    def test_empty_dict_passes(self):
        profile: dict[str, Any] = {}
        resolver = _wrap_profile_resolver(_make_resolver(profile))
        result = resolver("empty")
        assert result is profile


class TestBlockedArtifact:
    """Dicts with source_provenance but failing validation return None."""

    def test_empty_provenance_chain_blocked(self):
        payload = _valid_artifact_payload()
        # Break it: empty provenance_chain with authority_class='derived'
        payload["source_provenance"]["provenance_chain"] = []
        resolver = _wrap_profile_resolver(_make_resolver(payload))
        result = resolver("broken")
        assert result is None

    def test_missing_source_id_blocked(self):
        payload = _valid_artifact_payload()
        del payload["source_provenance"]["source_id"]
        resolver = _wrap_profile_resolver(_make_resolver(payload))
        result = resolver("broken")
        assert result is None

    def test_nested_artifact_admissibility_blocked(self):
        """When derived_artifact_admissibility key holds the artifact payload."""
        inner = _valid_artifact_payload()
        inner["source_provenance"]["provenance_chain"] = []
        profile = {"name": "alice", "derived_artifact_admissibility": inner}
        resolver = _wrap_profile_resolver(_make_resolver(profile))
        result = resolver("nested-broken")
        assert result is None


class TestValidArtifactPassthrough:
    """Dicts with valid source_provenance and chain pass through."""

    def test_valid_artifact_passes(self):
        payload = _valid_artifact_payload()
        resolver = _wrap_profile_resolver(_make_resolver(payload))
        result = resolver("valid")
        assert result is payload

    def test_valid_nested_artifact_passes(self):
        inner = _valid_artifact_payload()
        profile = {"name": "alice", "derived_artifact_admissibility": inner}
        resolver = _wrap_profile_resolver(_make_resolver(profile))
        result = resolver("valid-nested")
        assert result is profile


class TestInstallDeliveryGate:
    """install_delivery_gate wires onto a router stub."""

    def test_wraps_profile_resolver(self):
        profile = {"name": "bob"}
        router = SimpleNamespace(profile_resolver=_make_resolver(profile))
        original = router.profile_resolver
        install_delivery_gate(router)
        assert router.profile_resolver is not original
        # Still returns the same profile for plain dicts
        assert router.profile_resolver("bob") is profile

    def test_skips_when_no_resolver(self):
        router = SimpleNamespace(profile_resolver=None)
        install_delivery_gate(router)
        assert router.profile_resolver is None
