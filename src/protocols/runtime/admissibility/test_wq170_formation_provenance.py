"""
WQ-170 — Formation Input Provenance Structure Tests

Validates formation_input_provenance enforcement on CandidateConstructionGate.
Per candidate_formation_admissibility.md S2, every formation input must carry:
  source_id, authority_class, produced_at, context_state_at, provenance_chain
"""

import pytest
from .construction_gates import (
    CandidateConstructionGate,
    MISSING_FORMATION_PROVENANCE,
    INCOMPLETE_PROVENANCE,
    _get_value_bearing_fields,
)


def _valid_candidate(**overrides):
    """Build a fully valid candidate dict, with optional overrides at root level."""
    candidate = {
        "candidate_id": "cand_170_001",
        "formed_at": "2025-04-05T14:30:00Z",
        "formation_context": "turn_5",
        "candidate_admissibility": {
            "provenance": {
                "source_id": "turn_5",
                "authority_class": "context",
                "produced_at": "2025-04-05T14:30:00Z",
                "context_state_at": "state_004",
                "provenance_chain": [],
            },
            "authority_context": {
                "actor_id": "claude",
                "role": "system",
                "capability_set": ["candidate_formation"],
                "timestamp_t": "2025-04-05T14:30:00Z",
            },
            "source_artifacts": ["formation_admissibility_contract.md"],
            "freshness_marker": "state_004",
            "admissibility_class": "constructable-authoritative",
        },
        "source_artifact_classes": {
            "allowed_classes": ["context_artifact"],
            "grounding_map": {
                "formation_admissibility_contract.md": "context_artifact"
            },
        },
        "formation_input_provenance": [
            {
                "source_id": "formation_admissibility_contract.md",
                "authority_class": "context",
                "produced_at": "2025-04-05T14:30:00Z",
                "context_state_at": "2025-04-05T14:30:00Z",
                "provenance_chain": [],
            }
        ],
        "source_reference": [
            {
                "artifact_path": "context/governance/formation_admissibility_contract.md",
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
            "source_artifact_id": "formation_admissibility_contract.md",
        }
    return candidate


class TestFormationInputProvenance:
    """Tests for WQ-170 formation_input_provenance enforcement."""

    def setup_method(self):
        self.gate = CandidateConstructionGate()

    def test_complete_provenance_passes(self):
        """Candidate with valid formation_input_provenance passes."""
        candidate = _valid_candidate()
        result = self.gate.validate(candidate)
        assert result.ok is True
        assert result.failure_type is None

    def test_multiple_provenance_entries_pass(self):
        """Candidate with multiple valid provenance entries passes."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_a",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "2025-04-05T14:30:00Z",
                    "provenance_chain": [],
                },
                {
                    "source_id": "artifact_b",
                    "authority_class": "derived",
                    "produced_at": "2025-04-05T14:31:00Z",
                    "context_state_at": "2025-04-05T14:31:00Z",
                    "provenance_chain": ["artifact_a"],
                },
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    def test_missing_provenance_field_rejected(self):
        """Candidate without formation_input_provenance field is rejected."""
        candidate = _valid_candidate()
        del candidate["formation_input_provenance"]
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FORMATION_PROVENANCE
        assert "formation_input_provenance" in result.missing_fields

    def test_empty_provenance_list_rejected(self):
        """Candidate with empty formation_input_provenance list is rejected."""
        candidate = _valid_candidate(formation_input_provenance=[])
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FORMATION_PROVENANCE

    def test_entry_missing_source_id_rejected(self):
        """Provenance entry missing source_id is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    # source_id missing
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "2025-04-05T14:30:00Z",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE
        assert any("source_id" in f for f in result.missing_fields)

    def test_entry_missing_authority_class_rejected(self):
        """Provenance entry missing authority_class is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    # authority_class missing
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "2025-04-05T14:30:00Z",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_entry_missing_produced_at_rejected(self):
        """Provenance entry missing produced_at is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    # produced_at missing
                    "context_state_at": "2025-04-05T14:30:00Z",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_entry_missing_context_state_at_rejected(self):
        """Provenance entry missing context_state_at is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    # context_state_at missing
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_entry_empty_context_state_at_rejected(self):
        """Provenance entry with empty context_state_at is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_entry_missing_provenance_chain_rejected(self):
        """Provenance entry missing provenance_chain is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "2025-04-05T14:30:00Z",
                    # provenance_chain missing
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_entry_non_dict_rejected(self):
        """Provenance entry that is not a dict is rejected."""
        candidate = _valid_candidate(formation_input_provenance=["not_a_dict"])
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE

    def test_context_state_at_without_timestamp_pattern_rejected(self):
        """context_state_at that does not look like a timestamp is rejected."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "just_a_string",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == INCOMPLETE_PROVENANCE
        assert any("context_state_at" in f for f in result.missing_fields)

    def test_context_state_at_iso_date_without_T_passes(self):
        """context_state_at with ISO date pattern (YYYY-MM-DD) passes."""
        candidate = _valid_candidate(
            formation_input_provenance=[
                {
                    "source_id": "artifact_1",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "2025-04-05",
                    "provenance_chain": [],
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    def test_provenance_not_a_list_rejected(self):
        """formation_input_provenance that is not a list is rejected."""
        candidate = _valid_candidate(formation_input_provenance={"not": "a list"})
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_FORMATION_PROVENANCE
