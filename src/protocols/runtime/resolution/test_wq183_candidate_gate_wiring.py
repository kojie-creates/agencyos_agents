"""
WQ-183 -- Wire CandidateConstructionGate into Profile Resolution Path

Tests that profile_resolver correctly invokes the construction gate when
the payload carries candidate_admissibility, skips it for plain profile
payloads, and rejects incomplete candidate_state payloads.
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
    PROFILE_CACHE_ROOT,
)


def _plain_profile_payload():
    """A plain profile dict with no candidate_admissibility -- the current norm."""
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


def _valid_candidate_payload():
    """A payload carrying full candidate_state fields alongside profile fields."""
    base = _plain_profile_payload()
    base["candidate_admissibility"] = {
        "provenance": {
            "source_id": "turn_1",
            "authority_class": "context",
            "produced_at": "2025-04-05T00:00:00Z",
            "context_state_at": "state_001",
            "provenance_chain": [],
        },
        "authority_context": {
            "actor_id": "claude",
            "role": "system",
            "capability_set": ["candidate_formation"],
            "timestamp_t": "2025-04-05T00:00:00Z",
        },
        "source_artifacts": ["artifact_a", "artifact_b"],
        "freshness_marker": "state_001",
        "admissibility_class": "constructable-authoritative",
    }
    base["source_artifact_classes"] = {
        "allowed_classes": ["context_artifact", "context_event"],
        "grounding_map": {
            "artifact_a": "context_artifact",
            "artifact_b": "context_event",
        },
    }
    base["formation_input_provenance"] = [
        {
            "source_id": "artifact_a",
            "authority_class": "context",
            "produced_at": "2025-04-05T00:00:00Z",
            "context_state_at": "2025-04-05T00:00:00Z",
            "provenance_chain": [],
        }
    ]
    base["source_reference"] = [
        {
            "artifact_path": "context/schemas/candidate_state_schema.md",
            "artifact_class": "context",
            "resolution_status": "resolved",
        }
    ]
    # Build field_authority_map covering all value-bearing fields
    base["field_authority_map"] = {}
    for f in _get_value_bearing_fields(base):
        base["field_authority_map"][f] = {
            "source_class": "context_artifact",
            "authority_class": "authoritative",
            "source_artifact_id": "artifact_a",
        }
    return base


def _incomplete_candidate_payload():
    """Payload with candidate_admissibility but missing source_artifact_classes."""
    base = _plain_profile_payload()
    base["candidate_admissibility"] = {
        "provenance": {
            "source_id": "turn_1",
            "authority_class": "context",
            "produced_at": "2025-04-05T00:00:00Z",
            "context_state_at": "state_001",
            "provenance_chain": [],
        },
        "authority_context": {
            "actor_id": "claude",
            "role": "system",
            "capability_set": ["candidate_formation"],
            "timestamp_t": "2025-04-05T00:00:00Z",
        },
        "source_artifacts": ["artifact_a"],
        "freshness_marker": "state_001",
        "admissibility_class": "constructable-authoritative",
    }
    # Deliberately omit source_artifact_classes, formation_input_provenance,
    # field_authority_map, source_reference to trigger gate rejection
    return base


def _write_cache(slug, payload, tmp_path):
    """Write a profile cache JSON file and patch PROFILE_CACHE_ROOT."""
    cache_file = tmp_path / f"{slug}.json"
    cache_file.write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path


class TestPlainProfilePayload:
    """Plain profile payload -- WQ-194 injects candidate_state fields, gate validates, resolver works."""

    def test_resolver_returns_hydrated_dict(self, tmp_path):
        slug = "test-user"
        payload = _plain_profile_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch(
                "runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"
            ),
            patch(
                "runtime.resolution.profile_resolver.DELIVERED_ROOT",
                tmp_path / "delivered",
            ),
            patch(
                "runtime.resolution.profile_resolver.generate_adapted_agents",
                return_value=None,
            ),
        ):
            result = profile_resolver(slug)

        assert result is not None
        assert result["slug"] == slug
        assert result["name"] == "Test User"
        assert "profile_json_path" in result


class TestIncompleteCandidate:
    """WQ-194: Incomplete raw cache payloads are enriched during materialization.

    The gate now validates the enriched payload, so a cache payload missing
    source_artifact_classes still passes -- materialization injects all fields.
    The rejection path is tested via post-materialization corruption in
    test_wq194_payload_upgrade.py::TestBrokenPayloadRejected.
    """

    def test_resolver_returns_result_after_enrichment(self, tmp_path):
        slug = "test-user"
        payload = _incomplete_candidate_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch(
                "runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"
            ),
            patch(
                "runtime.resolution.profile_resolver.DELIVERED_ROOT",
                tmp_path / "delivered",
            ),
            patch(
                "runtime.resolution.profile_resolver.generate_adapted_agents",
                return_value=None,
            ),
        ):
            result = profile_resolver(slug)

        assert result is not None
        assert result["slug"] == slug


class TestCompleteCandidatePayload:
    """Payload with complete candidate_state fields -- gate passes, resolver returns dict."""

    def test_resolver_returns_hydrated_dict(self, tmp_path):
        slug = "test-user"
        payload = _valid_candidate_payload()
        cache_root = _write_cache(slug, payload, tmp_path)

        with (
            patch("runtime.resolution.profile_resolver.PROFILE_CACHE_ROOT", cache_root),
            patch(
                "runtime.resolution.profile_resolver.STAGED_ROOT", tmp_path / "staged"
            ),
            patch(
                "runtime.resolution.profile_resolver.DELIVERED_ROOT",
                tmp_path / "delivered",
            ),
            patch(
                "runtime.resolution.profile_resolver.generate_adapted_agents",
                return_value=None,
            ),
        ):
            result = profile_resolver(slug)

        assert result is not None
        assert result["slug"] == slug
        assert result["name"] == "Test User"
        assert "profile_json_path" in result
