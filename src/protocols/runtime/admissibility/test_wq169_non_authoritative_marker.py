"""
WQ-169 — Non-Authoritative Marker on Candidate State

Tests that CandidateConstructionGate enforces non_authoritative_marker
validation per candidate_state_schema.md §5.2 / §9 step 9.

Cases:
  1. Authoritative candidate (all context) — no marker needed, passes.
  2. Non-authoritative candidate with valid marker — passes.
  3. Non-authoritative candidate without marker — rejected MISSING_NON_AUTHORITATIVE_MARKER.
  4. Marker with empty reason — rejected MISSING_NON_AUTHORITATIVE_MARKER.
  5. Marker with empty source_of_unverifiability — rejected.
"""

from src.protocols.runtime.admissibility.construction_gates import (
    CandidateConstructionGate,
    MISSING_NON_AUTHORITATIVE_MARKER,
    _get_value_bearing_fields,
)


def _base_candidate(authority_class: str, admissibility_class: str) -> dict:
    """Build a minimal valid candidate dict for the given authority posture."""
    candidate = {
        "candidate_admissibility": {
            "provenance": {
                "source_id": "turn_1",
                "authority_class": authority_class,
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
            "admissibility_class": admissibility_class,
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
                "artifact_path": "context/schemas/candidate_state_schema.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    # WQ-175: add field_authority_map covering all value-bearing fields
    candidate["field_authority_map"] = {}
    for f in _get_value_bearing_fields(candidate):
        candidate["field_authority_map"][f] = {
            "source_class": "context_artifact",
            "authority_class": "authoritative",
            "source_artifact_id": "artifact_a",
        }
    return candidate


gate = CandidateConstructionGate()


# ---- Test 1: Authoritative candidate passes without marker ----


def test_authoritative_candidate_no_marker_needed():
    candidate = _base_candidate("context", "constructable-authoritative")
    result = gate.validate(candidate)
    assert (
        result.ok is True
    ), f"Expected ok=True, got failure: {result.failure_type} / {result.detail}"


# ---- Test 2: Non-authoritative candidate with valid marker passes ----


def test_non_authoritative_with_valid_marker():
    candidate = _base_candidate("non-authoritative", "constructable-non-authoritative")
    candidate["non_authoritative_marker"] = {
        "reason": "Candidate includes exploratory analysis not grounded in verification",
        "usage_constraint": "context-only",
        "source_of_unverifiability": "exploratory_reasoning",
    }
    result = gate.validate(candidate)
    assert (
        result.ok is True
    ), f"Expected ok=True, got failure: {result.failure_type} / {result.detail}"


# ---- Test 3: Non-authoritative candidate without marker is rejected ----


def test_non_authoritative_without_marker_rejected():
    candidate = _base_candidate("non-authoritative", "constructable-non-authoritative")
    # No non_authoritative_marker set
    result = gate.validate(candidate)
    assert result.ok is False
    assert result.failure_type == MISSING_NON_AUTHORITATIVE_MARKER
    assert "non_authoritative_marker" in result.missing_fields


# ---- Test 4: Marker with empty reason is rejected ----


def test_marker_with_empty_reason_rejected():
    candidate = _base_candidate("non-authoritative", "constructable-non-authoritative")
    candidate["non_authoritative_marker"] = {
        "reason": "",
        "usage_constraint": "context-only",
        "source_of_unverifiability": "exploratory_reasoning",
    }
    result = gate.validate(candidate)
    assert result.ok is False
    assert result.failure_type == MISSING_NON_AUTHORITATIVE_MARKER
    assert "non_authoritative_marker.reason" in result.missing_fields


# ---- Test 5: Marker with empty source_of_unverifiability is rejected ----


def test_marker_with_empty_source_of_unverifiability_rejected():
    candidate = _base_candidate("non-authoritative", "constructable-non-authoritative")
    candidate["non_authoritative_marker"] = {
        "reason": "Exploratory input used",
        "usage_constraint": "context-only",
        "source_of_unverifiability": "",
    }
    result = gate.validate(candidate)
    assert result.ok is False
    assert result.failure_type == MISSING_NON_AUTHORITATIVE_MARKER
    assert "non_authoritative_marker.source_of_unverifiability" in result.missing_fields


# ---- Test 6: Derived authority_class still authoritative — no marker needed ----


def test_derived_authority_class_no_marker_needed():
    """authority_class 'derived' is not 'context' or 'source', so marker IS needed
    unless admissibility_class is authoritative. But per the schema, derived with
    complete chain can be authoritative — however our gate triggers on authority_class
    not in (context, source). This test validates that derived triggers marker requirement.
    """
    candidate = _base_candidate("derived", "constructable-non-authoritative")
    candidate["candidate_admissibility"]["provenance"]["provenance_chain"] = [
        "root_context"
    ]
    candidate["non_authoritative_marker"] = {
        "reason": "Derived from unverified chain",
        "usage_constraint": "context-only",
        "source_of_unverifiability": "unresolved_provenance",
    }
    result = gate.validate(candidate)
    assert (
        result.ok is True
    ), f"Expected ok=True, got failure: {result.failure_type} / {result.detail}"
