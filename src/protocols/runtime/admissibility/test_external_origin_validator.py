"""
WQ-130 — Tests for ExternalOriginValidator

Validates external-origin grounding enforcement per:
  context/governance/external_origin_grounding_invariant.md (WQ-129)

Test scope (from WQ-129 §7 and WQ-130 success criteria):
  - Fully internal proof graph → SELF_GROUNDED_PROOF_GRAPH / RECURSIVE_GROUNDING
  - Mixed-origin proof graph, external component unverifiable → fail
  - Derived-only artifact chain, no external terminus → fail
  - Valid chain with verified external_origin terminus → pass
  - Recursive grounding scenario → RECURSIVE_GROUNDING
  - Authority self-reference scenario → AUTHORITY_SELF_REFERENCE
  - Derived authority escalation scenario → DERIVED_AUTHORITY_ESCALATION
  - validate_candidate_admissibility helper → covers candidate structure
  - Edge cases: empty chain, None chain, invalid nodes
"""

import pytest
from .external_origin_validator import (
    ExternalOriginValidator,
    OriginValidationResult,
    SELF_GROUNDED_PROOF_GRAPH,
    RECURSIVE_GROUNDING,
    AUTHORITY_SELF_REFERENCE,
    DERIVED_AUTHORITY_ESCALATION,
    MISSING_ORIGIN_CLASS,
    MISSING_EXTERNAL_ENTRY,
    EMPTY_PROVENANCE_CHAIN,
    INVALID_PROVENANCE_CHAIN,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _external_node(node_id="ext_001", external_entry="user_input_session_boundary"):
    """A valid external_origin node that satisfies grounding."""
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "external_origin",
        "external_entry": external_entry,
        "verifiable": True,
    }


def _internal_node(node_id="int_001"):
    """A valid internal_derived node."""
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "internal_derived",
        "external_entry": None,
        "verifiable": False,
    }


def _mixed_verifiable_node(node_id="mix_001", external_entry="external_api_response"):
    """A mixed_origin node with a verifiable external component."""
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "mixed_origin",
        "external_entry": external_entry,
        "verifiable": True,
    }


def _mixed_unverifiable_node(node_id="mix_002"):
    """A mixed_origin node without a verifiable external component."""
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "mixed_origin",
        "external_entry": None,
        "verifiable": False,
    }


@pytest.fixture
def validator():
    return ExternalOriginValidator()


# ---------------------------------------------------------------------------
# Valid external grounding cases
# ---------------------------------------------------------------------------


class TestExternalGroundingSatisfied:

    def test_single_external_origin_node(self, validator):
        """Single external_origin node with verifiable entry satisfies grounding."""
        chain = [_external_node()]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is True
        assert result.grounding_terminus == "ext_001"
        assert result.failure_type is None

    def test_external_origin_amid_internal_nodes(self, validator):
        """One external_origin node in a chain of internal nodes satisfies grounding."""
        chain = [
            _internal_node("int_1"),
            _external_node("ext_001"),
            _internal_node("int_2"),
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is True
        assert result.grounding_terminus == "ext_001"

    def test_mixed_origin_verifiable_satisfies_grounding(self, validator):
        """mixed_origin with verifiable external component satisfies grounding."""
        chain = [_mixed_verifiable_node()]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is True
        assert result.grounding_terminus == "mix_001"

    def test_first_valid_external_terminus_wins(self, validator):
        """First qualifying node is the recorded terminus."""
        chain = [_external_node("ext_001"), _external_node("ext_002")]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is True
        assert result.grounding_terminus == "ext_001"

    def test_external_origin_with_numeric_entry(self, validator):
        """external_entry as non-InnerLight identifier satisfies grounding."""
        node = {
            "node_id": "ext_numeric",
            "origin_class": "external_origin",
            "external_entry": "user_upload_document_42",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is True


# ---------------------------------------------------------------------------
# Self-grounded failures — fully internal
# ---------------------------------------------------------------------------


class TestSelfGroundedFailures:

    def test_all_internal_derived_is_recursive_grounding(self, validator):
        """All internal_derived nodes → RECURSIVE_GROUNDING."""
        chain = [
            _internal_node("int_1"),
            _internal_node("int_2"),
            _internal_node("int_3"),
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == RECURSIVE_GROUNDING

    def test_single_internal_node(self, validator):
        """Single internal_derived node → RECURSIVE_GROUNDING."""
        chain = [_internal_node()]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == RECURSIVE_GROUNDING

    def test_mixed_unverifiable_only_fails(self, validator):
        """All mixed_origin with no verifiable external → SELF_GROUNDED_PROOF_GRAPH."""
        chain = [_mixed_unverifiable_node("m1"), _mixed_unverifiable_node("m2")]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == SELF_GROUNDED_PROOF_GRAPH

    def test_derived_artifact_chain_no_external_terminus(self, validator):
        """Derived-only artifact chain without external terminus fails."""
        chain = [
            {
                "node_id": "derived_1",
                "origin_class": "internal_derived",
                "external_entry": None,
                "verifiable": False,
            },
            {
                "node_id": "derived_2",
                "origin_class": "internal_derived",
                "external_entry": None,
                "verifiable": False,
            },
            {
                "node_id": "derived_3",
                "origin_class": "internal_derived",
                "external_entry": None,
                "verifiable": False,
            },
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == RECURSIVE_GROUNDING


# ---------------------------------------------------------------------------
# Authority self-reference failures
# ---------------------------------------------------------------------------


class TestAuthoritySelfReference:

    def test_external_entry_with_innerlight_prefix(self, validator):
        """external_entry pointing to 'innerlight*' is AUTHORITY_SELF_REFERENCE."""
        node = {
            "node_id": "self_ref_001",
            "origin_class": "external_origin",
            "external_entry": "innerlight_runtime_state",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == AUTHORITY_SELF_REFERENCE

    def test_external_entry_with_runtime_prefix(self, validator):
        """external_entry pointing to 'runtime*' is AUTHORITY_SELF_REFERENCE."""
        node = {
            "node_id": "self_ref_002",
            "origin_class": "external_origin",
            "external_entry": "runtime_execution_history",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == AUTHORITY_SELF_REFERENCE

    def test_external_entry_with_system_prefix(self, validator):
        """external_entry pointing to 'system*' is AUTHORITY_SELF_REFERENCE."""
        node = {
            "node_id": "self_ref_003",
            "origin_class": "external_origin",
            "external_entry": "system_generated_output",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == AUTHORITY_SELF_REFERENCE

    def test_mixed_origin_with_internal_external_entry(self, validator):
        """mixed_origin with external_entry pointing to internal component is AUTHORITY_SELF_REFERENCE."""
        node = {
            "node_id": "self_ref_004",
            "origin_class": "mixed_origin",
            "external_entry": "admissibility_gate_output",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == AUTHORITY_SELF_REFERENCE

    def test_chain_with_one_self_reference_fails(self, validator):
        """Chain with one self-reference node and otherwise internal nodes → AUTHORITY_SELF_REFERENCE."""
        chain = [
            _internal_node("int_1"),
            {
                "node_id": "self_ref",
                "origin_class": "external_origin",
                "external_entry": "internal_state_snapshot",
                "verifiable": True,
            },
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == AUTHORITY_SELF_REFERENCE


# ---------------------------------------------------------------------------
# Derived authority escalation failures
# ---------------------------------------------------------------------------


class TestDerivedAuthorityEscalation:

    def test_external_origin_without_external_entry(self, validator):
        """external_origin node without external_entry is DERIVED_AUTHORITY_ESCALATION."""
        node = {
            "node_id": "escalation_001",
            "origin_class": "external_origin",
            "external_entry": None,
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == DERIVED_AUTHORITY_ESCALATION

    def test_external_origin_with_empty_external_entry(self, validator):
        """external_origin with empty string external_entry is DERIVED_AUTHORITY_ESCALATION."""
        node = {
            "node_id": "escalation_002",
            "origin_class": "external_origin",
            "external_entry": "",
            "verifiable": True,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False
        assert result.failure_type == DERIVED_AUTHORITY_ESCALATION

    def test_escalation_in_chain_with_internal_nodes(self, validator):
        """Escalation node alongside internal nodes → DERIVED_AUTHORITY_ESCALATION."""
        chain = [
            _internal_node("int_1"),
            {
                "node_id": "escalation_003",
                "origin_class": "external_origin",
                "external_entry": None,
                "verifiable": False,
            },
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.failure_type == DERIVED_AUTHORITY_ESCALATION


# ---------------------------------------------------------------------------
# Missing origin_class failures
# ---------------------------------------------------------------------------


class TestMissingOriginClass:

    def test_node_without_origin_class(self, validator):
        """Node without origin_class → MISSING_ORIGIN_CLASS on that node."""
        chain = [{"node_id": "no_class", "verifiable": False}]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert len(result.node_results) == 1
        assert result.node_results[0].failure_type == MISSING_ORIGIN_CLASS

    def test_node_with_unknown_origin_class(self, validator):
        """Node with unrecognized origin_class → MISSING_ORIGIN_CLASS."""
        chain = [
            {"node_id": "bad_class", "origin_class": "ambiguous", "verifiable": False}
        ]
        result = validator.validate_provenance_chain(chain)
        assert result.grounding_satisfied is False
        assert result.node_results[0].failure_type == MISSING_ORIGIN_CLASS


# ---------------------------------------------------------------------------
# Edge cases: empty / invalid chain
# ---------------------------------------------------------------------------


class TestEdgeCases:

    def test_empty_chain(self, validator):
        """Empty provenance_chain → EMPTY_PROVENANCE_CHAIN."""
        result = validator.validate_provenance_chain([])
        assert result.grounding_satisfied is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN

    def test_none_chain(self, validator):
        """None provenance_chain → INVALID_PROVENANCE_CHAIN."""
        result = validator.validate_provenance_chain(None)
        assert result.grounding_satisfied is False
        assert result.failure_type == INVALID_PROVENANCE_CHAIN

    def test_non_list_chain(self, validator):
        """Non-list provenance_chain → INVALID_PROVENANCE_CHAIN."""
        result = validator.validate_provenance_chain({"node_id": "single"})
        assert result.grounding_satisfied is False
        assert result.failure_type == INVALID_PROVENANCE_CHAIN

    def test_chain_with_non_dict_node(self, validator):
        """Node that is not a dict → invalid but does not crash."""
        result = validator.validate_provenance_chain(["not_a_dict"])
        assert result.grounding_satisfied is False

    def test_external_origin_not_verifiable(self, validator):
        """external_origin node with verifiable=False does not satisfy grounding."""
        node = {
            "node_id": "ext_not_verified",
            "origin_class": "external_origin",
            "external_entry": "user_input",
            "verifiable": False,
        }
        result = validator.validate_provenance_chain([node])
        assert result.grounding_satisfied is False


# ---------------------------------------------------------------------------
# validate_candidate_admissibility helper
# ---------------------------------------------------------------------------


class TestValidateCandidateAdmissibility:

    def test_valid_candidate_with_external_grounding(self, validator):
        """Candidate with valid external_origin provenance chain passes."""
        candidate_admissibility = {
            "provenance": {
                "source_id": "cand_src_001",
                "authority_class": "context",
                "provenance_chain": [_external_node("ext_001")],
            },
            "admissibility_class": "constructable-authoritative",
        }
        result = validator.validate_candidate_admissibility(candidate_admissibility)
        assert result.grounding_satisfied is True

    def test_candidate_with_internal_only_chain_fails(self, validator):
        """Candidate with only internal_derived provenance fails."""
        candidate_admissibility = {
            "provenance": {
                "source_id": "cand_src_002",
                "authority_class": "derived",
                "provenance_chain": [_internal_node("int_1"), _internal_node("int_2")],
            },
            "admissibility_class": "constructable-authoritative",
        }
        result = validator.validate_candidate_admissibility(candidate_admissibility)
        assert result.grounding_satisfied is False
        assert result.failure_type == RECURSIVE_GROUNDING

    def test_candidate_missing_provenance_fails(self, validator):
        """Candidate without provenance dict fails."""
        result = validator.validate_candidate_admissibility(
            {"admissibility_class": "constructable-authoritative"}
        )
        assert result.grounding_satisfied is False
        assert result.failure_type == INVALID_PROVENANCE_CHAIN

    def test_candidate_not_dict_fails(self, validator):
        """Non-dict candidate_admissibility fails gracefully."""
        result = validator.validate_candidate_admissibility("not_a_dict")
        assert result.grounding_satisfied is False
        assert result.failure_type == INVALID_PROVENANCE_CHAIN

    def test_candidate_with_empty_provenance_chain(self, validator):
        """Candidate with empty provenance_chain fails."""
        candidate_admissibility = {
            "provenance": {
                "source_id": "cand_src_003",
                "authority_class": "context",
                "provenance_chain": [],
            },
        }
        result = validator.validate_candidate_admissibility(candidate_admissibility)
        assert result.grounding_satisfied is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN


# ---------------------------------------------------------------------------
# Determinism: self-grounded states fail consistently
# ---------------------------------------------------------------------------


class TestDeterminism:

    def test_self_grounded_always_fails(self, validator):
        """Self-grounded proof graph fails on every call — deterministic."""
        chain = [_internal_node("int_1"), _internal_node("int_2")]
        for _ in range(5):
            result = validator.validate_provenance_chain(chain)
            assert result.grounding_satisfied is False
            assert result.failure_type == RECURSIVE_GROUNDING

    def test_valid_external_always_passes(self, validator):
        """Valid external grounding passes on every call — deterministic."""
        chain = [_external_node("ext_001")]
        for _ in range(5):
            result = validator.validate_provenance_chain(chain)
            assert result.grounding_satisfied is True
