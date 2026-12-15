"""
WQ-171 — Source Reference Fields on Governance-Critical Claims

Tests for source_reference validation on CandidateConstructionGate and
QueueItemConstructionGate, per source_resolution_contract.md (WQ-115) sections 3, 4, 5.

Cases:
  1. Valid context reference (passes)
  2. Wiki-only reference (rejected with DERIVED_SUBSTITUTION)
  3. Missing source_reference field (rejected with MISSING_SOURCE_REFERENCE)
  4. Valid mix of context + derived (passes)
  5. Invalid resolution_status value (rejected)
  6. Unresolved status (passes — not blocking)
  7. Tests for BOTH CandidateConstructionGate and QueueItemConstructionGate
"""

import pytest

from src.protocols.runtime.admissibility.construction_gates import (
    CandidateConstructionGate,
    QueueItemConstructionGate,
    MISSING_SOURCE_REFERENCE,
    DERIVED_SUBSTITUTION,
    UNRESOLVED_SOURCE,
    _get_value_bearing_fields,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _valid_candidate(**overrides):
    """Build a minimal valid candidate dict with source_reference."""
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
                "artifact_path": "context/governance/source_resolution_contract.md",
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


def _valid_queue_item(**overrides):
    """Build a minimal valid queue item dict with source_reference."""
    item = {
        "id": "wq_171",
        "date": "2026-04-06",
        "status": "open",
        "source": "source_resolution_contract.md WQ-115 requirement",
        "admissibility_basis": "governance-critical claims require source references",
        "priority": "P1",
        "signal": "implementation",
        "primary_owner": "Engineering",
        "goal": "add source_reference to construction gates",
        "success_criteria": ["source_reference validated at construction time"],
        "constraints": ["additive only"],
        "source_reference": [
            {
                "artifact_path": "context/governance/source_resolution_contract.md",
                "artifact_class": "context",
                "resolution_status": "resolved",
            }
        ],
    }
    item.update(overrides)
    return item


# ---------------------------------------------------------------------------
# CandidateConstructionGate tests
# ---------------------------------------------------------------------------


class TestCandidateSourceReference:
    """source_reference validation on CandidateConstructionGate."""

    def setup_method(self):
        self.gate = CandidateConstructionGate()

    # -- 1. Valid context reference passes --
    def test_valid_context_reference_passes(self):
        result = self.gate.validate(_valid_candidate())
        assert result.ok is True
        assert result.failure_type is None

    # -- 2. Wiki-only reference rejected --
    def test_wiki_only_reference_rejected(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "project-wiki/wiki/some_page.md",
                    "artifact_class": "wiki",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == DERIVED_SUBSTITUTION

    # -- 3. Missing source_reference field rejected --
    def test_missing_source_reference_rejected(self):
        candidate = _valid_candidate()
        del candidate["source_reference"]
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE
        assert "source_reference" in result.missing_fields

    def test_empty_source_reference_rejected(self):
        candidate = _valid_candidate(source_reference=[])
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- 4. Mix of context + derived passes --
    def test_context_plus_derived_passes(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                },
                {
                    "artifact_path": "project-wiki/wiki/summary.md",
                    "artifact_class": "derived",
                    "resolution_status": "resolved",
                },
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    # -- 5. Invalid resolution_status rejected --
    def test_invalid_resolution_status_rejected(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "maybe",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE
        assert "resolution_status" in result.detail

    # -- 6. Unresolved status passes (not blocking) --
    def test_unresolved_status_passes(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "unresolved",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    # -- Derived-only reference rejected --
    def test_derived_only_reference_rejected(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "project-wiki/wiki/page_a.md",
                    "artifact_class": "derived",
                    "resolution_status": "resolved",
                },
                {
                    "artifact_path": "project-wiki/wiki/page_b.md",
                    "artifact_class": "wiki",
                    "resolution_status": "resolved",
                },
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == DERIVED_SUBSTITUTION

    # -- Missing artifact_path in entry rejected --
    def test_missing_artifact_path_rejected(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE
        assert "artifact_path" in str(result.missing_fields)

    # -- Missing artifact_class in entry rejected --
    def test_missing_artifact_class_rejected(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- Non-dict entry rejected --
    def test_non_dict_entry_rejected(self):
        candidate = _valid_candidate(source_reference=["not_a_dict"])
        result = self.gate.validate(candidate)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- source artifact_class "source" counts as authoritative --
    def test_source_class_passes(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "source",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    # -- ambiguous and conflicting statuses pass structurally --
    def test_ambiguous_status_passes(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "ambiguous",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True

    def test_conflicting_status_passes(self):
        candidate = _valid_candidate(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "conflicting",
                }
            ]
        )
        result = self.gate.validate(candidate)
        assert result.ok is True


# ---------------------------------------------------------------------------
# QueueItemConstructionGate tests
# ---------------------------------------------------------------------------


class TestQueueItemSourceReference:
    """source_reference validation on QueueItemConstructionGate."""

    def setup_method(self):
        self.gate = QueueItemConstructionGate()

    # -- 1. Valid context reference passes --
    def test_valid_context_reference_passes(self):
        result = self.gate.validate(_valid_queue_item())
        assert result.ok is True
        assert result.failure_type is None

    # -- 2. Wiki-only reference rejected --
    def test_wiki_only_reference_rejected(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_path": "project-wiki/wiki/page.md",
                    "artifact_class": "wiki",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == DERIVED_SUBSTITUTION

    # -- 3. Missing source_reference rejected --
    def test_missing_source_reference_rejected(self):
        item = _valid_queue_item()
        del item["source_reference"]
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    def test_empty_source_reference_rejected(self):
        item = _valid_queue_item(source_reference=[])
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- 4. Mix of context + derived passes --
    def test_context_plus_derived_passes(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                },
                {
                    "artifact_path": "project-wiki/wiki/summary.md",
                    "artifact_class": "derived",
                    "resolution_status": "resolved",
                },
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is True

    # -- 5. Invalid resolution_status rejected --
    def test_invalid_resolution_status_rejected(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "unknown",
                }
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- 6. Unresolved status passes --
    def test_unresolved_status_passes(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_path": "context/governance/source_resolution_contract.md",
                    "artifact_class": "context",
                    "resolution_status": "unresolved",
                }
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is True

    # -- Derived-only rejected --
    def test_derived_only_rejected(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_path": "project-wiki/wiki/a.md",
                    "artifact_class": "derived",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == DERIVED_SUBSTITUTION

    # -- Non-dict entry rejected --
    def test_non_dict_entry_rejected(self):
        item = _valid_queue_item(source_reference=["string_entry"])
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE

    # -- Missing required field in entry rejected --
    def test_missing_artifact_path_rejected(self):
        item = _valid_queue_item(
            source_reference=[
                {
                    "artifact_class": "context",
                    "resolution_status": "resolved",
                }
            ]
        )
        result = self.gate.validate(item)
        assert result.ok is False
        assert result.failure_type == MISSING_SOURCE_REFERENCE
