"""WQ-178 — Integration tests: candidate formation through all construction gates.

Findings: No production code path currently constructs candidate_state dicts
with the four new required fields (source_artifact_classes, formation_input_provenance,
field_authority_map, source_reference). CandidateConstructionGate is not imported
or invoked by any production code — only unit tests exercise it. This is a wiring
gap, not a gate logic defect. See WQ-182 for the routing ticket.
"""

from __future__ import annotations

import unittest

from .construction_gates import (
    CandidateConstructionGate,
    MISSING_GROUNDING_MAP,
    MISSING_FORMATION_PROVENANCE,
    MISSING_FIELD_AUTHORITY_MAP,
    MISSING_SOURCE_REFERENCE,
)


def _full_candidate() -> dict:
    """Build a fully-formed candidate with all four new required fields."""
    return {
        "candidate_admissibility": {
            "provenance": {
                "source_id": "wq_178_test",
                "authority_class": "context",
                "produced_at": "2026-04-07T12:00:00Z",
                "context_state_at": "state_001",
                "provenance_chain": [],
            },
            "authority_context": {
                "actor_id": "test",
                "role": "system",
                "capability_set": ["candidate_formation"],
                "timestamp_t": "2026-04-07T12:00:00Z",
            },
            "source_artifacts": ["context_doc_001"],
            "freshness_marker": "state_001",
            "admissibility_class": "constructable-authoritative",
        },
        "source_artifact_classes": {
            "allowed_classes": ["context_artifact"],
            "grounding_map": {
                "context_doc_001": "context_artifact",
            },
        },
        "formation_input_provenance": [
            {
                "source_id": "context_doc_001",
                "authority_class": "context",
                "produced_at": "2026-04-07T12:00:00Z",
                "context_state_at": "2026-04-07T12:00:00Z",
                "provenance_chain": [],
            }
        ],
        "field_authority_map": {
            "candidate_admissibility.provenance.source_id": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.provenance.authority_class": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.provenance.produced_at": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.provenance.context_state_at": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.provenance.provenance_chain": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.authority_context.actor_id": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.authority_context.role": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.authority_context.capability_set": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.authority_context.timestamp_t": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.source_artifacts": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.freshness_marker": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
            "candidate_admissibility.admissibility_class": {
                "source_class": "context_artifact",
                "authority_class": "authoritative",
                "source_artifact_id": "context_doc_001",
            },
        },
        "source_reference": [
            {
                "artifact_path": "context/governance/candidate_state_schema.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }


class TestFullCandidatePassesAllGates(unittest.TestCase):
    """A fully-formed candidate passes all construction gates."""

    def test_valid_candidate_passes(self):
        candidate = _full_candidate()
        result = CandidateConstructionGate().validate(candidate)
        self.assertTrue(
            result.ok,
            f"Expected ok=True, got failure: {result.failure_type} — {result.detail}",
        )


class TestMissingFieldRejections(unittest.TestCase):
    """Each missing required field fires the correct failure mode."""

    def test_missing_source_artifact_classes(self):
        candidate = _full_candidate()
        del candidate["source_artifact_classes"]
        result = CandidateConstructionGate().validate(candidate)
        self.assertFalse(result.ok)
        self.assertEqual(result.failure_type, MISSING_GROUNDING_MAP)

    def test_missing_formation_input_provenance(self):
        candidate = _full_candidate()
        del candidate["formation_input_provenance"]
        result = CandidateConstructionGate().validate(candidate)
        self.assertFalse(result.ok)
        self.assertEqual(result.failure_type, MISSING_FORMATION_PROVENANCE)

    def test_missing_field_authority_map(self):
        candidate = _full_candidate()
        del candidate["field_authority_map"]
        result = CandidateConstructionGate().validate(candidate)
        self.assertFalse(result.ok)
        self.assertEqual(result.failure_type, MISSING_FIELD_AUTHORITY_MAP)

    def test_missing_source_reference(self):
        candidate = _full_candidate()
        del candidate["source_reference"]
        result = CandidateConstructionGate().validate(candidate)
        self.assertFalse(result.ok)
        self.assertEqual(result.failure_type, MISSING_SOURCE_REFERENCE)


if __name__ == "__main__":
    unittest.main()
