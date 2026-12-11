"""
WQ-194 -- Upgrade Profile Candidate Payloads to Activate Construction Gates

Tests that profile_resolver with a cached profile produces a payload that
passes CandidateConstructionGate, and that deliberately broken payloads
(missing source_artifact_classes) cause the resolver to return None.
"""

import json
import pytest
from unittest.mock import patch

from src.protocols.runtime.admissibility.construction_gates import (
    CandidateConstructionGate,
    _get_value_bearing_fields,
)
from src.protocols.runtime.resolution.profile_resolver import (
    profile_resolver,
    _materialize_cached_profile,
    PROFILE_CACHE_ROOT,
)


def _plain_profile_payload():
    """A plain profile dict with no pre-existing candidate_state fields."""
    return {
        "display_name": "Test User",
        "primary_use_case": "consulting",
        "target_audience": "executives",
        "biggest_current_friction": "visibility",
        "desired_outcome": "authority",
        "summary": "Expert consultant.",
        "profile_context": "Deep domain expertise.",
        "reflection": "Grounded in practice.",
        "source_type": "profile",
    }


def _write_cache(slug, payload, tmp_path):
    cache_file = tmp_path / f"{slug}.json"
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path


class TestPayloadUpgradePassesGate:
    """Profile resolver with a cached profile produces payload that passes CandidateConstructionGate."""

    def test_resolver_returns_result_with_gate_passing(self, tmp_path):
        slug = "test-user"
        payload = _plain_profile_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch("runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"),
            patch("runtime.resolution.profile_resolver.DELIVERED_ROOT", tmp_path / "delivered"),
            patch("runtime.resolution.profile_resolver.generate_adapted_agents", return_value=None),
        ):
            result = profile_resolver(slug)

        assert result is not None
        assert result["slug"] == slug
        assert result["name"] == "Test User"
        assert "profile_json_path" in result

    def test_materialized_profile_json_has_candidate_fields(self, tmp_path):
        slug = "test-user"
        payload = _plain_profile_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch("runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"),
            patch("runtime.resolution.profile_resolver.DELIVERED_ROOT", tmp_path / "delivered"),
            patch("runtime.resolution.profile_resolver.generate_adapted_agents", return_value=None),
        ):
            result = profile_resolver(slug)

        assert result is not None
        profile_json = json.loads(
            (tmp_path / "staged" / slug / "profile.json").read_text(encoding="utf-8")
        )
        assert "candidate_admissibility" in profile_json
        assert "source_artifact_classes" in profile_json
        assert "formation_input_provenance" in profile_json
        assert "source_reference" in profile_json
        assert "field_authority_map" in profile_json
        assert profile_json["candidate_admissibility"]["admissibility_class"] == "constructable-authoritative"

    def test_enriched_payload_validates_standalone(self, tmp_path):
        """The enriched normalized_profile independently passes CandidateConstructionGate."""
        slug = "test-user"
        payload = _plain_profile_payload()

        with (
            patch("runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"),
            patch("runtime.resolution.profile_resolver.DELIVERED_ROOT", tmp_path / "delivered"),
            patch("runtime.resolution.profile_resolver.generate_adapted_agents", return_value=None),
        ):
            _staged, enriched = _materialize_cached_profile(slug, payload)

        gate = CandidateConstructionGate()
        result = gate.validate(enriched)
        assert result.ok, f"Gate failed: {result.failure_type} -- {result.detail}"


class TestBrokenPayloadRejected:
    """Profile resolver with deliberately broken payload (missing source_artifact_classes) returns None."""

    def test_resolver_returns_none_when_source_artifact_classes_stripped(self, tmp_path):
        slug = "test-user"
        payload = _plain_profile_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        # Patch _materialize_cached_profile to strip source_artifact_classes from enriched payload
        original_materialize = _materialize_cached_profile

        def _broken_materialize(s, p):
            staged, enriched = original_materialize(s, p)
            del enriched["source_artifact_classes"]
            return staged, enriched

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch("runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"),
            patch("runtime.resolution.profile_resolver.DELIVERED_ROOT", tmp_path / "delivered"),
            patch("runtime.resolution.profile_resolver.generate_adapted_agents", return_value=None),
            patch("runtime.resolution.profile_resolver._materialize_cached_profile", _broken_materialize),
        ):
            result = profile_resolver(slug)

        assert result is None
