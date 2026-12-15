"""
WQ-120 — Test Construction Gates
WQ-125 — Extended tests for existence gating across all state construction paths

Comprehensive tests for formation-time construction gates.
Validates that missing admissibility structure makes state unconstructable.

Test coverage from:
  - §9 of formation_admissibility_contract.md
  - §12 of candidate_state_schema.md
  - §3.1–§3.4 of global_state_classification_schema.md (WQ-123)
  - §6 of non_authoritative_elimination.md (WQ-124)
"""

import pytest
from .construction_gates import (
    CandidateConstructionGate,
    MemoryEventConstructionGate,
    QueueItemConstructionGate,
    DerivedArtifactConstructionGate,
    ConstructionResult,
    MISSING_ADMISSIBILITY_FIELD,
    MISSING_AUTHORITY_CLASS,
    MISSING_SOURCE_GROUNDING,
    UNCONSTRUCTABLE_OPEN_ITEM,
    UNCONSTRUCTABLE_MEMORY_EVENT,
    MISSING_ADMISSIBILITY_CLASS,
    UNKNOWN_ADMISSIBILITY_CLASS,
    MISSING_SOURCE_PROVENANCE,
    INADMISSIBLE_TURN_MEMORY_WRITE,
    NON_context_MEMORY_SOURCE,
    MISSING_MEMORY_EVENT_FIELD,
    UNCONSTRUCTABLE_DERIVED_ARTIFACT,
    BROKEN_PROVENANCE_CHAIN,
    NON_AUTHORITATIVE_PROMOTION,
    _get_value_bearing_fields,
)


def _add_field_authority_map(
    candidate, source_artifact_id, source_class="context_artifact"
):
    """Add a complete field_authority_map to a candidate dict (WQ-175)."""
    candidate["field_authority_map"] = {}
    for f in _get_value_bearing_fields(candidate):
        candidate["field_authority_map"][f] = {
            "source_class": source_class,
            "authority_class": "authoritative",
            "source_artifact_id": source_artifact_id,
        }
    return candidate


class TestCandidateConstructionGate:
    """Tests for CandidateConstructionGate — §3.1 and §4."""

    def setup_method(self):
        """Set up test fixtures."""
        self.gate = CandidateConstructionGate()

    # Negative Tests: Missing Required Fields

    def test_candidate_missing_admissibility_object(self):
        """Candidate missing candidate_admissibility object fails."""
        candidate = {"candidate_id": "cand_001"}
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD
        assert "candidate_admissibility" in result.missing_fields

    def test_candidate_missing_provenance_object(self):
        """Candidate missing provenance subobject fails."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                # provenance missing
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD

    def test_candidate_missing_source_id(self):
        """Candidate missing provenance.source_id fails."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    # source_id missing
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                "source_artifacts": ["artifact_1"],
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD
        assert "source_id" in result.detail or "source_id" in str(result.missing_fields)

    def test_candidate_missing_authority_class(self):
        """Candidate missing authority_class fails with MISSING_AUTHORITY_CLASS."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    # authority_class missing
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                "source_artifacts": ["artifact_1"],
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_AUTHORITY_CLASS

    def test_candidate_missing_source_artifacts(self):
        """Candidate missing or empty source_artifacts fails with MISSING_SOURCE_GROUNDING."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                "source_artifacts": [],  # empty
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_GROUNDING

    def test_candidate_missing_source_artifacts_field(self):
        """Candidate missing source_artifacts field fails."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                # source_artifacts missing
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_GROUNDING

    def test_candidate_missing_authority_context(self):
        """Candidate missing authority_context fails."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                # authority_context missing
                "source_artifacts": ["artifact_1"],
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD

    def test_candidate_missing_admissibility_class(self):
        """Candidate missing admissibility_class fails."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                "source_artifacts": ["artifact_1"],
                "freshness_marker": "state_004",
                # admissibility_class missing
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD

    def test_candidate_missing_freshness_marker(self):
        """Candidate missing freshness_marker fails with MISSING_ADMISSIBILITY_FIELD."""
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_5",
                    "authority_class": "context",
                    "produced_at": "2025-04-05T14:30:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {},
                "source_artifacts": ["artifact_1"],
                # freshness_marker missing
                "admissibility_class": "constructable-authoritative",
            },
        }
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD
        assert "candidate_admissibility.freshness_marker" in result.missing_fields

    # Positive Tests: Constructable Candidates

    def test_constructable_authoritative_candidate(self):
        """Valid constructable-authoritative candidate passes."""
        candidate = {
            "candidate_id": "cand_001",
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
        _add_field_authority_map(candidate, "formation_admissibility_contract.md")
        result = self.gate.validate(candidate)
        assert result.ok is True
        assert result.failure_type is None

    def test_constructable_non_authoritative_candidate(self):
        """Valid constructable-non-authoritative candidate passes."""
        candidate = {
            "candidate_id": "cand_exp_001",
            "formed_at": "2025-04-05T14:35:00Z",
            "formation_context": "turn_6",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_6",
                    "authority_class": "non-authoritative",
                    "produced_at": "2025-04-05T14:35:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": [],
                },
                "authority_context": {
                    "actor_id": "claude",
                    "role": "system",
                    "capability_set": ["candidate_formation"],
                    "timestamp_t": "2025-04-05T14:35:00Z",
                },
                "source_artifacts": ["schema_analysis_artifact_001"],
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-non-authoritative",
            },
            "source_artifact_classes": {
                "allowed_classes": ["exploratory_reasoning_artifact"],
                "grounding_map": {
                    "schema_analysis_artifact_001": "exploratory_reasoning_artifact"
                },
            },
            "non_authoritative_marker": {
                "reason": "Candidate includes exploratory analysis not grounded in verification",
                "usage_constraint": "context-only",
                "source_of_unverifiability": "exploratory_reasoning",
            },
            "formation_input_provenance": [
                {
                    "source_id": "schema_analysis_artifact_001",
                    "authority_class": "non-authoritative",
                    "produced_at": "2025-04-05T14:35:00Z",
                    "context_state_at": "2025-04-05T14:35:00Z",
                    "provenance_chain": ["context_root"],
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
        # WQ-175: non-authoritative candidate needs field_authority_map
        candidate["field_authority_map"] = {}
        for f in _get_value_bearing_fields(candidate):
            candidate["field_authority_map"][f] = {
                "source_class": "exploratory_reasoning_artifact",
                "authority_class": "non-authoritative",
                "source_artifact_id": "schema_analysis_artifact_001",
            }
        result = self.gate.validate(candidate)
        assert result.ok is True
        assert result.failure_type is None

    def test_constructable_candidate_with_derived_source(self):
        """Valid candidate with derived source and provenance_chain passes."""
        candidate = {
            "candidate_id": "cand_002",
            "formed_at": "2025-04-05T15:00:00Z",
            "formation_context": "turn_7",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_7",
                    "authority_class": "derived",
                    "produced_at": "2025-04-05T15:00:00Z",
                    "context_state_at": "state_004",
                    "provenance_chain": ["context_source", "state_004"],
                },
                "authority_context": {
                    "actor_id": "claude",
                    "role": "system",
                    "capability_set": ["candidate_formation"],
                    "timestamp_t": "2025-04-05T15:00:00Z",
                },
                "source_artifacts": ["derived_artifact_1"],
                "freshness_marker": "state_004",
                "admissibility_class": "constructable-authoritative",
            },
            "source_artifact_classes": {
                "allowed_classes": ["derived_decision_artifact"],
                "grounding_map": {"derived_artifact_1": "derived_decision_artifact"},
            },
            "non_authoritative_marker": {
                "reason": "Derived source with unverified provenance chain",
                "usage_constraint": "context-only",
                "source_of_unverifiability": "unresolved_provenance",
            },
            "formation_input_provenance": [
                {
                    "source_id": "derived_artifact_1",
                    "authority_class": "derived",
                    "produced_at": "2025-04-05T15:00:00Z",
                    "context_state_at": "2025-04-05T15:00:00Z",
                    "provenance_chain": ["context_source", "state_004"],
                }
            ],
            "source_reference": [
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }
        _add_field_authority_map(
            candidate, "derived_artifact_1", "derived_decision_artifact"
        )
        result = self.gate.validate(candidate)
        assert result.ok is True


class TestMemoryEventConstructionGate:
    """Tests for MemoryEventConstructionGate — §3.2 and §2.1."""

    def setup_method(self):
        """Set up test fixtures."""
        self.gate = MemoryEventConstructionGate()

    # Negative Tests: Missing Marker Fields

    def test_memory_event_missing_marker(self):
        """Memory event missing memory_admissibility_marker fails."""
        memory_event = {
            "what": "candidate formed",
            "when": "2025-04-05T14:30:00Z",
            "why": "formation successful",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "construction_gates.validate()",
            # memory_admissibility_marker missing
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_MEMORY_EVENT

    def test_memory_event_missing_admissible_field(self):
        """Memory event missing memory_admissibility_marker.admissible fails."""
        memory_event = {
            "what": "candidate formed",
            "when": "2025-04-05T14:30:00Z",
            "why": "formation successful",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "construction_gates.validate()",
            "memory_admissibility_marker": {
                # admissible missing
                "source_turn_id": "turn_5",
                "admitted_at": "2025-04-05T14:30:00Z",
                "authority_class": "context",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_MEMORY_EVENT

    def test_memory_event_missing_source_turn_id(self):
        """Memory event missing source_turn_id fails."""
        memory_event = {
            "what": "candidate formed",
            "when": "2025-04-05T14:30:00Z",
            "why": "formation successful",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "construction_gates.validate()",
            "memory_admissibility_marker": {
                "admissible": True,
                # source_turn_id missing
                "admitted_at": "2025-04-05T14:30:00Z",
                "authority_class": "context",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_MEMORY_EVENT

    def test_memory_event_missing_admitted_at(self):
        """Memory event missing admitted_at fails."""
        memory_event = {
            "what": "candidate formed",
            "when": "2025-04-05T14:30:00Z",
            "why": "formation successful",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "construction_gates.validate()",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_5",
                # admitted_at missing
                "authority_class": "context",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_MEMORY_EVENT

    def test_memory_event_missing_authority_class(self):
        """Memory event missing authority_class fails."""
        memory_event = {
            "what": "candidate formed",
            "when": "2025-04-05T14:30:00Z",
            "why": "formation successful",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "construction_gates.validate()",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_5",
                "admitted_at": "2025-04-05T14:30:00Z",
                # authority_class missing
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_MEMORY_EVENT

    # Positive Tests: Constructable Memory Events

    def test_constructable_memory_event_with_full_marker(self):
        """Valid memory event with complete marker passes."""
        memory_event = {
            "what": "candidate formation completed",
            "when": "2025-04-05T14:30:00Z",
            "why": "candidate state created for execution",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "CandidateConstructionGate.validate() returned ok=True",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_5",
                "admitted_at": "2025-04-05T14:30:00Z",
                "authority_class": "context",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is True
        assert result.failure_type is None

    def test_constructable_memory_event_non_authoritative_rejected(self):
        """WQ-123 §3.2: memory events must have context authority_class.
        Non-authoritative authority_class is rejected — WQ-124 eliminates
        non-authoritative influence-bearing state (memory is influence-bearing)."""
        memory_event = {
            "what": "exploratory candidate formed",
            "when": "2025-04-05T14:35:00Z",
            "why": "exploratory reasoning artifact created",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "exploratory reasoning pipeline",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_6",
                "admitted_at": "2025-04-05T14:35:00Z",
                "authority_class": "non-authoritative",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == NON_context_MEMORY_SOURCE

    def test_constructable_memory_event_derived_source_rejected(self):
        """WQ-123 §3.2: memory events must have context authority_class.
        Derived authority_class is rejected — memory events must trace to
        context turns directly, not through derivation chains."""
        memory_event = {
            "what": "derived candidate formed",
            "when": "2025-04-05T15:00:00Z",
            "why": "derived from context source",
            "who": ["claude"],
            "where": "candidate_formation",
            "how": "derived candidate construction",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_7",
                "admitted_at": "2025-04-05T15:00:00Z",
                "authority_class": "derived",
            },
        }
        result = self.gate.validate(memory_event)
        assert result.ok is False
        assert result.failure_type == NON_context_MEMORY_SOURCE


class TestQueueItemConstructionGate:
    """Tests for QueueItemConstructionGate — §3.3 and §1."""

    def setup_method(self):
        """Set up test fixtures."""
        self.gate = QueueItemConstructionGate()

    # Negative Tests: Missing Required Fields

    def test_queue_item_missing_source(self):
        """Queue item missing source fails with MISSING_SOURCE_GROUNDING."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            # source missing
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_GROUNDING

    def test_queue_item_missing_admissibility_basis(self):
        """Queue item missing admissibility_basis fails with MISSING_ADMISSIBILITY_FIELD."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            # admissibility_basis missing
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == MISSING_ADMISSIBILITY_FIELD

    def test_queue_item_missing_goal(self):
        """Queue item missing goal fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            # goal missing
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_missing_success_criteria(self):
        """Queue item missing success_criteria fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            # success_criteria missing
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_missing_constraints(self):
        """Queue item missing constraints fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            # constraints missing
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_missing_signal(self):
        """Queue item missing signal fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            # signal missing
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_missing_primary_owner(self):
        """Queue item missing primary_owner fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "structural_design",
            # primary_owner missing
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_missing_priority(self):
        """Queue item missing priority fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            # priority missing
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    def test_queue_item_invalid_signal(self):
        """Queue item with non-context signal fails."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design identified in WQ-116",
            "admissibility_basis": "blocking issue identified",
            "priority": "P0",
            "signal": "non_context_signal",  # invalid
            "primary_owner": "Engineering",
            "goal": "implement construction gates",
            "success_criteria": ["gates implemented", "tests pass"],
            "constraints": ["don't weaken execution boundary"],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_OPEN_ITEM

    # Positive Tests: Constructable Queue Items

    def test_constructable_queue_item_complete(self):
        """Valid queue item with all required fields passes."""
        queue_item = {
            "id": "wq_001",
            "date": "2025-04-05T14:30:00Z",
            "status": "open",
            "source": "structural_design issue identified in WQ-116 during audit",
            "admissibility_basis": "missing construction gates block inadmissible state from being instantiated",
            "priority": "P0",
            "signal": "structural_design",
            "primary_owner": "Engineering",
            "goal": "implement formation-time construction gates for candidate_state, memory_events, and work_queue_items",
            "success_criteria": [
                "CandidateConstructionGate validates required fields",
                "MemoryEventConstructionGate validates memory_admissibility_marker",
                "QueueItemConstructionGate validates open-state requirements",
                "all construction gates return typed ConstructionResult",
                "test suite covers negative and positive cases",
            ],
            "constraints": [
                "do not modify admissibility_gate.py — add to it only",
                "do not auto-fill missing fields",
                "construction failures must be typed and explicit",
                "no partial objects returned on failure",
            ],
            "source_reference": [
                {
                    "artifact_path": "context/governance/formation_admissibility_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }
        result = self.gate.validate(queue_item)
        assert result.ok is True
        assert result.failure_type is None

    def test_constructable_queue_item_all_context_signals(self):
        """Valid queue items with each context signal pass."""
        context_signals = ["structural_design", "implementation", "validation"]

        for signal in context_signals:
            queue_item = {
                "id": f"wq_{signal}",
                "date": "2025-04-05T14:30:00Z",
                "status": "open",
                "source": f"signal event: {signal}",
                "admissibility_basis": f"signal identified: {signal}",
                "priority": "P1",
                "signal": signal,
                "primary_owner": "Engineering",
                "goal": f"address {signal}",
                "success_criteria": ["item closed"],
                "constraints": ["appropriate bounds"],
                "source_reference": [
                    {
                        "artifact_path": "context/schemas/work_queue_item_schema.md",
                        "artifact_class": "context",
                        "resolution_status": "resolved",
                    }
                ],
            }
            result = self.gate.validate(queue_item)
            assert result.ok is True, f"Failed for signal: {signal}"


class TestConstructionResultDataclass:
    """Tests for ConstructionResult dataclass."""

    def test_result_success(self):
        """Successful result has correct fields."""
        result = ConstructionResult(ok=True)
        assert result.ok is True
        assert result.failure_type is None
        assert result.missing_fields == []

    def test_result_failure_with_fields(self):
        """Failure result captures missing fields."""
        missing = ["field_1", "field_2"]
        result = ConstructionResult(
            ok=False, failure_type="MISSING_FIELD", missing_fields=missing
        )
        assert result.ok is False
        assert result.failure_type == "MISSING_FIELD"
        assert result.missing_fields == missing

    def test_result_missing_fields_defaulting(self):
        """Result defaults missing_fields to empty list."""
        result = ConstructionResult(ok=False, failure_type="SOME_ERROR")
        assert result.missing_fields == []


# ---------------------------------------------------------------------------
# WQ-125 / WQ-123 — Extended tests for new failure modes and new gate
# ---------------------------------------------------------------------------


class TestCandidateAdmissibilityClassValidation:
    """WQ-123 §2 — admissibility_class enum validation on CandidateConstructionGate."""

    def setup_method(self):
        self.gate = CandidateConstructionGate()

    def _base_candidate(self, admissibility_class="constructable-authoritative"):
        candidate = {
            "candidate_id": "cand_001",
            "candidate_admissibility": {
                "provenance": {
                    "source_id": "turn_001",
                    "authority_class": "context",
                    "produced_at": "2026-04-05T00:00:00Z",
                    "context_state_at": "state_001",
                    "provenance_chain": [],
                },
                "authority_context": {"actor_id": "claude", "role": "system"},
                "source_artifacts": ["artifact_001"],
                "freshness_marker": "state_001",
                "admissibility_class": admissibility_class,
            },
            "source_artifact_classes": {
                "allowed_classes": ["context_artifact"],
                "grounding_map": {
                    "artifact_001": "context_artifact",
                },
            },
            "formation_input_provenance": [
                {
                    "source_id": "artifact_001",
                    "authority_class": "context",
                    "produced_at": "2026-04-05T00:00:00Z",
                    "context_state_at": "2026-04-05T00:00:00Z",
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
        _add_field_authority_map(candidate, "artifact_001")
        return candidate

    def test_valid_constructable_authoritative(self):
        result = self.gate.validate(self._base_candidate("constructable-authoritative"))
        assert result.ok is True

    def test_valid_constructable_non_authoritative(self):
        candidate = self._base_candidate("constructable-non-authoritative")
        candidate["non_authoritative_marker"] = {
            "reason": "Non-authoritative input used",
            "usage_constraint": "context-only",
            "source_of_unverifiability": "exploratory_reasoning",
        }
        result = self.gate.validate(candidate)
        assert result.ok is True

    def test_unknown_admissibility_class_rejected(self):
        result = self.gate.validate(self._base_candidate("unclassified"))
        assert result.ok is False
        assert result.failure_type == UNKNOWN_ADMISSIBILITY_CLASS

    def test_missing_admissibility_class_rejected(self):
        candidate = self._base_candidate()
        del candidate["candidate_admissibility"]["admissibility_class"]
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type in (
            MISSING_ADMISSIBILITY_FIELD,
            MISSING_ADMISSIBILITY_CLASS,
        )


class TestMemoryEventExtendedGate:
    """WQ-123 §3.2 — admissibility_marker enforcement and body field checks."""

    def setup_method(self):
        self.gate = MemoryEventConstructionGate()

    def _base_event(self):
        return {
            "what": "system reached admissible state",
            "when": "2026-04-05T00:00:00Z",
            "why": "first verified execution",
            "who": ["claude"],
            "where": "runtime/admissibility",
            "how": "admissibility_gate.evaluate_pre_routing()",
            "memory_admissibility_marker": {
                "admissible": True,
                "source_turn_id": "turn_001",
                "admitted_at": "2026-04-05T00:00:00Z",
                "authority_class": "context",
            },
        }

    def test_valid_event_passes(self):
        result = self.gate.validate(self._base_event())
        assert result.ok is True

    def test_inadmissible_turn_rejected(self):
        event = self._base_event()
        event["memory_admissibility_marker"]["admissible"] = False
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INADMISSIBLE_TURN_MEMORY_WRITE

    def test_admissible_none_rejected(self):
        event = self._base_event()
        event["memory_admissibility_marker"]["admissible"] = None
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == INADMISSIBLE_TURN_MEMORY_WRITE

    def test_non_context_authority_class_rejected(self):
        event = self._base_event()
        event["memory_admissibility_marker"]["authority_class"] = "derived"
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == NON_context_MEMORY_SOURCE

    def test_missing_what_field_rejected(self):
        event = self._base_event()
        del event["what"]
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == MISSING_MEMORY_EVENT_FIELD
        assert "what" in result.missing_fields

    def test_empty_who_list_rejected(self):
        event = self._base_event()
        event["who"] = []
        result = self.gate.validate(event)
        assert result.ok is False
        assert result.failure_type == MISSING_MEMORY_EVENT_FIELD
        assert "who" in result.missing_fields


class TestQueueItemAdmissibilityClassValidation:
    """WQ-123 §3.3 / WQ-124 §6 — admissibility_class enforcement on queue items."""

    def setup_method(self):
        self.gate = QueueItemConstructionGate()

    def _base_item(self):
        return {
            "source": "observed runtime friction in session 14",
            "admissibility_basis": "blocking issue confirmed across three sessions",
            "date": "2026-04-05",
            "priority": "P1",
            "signal": "implementation",
            "primary_owner": "Engineering",
            "goal": "implement existence gating",
            "success_criteria": ["all constructors fail on missing fields"],
            "constraints": ["do not auto-fill missing fields"],
            "source_reference": [
                {
                    "artifact_path": "context/schemas/work_queue_item_schema.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ],
        }

    def test_no_admissibility_class_still_passes(self):
        """admissibility_class is optional in the gate — omission is not a failure."""
        result = self.gate.validate(self._base_item())
        assert result.ok is True

    def test_constructable_authoritative_passes(self):
        item = self._base_item()
        item["admissibility_class"] = "constructable-authoritative"
        result = self.gate.validate(item)
        assert result.ok is True

    def test_non_authoritative_class_rejected(self):
        item = self._base_item()
        item["admissibility_class"] = "constructable-non-authoritative"
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == NON_AUTHORITATIVE_PROMOTION

    def test_unknown_class_rejected(self):
        item = self._base_item()
        item["admissibility_class"] = "shadow-state"
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == UNKNOWN_ADMISSIBILITY_CLASS


class TestDerivedArtifactConstructionGate:
    """WQ-123 §3.4 / WQ-125 — DerivedArtifactConstructionGate full coverage."""

    def setup_method(self):
        self.gate = DerivedArtifactConstructionGate()

    def _base_artifact(self):
        return {
            "object_id": "artifact_001",
            "created_at": "2026-04-05T00:00:00Z",
            "admissibility_class": "constructable-authoritative",
            "artifact_type": "handoff_packet",
            "source_artifacts": ["wq_122_doc"],
            "derivation_method": "architect_structural_design",
            "source_provenance": {
                "source_id": "wq_122_doc",
                "authority_class": "context",
                "produced_at": "2026-04-05T00:00:00Z",
            },
        }

    def test_valid_context_artifact_passes(self):
        result = self.gate.validate(self._base_artifact())
        assert result.ok is True

    def test_valid_derived_artifact_with_chain_passes(self):
        artifact = self._base_artifact()
        artifact["source_provenance"]["authority_class"] = "derived"
        artifact["source_provenance"]["provenance_chain"] = [
            {"source_id": "wq_111_doc", "authority_class": "derived"},
            {"source_id": "wq_122_doc", "authority_class": "context"},
        ]
        result = self.gate.validate(artifact)
        assert result.ok is True

    def test_not_a_dict_rejected(self):
        result = self.gate.validate("not a dict")
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_DERIVED_ARTIFACT

    def test_missing_object_id_rejected(self):
        artifact = self._base_artifact()
        del artifact["object_id"]
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert "object_id" in result.missing_fields

    def test_missing_source_provenance_rejected(self):
        artifact = self._base_artifact()
        del artifact["source_provenance"]
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_PROVENANCE

    def test_missing_source_provenance_source_id_rejected(self):
        artifact = self._base_artifact()
        del artifact["source_provenance"]["source_id"]
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_PROVENANCE

    def test_empty_source_artifacts_rejected(self):
        artifact = self._base_artifact()
        artifact["source_artifacts"] = []
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert "source_artifacts" in result.missing_fields

    def test_unknown_admissibility_class_rejected(self):
        artifact = self._base_artifact()
        artifact["admissibility_class"] = "unclassified"
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == UNKNOWN_ADMISSIBILITY_CLASS

    def test_invalid_artifact_type_rejected(self):
        artifact = self._base_artifact()
        artifact["artifact_type"] = "unknown_type"
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == UNCONSTRUCTABLE_DERIVED_ARTIFACT

    def test_invalid_authority_class_rejected(self):
        artifact = self._base_artifact()
        artifact["source_provenance"]["authority_class"] = "speculative"
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == MISSING_AUTHORITY_CLASS

    def test_derived_without_provenance_chain_rejected(self):
        artifact = self._base_artifact()
        artifact["source_provenance"]["authority_class"] = "derived"
        # No provenance_chain supplied
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == BROKEN_PROVENANCE_CHAIN

    def test_derived_with_empty_provenance_chain_rejected(self):
        artifact = self._base_artifact()
        artifact["source_provenance"]["authority_class"] = "derived"
        artifact["source_provenance"]["provenance_chain"] = []
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == BROKEN_PROVENANCE_CHAIN

    def test_missing_derivation_method_rejected(self):
        artifact = self._base_artifact()
        del artifact["derivation_method"]
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert "derivation_method" in result.missing_fields


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
