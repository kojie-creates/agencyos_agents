"""
WQ-168 — Source Artifact Classes and Grounding Map on Candidate State

Tests for source_artifact_classes block and grounding_map validation
in CandidateConstructionGate, per candidate_state_schema.md (WQ-117) sections 2, 3, 6.
"""

import pytest

from src.protocols.runtime.admissibility.construction_gates import (
    CandidateConstructionGate,
    MISSING_GROUNDING_MAP,
    UNMAPPED_SOURCE_ARTIFACT,
    DISALLOWED_SOURCE_CLASS,
    _get_value_bearing_fields,
)


def _make_valid_candidate(**overrides):
    """Build a minimal valid candidate dict, with optional overrides."""
    candidate = {
        "candidate_admissibility": {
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
        },
        "source_artifact_classes": {
            "allowed_classes": ["context_artifact", "context_event"],
            "grounding_map": {
                "artifact_a": "context_artifact",
                "artifact_b": "context_event",
            },
        },
        "formation_input_provenance": [
            {
                "source_id": "artifact_a",
                "authority_class": "context",
                "produced_at": "2025-04-05T00:00:00Z",
                "context_state_at": "2025-04-05T00:00:00Z",
                "provenance_chain": [],
            }
        ],
        "source_reference": [
            {
                "artifact_path": "context/schemas/candidate_state_schema.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    candidate.update(overrides)
    # WQ-175: add field_authority_map covering all value-bearing fields
    candidate["field_authority_map"] = {}
    for f in _get_value_bearing_fields(candidate):
        candidate["field_authority_map"][f] = {
            "source_class": "context_artifact",
            "authority_class": "authoritative",
            "source_artifact_id": "artifact_a",
        }
    return candidate


@pytest.fixture
def gate():
    return CandidateConstructionGate()


class TestValidMapping:
    """Valid source_artifact_classes and grounding_map should pass."""

    def test_valid_candidate_passes(self, gate):
        result = gate.validate(_make_valid_candidate())
        assert result.ok is True
        assert result.failure_type is None

    def test_valid_with_single_artifact(self, gate):
        candidate = _make_valid_candidate()
        candidate["candidate_admissibility"]["source_artifacts"] = ["artifact_a"]
        candidate["source_artifact_classes"]["grounding_map"] = {
            "artifact_a": "context_artifact",
        }
        result = gate.validate(candidate)
        assert result.ok is True


class TestMissingGroundingMap:
    """Missing source_artifact_classes block or grounding_map -> MISSING_GROUNDING_MAP."""

    def test_missing_source_artifact_classes_block(self, gate):
        candidate = _make_valid_candidate()
        del candidate["source_artifact_classes"]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_GROUNDING_MAP

    def test_empty_allowed_classes(self, gate):
        candidate = _make_valid_candidate()
        candidate["source_artifact_classes"]["allowed_classes"] = []
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_GROUNDING_MAP

    def test_missing_grounding_map_key(self, gate):
        candidate = _make_valid_candidate()
        del candidate["source_artifact_classes"]["grounding_map"]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_GROUNDING_MAP

    def test_empty_grounding_map(self, gate):
        candidate = _make_valid_candidate()
        candidate["source_artifact_classes"]["grounding_map"] = {}
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_GROUNDING_MAP


class TestUnmappedSourceArtifact:
    """Artifact in source_artifacts with no grounding_map entry -> UNMAPPED_SOURCE_ARTIFACT."""

    def test_unmapped_artifact(self, gate):
        candidate = _make_valid_candidate()
        # Add a third source artifact without mapping it
        candidate["candidate_admissibility"]["source_artifacts"].append("artifact_c")
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == UNMAPPED_SOURCE_ARTIFACT
        assert "artifact_c" in result.detail

    def test_partial_mapping(self, gate):
        candidate = _make_valid_candidate()
        # Remove one mapping
        del candidate["source_artifact_classes"]["grounding_map"]["artifact_b"]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == UNMAPPED_SOURCE_ARTIFACT
        assert "artifact_b" in result.detail


class TestDisallowedSourceClass:
    """Artifact class in grounding_map not in allowed_classes -> DISALLOWED_SOURCE_CLASS."""

    def test_disallowed_class(self, gate):
        candidate = _make_valid_candidate()
        # Map artifact_b to a class not in allowed_classes
        candidate["source_artifact_classes"]["grounding_map"][
            "artifact_b"
        ] = "implicit_context"
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == DISALLOWED_SOURCE_CLASS
        assert "implicit_context" in result.detail

    def test_class_not_in_allowed_list(self, gate):
        candidate = _make_valid_candidate()
        candidate["source_artifact_classes"]["grounding_map"][
            "artifact_a"
        ] = "exploratory_reasoning_artifact"
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == DISALLOWED_SOURCE_CLASS
        assert "exploratory_reasoning_artifact" in result.detail
