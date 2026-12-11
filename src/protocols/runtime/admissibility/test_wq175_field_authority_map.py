"""
WQ-175 — Field Authority Map Validation on Candidate State

Tests for field_authority_map enforcement in CandidateConstructionGate,
per field_authority_tracking.md (WQ-174) sections 1-9.

Testability requirements from section 9:
  1. MISSING_FIELD_AUTHORITY_MAP when map absent
  2. FIELD_AUTHORITY_DANGLING_REFERENCE when artifact not in source_artifacts
  3. FIELD_AUTHORITY_CLASS_MISMATCH when source_class contradicts grounding_map
  4. FIELD_AUTHORITY_ILLEGAL_PROMOTION when non-authoritative source marked authoritative
  5. FIELD_AUTHORITY_INCOMPLETE_MAP when authoritative candidate omits fields
  6. FIELD_CANDIDATE_AUTHORITY_CONFLICT when candidate/field authority contradict
  7. UNMARKED_NON_AUTHORITATIVE_FIELD structurally enforced through field authority map
  8. Authoritative candidates with complete, consistent maps pass
  9. Non-authoritative candidates with mixed authority and correct marker pass
"""

import pytest

from src.protocols.runtime.admissibility.construction_gates import (
    CandidateConstructionGate,
    MISSING_FIELD_AUTHORITY_MAP,
    FIELD_AUTHORITY_DANGLING_REFERENCE,
    FIELD_AUTHORITY_CLASS_MISMATCH,
    FIELD_AUTHORITY_ILLEGAL_PROMOTION,
    FIELD_AUTHORITY_INCOMPLETE_MAP,
    FIELD_CANDIDATE_AUTHORITY_CONFLICT,
    UNMARKED_NON_AUTHORITATIVE_FIELD,
    _get_value_bearing_fields,
)


@pytest.fixture
def gate():
    return CandidateConstructionGate()


def _authoritative_candidate(**overrides):
    """Build a valid constructable-authoritative candidate with complete field_authority_map."""
    candidate = {
        "candidate_admissibility": {
            "provenance": {
                "source_id": "turn_1",
                "authority_class": "context",
                "produced_at": "2026-04-06T00:00:00Z",
                "context_state_at": "state_001",
                "provenance_chain": [],
            },
            "authority_context": {
                "actor_id": "claude",
                "role": "system",
                "capability_set": ["candidate_formation"],
                "timestamp_t": "2026-04-06T00:00:00Z",
            },
            "source_artifacts": ["artifact_a"],
            "freshness_marker": "state_001",
            "admissibility_class": "constructable-authoritative",
        },
        "source_artifact_classes": {
            "allowed_classes": ["context_artifact"],
            "grounding_map": {
                "artifact_a": "context_artifact",
            },
        },
        "formation_input_provenance": [
            {
                "source_id": "artifact_a",
                "authority_class": "context",
                "produced_at": "2026-04-06T00:00:00Z",
                "context_state_at": "2026-04-06T00:00:00Z",
                "provenance_chain": [],
            }
        ],
        "source_reference": [
            {
                "artifact_path": "context/governance/field_authority_tracking.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    # Build a complete field_authority_map covering all value-bearing fields
    # We need to compute this AFTER building the candidate (minus the map itself)
    # so first set an empty map, compute fields, then fill.
    candidate["field_authority_map"] = {}
    value_fields = _get_value_bearing_fields(candidate)
    fam = {}
    for f in value_fields:
        fam[f] = {
            "source_class": "context_artifact",
            "authority_class": "authoritative",
            "source_artifact_id": "artifact_a",
        }
    candidate["field_authority_map"] = fam
    candidate.update(overrides)
    return candidate


def _non_authoritative_candidate(**overrides):
    """Build a valid constructable-non-authoritative candidate with mixed field authority."""
    candidate = {
        "candidate_admissibility": {
            "provenance": {
                "source_id": "turn_2",
                "authority_class": "non-authoritative",
                "produced_at": "2026-04-06T00:00:00Z",
                "context_state_at": "state_001",
                "provenance_chain": [],
            },
            "authority_context": {
                "actor_id": "claude",
                "role": "system",
                "capability_set": ["candidate_formation"],
                "timestamp_t": "2026-04-06T00:00:00Z",
            },
            "source_artifacts": ["artifact_a", "exploration_001"],
            "freshness_marker": "state_001",
            "admissibility_class": "constructable-non-authoritative",
        },
        "source_artifact_classes": {
            "allowed_classes": ["context_artifact", "exploratory_reasoning_artifact"],
            "grounding_map": {
                "artifact_a": "context_artifact",
                "exploration_001": "exploratory_reasoning_artifact",
            },
        },
        "non_authoritative_marker": {
            "reason": "Field 'proposed_approach' from exploratory reasoning",
            "usage_constraint": "context-only",
            "source_of_unverifiability": "exploratory_reasoning",
        },
        "proposed_approach": "some exploratory value",
        "formation_input_provenance": [
            {
                "source_id": "artifact_a",
                "authority_class": "context",
                "produced_at": "2026-04-06T00:00:00Z",
                "context_state_at": "2026-04-06T00:00:00Z",
                "provenance_chain": [],
            }
        ],
        "source_reference": [
            {
                "artifact_path": "context/governance/field_authority_tracking.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    # Build field_authority_map with mixed authority
    candidate["field_authority_map"] = {}
    value_fields = _get_value_bearing_fields(candidate)
    fam = {}
    for f in value_fields:
        if f == "proposed_approach":
            fam[f] = {
                "source_class": "exploratory_reasoning_artifact",
                "authority_class": "non-authoritative",
                "source_artifact_id": "exploration_001",
            }
        else:
            fam[f] = {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "artifact_a",
            }
    candidate["field_authority_map"] = fam
    candidate.update(overrides)
    return candidate


# --------------------------------------------------------------------------
# Test 1: MISSING_FIELD_AUTHORITY_MAP when map absent
# --------------------------------------------------------------------------


class TestMissingFieldAuthorityMap:

    def test_absent_map(self, gate):
        candidate = _authoritative_candidate()
        del candidate["field_authority_map"]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FIELD_AUTHORITY_MAP

    def test_null_map(self, gate):
        candidate = _authoritative_candidate()
        candidate["field_authority_map"] = None
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FIELD_AUTHORITY_MAP

    def test_non_dict_map(self, gate):
        candidate = _authoritative_candidate()
        candidate["field_authority_map"] = ["not", "a", "dict"]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FIELD_AUTHORITY_MAP


# --------------------------------------------------------------------------
# Test 2: FIELD_AUTHORITY_DANGLING_REFERENCE
# --------------------------------------------------------------------------


class TestDanglingReference:

    def test_artifact_not_in_source_artifacts(self, gate):
        candidate = _authoritative_candidate()
        # Add an entry referencing a non-existent artifact
        candidate["field_authority_map"]["some_field"] = {
            "source_class": "context_artifact",
            "authority_class": "authoritative",
            "source_artifact_id": "nonexistent_artifact",
        }
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == FIELD_AUTHORITY_DANGLING_REFERENCE


# --------------------------------------------------------------------------
# Test 3: FIELD_AUTHORITY_CLASS_MISMATCH
# --------------------------------------------------------------------------


class TestClassMismatch:

    def test_source_class_contradicts_grounding_map(self, gate):
        candidate = _authoritative_candidate()
        # Pick any field and set a wrong source_class
        first_field = next(iter(candidate["field_authority_map"]))
        candidate["field_authority_map"][first_field]["source_class"] = "wrong_class"
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == FIELD_AUTHORITY_CLASS_MISMATCH


# --------------------------------------------------------------------------
# Test 4: FIELD_AUTHORITY_ILLEGAL_PROMOTION
# --------------------------------------------------------------------------


class TestIllegalPromotion:

    def test_non_authoritative_source_marked_authoritative(self, gate):
        candidate = _non_authoritative_candidate()
        # Change the exploratory field to claim authoritative
        candidate["field_authority_map"]["proposed_approach"][
            "authority_class"
        ] = "authoritative"
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == FIELD_AUTHORITY_ILLEGAL_PROMOTION


# --------------------------------------------------------------------------
# Test 5: FIELD_AUTHORITY_INCOMPLETE_MAP
# --------------------------------------------------------------------------


class TestIncompleteMap:

    def test_authoritative_candidate_missing_field_in_map(self, gate):
        candidate = _authoritative_candidate()
        # Remove one entry from the map
        first_field = next(iter(candidate["field_authority_map"]))
        del candidate["field_authority_map"][first_field]
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == FIELD_AUTHORITY_INCOMPLETE_MAP


# --------------------------------------------------------------------------
# Test 6: FIELD_CANDIDATE_AUTHORITY_CONFLICT
# --------------------------------------------------------------------------


class TestCandidateAuthorityConflict:

    def test_authoritative_candidate_with_non_authoritative_field(self, gate):
        candidate = _authoritative_candidate()
        # Mark one field as non-authoritative on an authoritative candidate
        first_field = next(iter(candidate["field_authority_map"]))
        candidate["field_authority_map"][first_field][
            "authority_class"
        ] = "non-authoritative"
        result = gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == FIELD_CANDIDATE_AUTHORITY_CONFLICT


# --------------------------------------------------------------------------
# Test 7: UNMARKED_NON_AUTHORITATIVE_FIELD structural enforcement
# --------------------------------------------------------------------------


class TestUnmarkedNonAuthoritativeField:

    def test_structural_enforcement_via_incomplete_map(self, gate):
        """UNMARKED_NON_AUTHORITATIVE_FIELD is structurally enforced:
        an authoritative candidate missing a field from the map gets
        FIELD_AUTHORITY_INCOMPLETE_MAP, which prevents unmarked fields."""
        candidate = _authoritative_candidate()
        first_field = next(iter(candidate["field_authority_map"]))
        del candidate["field_authority_map"][first_field]
        result = gate.validate(candidate)
        assert result.ok is False
        # The structural enforcement produces FIELD_AUTHORITY_INCOMPLETE_MAP
        assert result.failure_type == FIELD_AUTHORITY_INCOMPLETE_MAP


# --------------------------------------------------------------------------
# Test 8: Authoritative candidates with complete, consistent maps pass
# --------------------------------------------------------------------------


class TestAuthoritativePass:

    def test_complete_authoritative_passes(self, gate):
        candidate = _authoritative_candidate()
        result = gate.validate(candidate)
        assert (
            result.ok is True
        ), f"Expected ok=True, got: {result.failure_type} / {result.detail}"
        assert result.failure_type is None


# --------------------------------------------------------------------------
# Test 9: Non-authoritative candidates with mixed authority + marker pass
# --------------------------------------------------------------------------


class TestNonAuthoritativePass:

    def test_mixed_authority_with_marker_passes(self, gate):
        candidate = _non_authoritative_candidate()
        result = gate.validate(candidate)
        assert (
            result.ok is True
        ), f"Expected ok=True, got: {result.failure_type} / {result.detail}"
        assert result.failure_type is None
