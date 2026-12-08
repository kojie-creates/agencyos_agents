"""
WQ-173 — Provenance Chain Integrity Validation on Derived Artifacts

Tests for provenance chain integrity validation added to DerivedArtifactConstructionGate.

Covers:
  - Valid chain terminating at context source (accepted)
  - Valid chain terminating at "source" authority (accepted)
  - Empty provenance_chain (rejected with EMPTY_PROVENANCE_CHAIN)
  - Chain terminating at derived source (rejected with BROKEN_CHAIN_TERMINAL)
  - Chain entry missing source_id (rejected with EMPTY_PROVENANCE_CHAIN)
  - Chain entry missing authority_class (rejected with EMPTY_PROVENANCE_CHAIN)
"""

import pytest
from .construction_gates import (
    DerivedArtifactConstructionGate,
    ConstructionResult,
    EMPTY_PROVENANCE_CHAIN,
    BROKEN_CHAIN_TERMINAL,
)


def _valid_artifact(provenance_chain):
    """Build a minimal valid derived artifact with the given provenance_chain."""
    return {
        "object_id": "art_173_test",
        "created_at": "2026-04-06T00:00:00Z",
        "admissibility_class": "constructable-authoritative",
        "artifact_type": "summary",
        "source_artifacts": ["src_001"],
        "derivation_method": "automated_summary",
        "source_provenance": {
            "source_id": "src_001",
            "authority_class": "derived",
            "produced_at": "2026-04-06T00:00:00Z",
            "provenance_chain": provenance_chain,
        },
    }


class TestProvenanceChainIntegrity:
    """WQ-173 provenance chain integrity validation tests."""

    def setup_method(self):
        self.gate = DerivedArtifactConstructionGate()

    # --- Positive cases ---

    def test_valid_chain_terminating_at_context(self):
        """A chain whose terminal entry has authority_class='context' passes."""
        artifact = _valid_artifact(
            [
                {"source_id": "derived_001", "authority_class": "derived"},
                {"source_id": "canon_root", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is True
        assert result.failure_type is None

    def test_valid_chain_terminating_at_source(self):
        """A chain whose terminal entry has authority_class='source' passes."""
        artifact = _valid_artifact(
            [
                {"source_id": "derived_001", "authority_class": "derived"},
                {"source_id": "raw_root", "authority_class": "source"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is True
        assert result.failure_type is None

    def test_valid_single_entry_context(self):
        """A single-entry chain with authority_class='context' passes."""
        artifact = _valid_artifact(
            [
                {"source_id": "canon_001", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is True

    # --- Negative cases ---

    def test_empty_provenance_chain_rejected(self):
        """An empty provenance_chain list is rejected with EMPTY_PROVENANCE_CHAIN."""
        artifact = _valid_artifact([])
        # authority_class is "derived" so the existing WQ-123 check fires first
        # with BROKEN_PROVENANCE_CHAIN. To test WQ-173 specifically, use context
        # authority_class with an empty chain provided explicitly.
        artifact["source_provenance"]["authority_class"] = "context"
        artifact["source_provenance"]["provenance_chain"] = []
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN

    def test_chain_terminating_at_derived_rejected(self):
        """A chain whose terminal entry has authority_class='derived' is rejected."""
        artifact = _valid_artifact(
            [
                {"source_id": "derived_001", "authority_class": "derived"},
                {"source_id": "derived_002", "authority_class": "derived"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == BROKEN_CHAIN_TERMINAL
        assert "terminal" in result.detail.lower()

    def test_chain_entry_missing_source_id_rejected(self):
        """A chain entry without source_id is rejected."""
        artifact = _valid_artifact(
            [
                {"authority_class": "derived"},
                {"source_id": "canon_root", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN
        assert "source_id" in result.detail

    def test_chain_entry_empty_source_id_rejected(self):
        """A chain entry with empty-string source_id is rejected."""
        artifact = _valid_artifact(
            [
                {"source_id": "", "authority_class": "derived"},
                {"source_id": "canon_root", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN

    def test_chain_entry_missing_authority_class_rejected(self):
        """A chain entry without authority_class is rejected."""
        artifact = _valid_artifact(
            [
                {"source_id": "derived_001"},
                {"source_id": "canon_root", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN
        assert "authority_class" in result.detail

    def test_chain_entry_not_dict_rejected(self):
        """A chain entry that is not a dict is rejected."""
        artifact = _valid_artifact(
            [
                "just_a_string",
                {"source_id": "canon_root", "authority_class": "context"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == EMPTY_PROVENANCE_CHAIN

    def test_chain_terminating_at_non_authoritative_rejected(self):
        """A chain terminating at 'non-authoritative' is rejected."""
        artifact = _valid_artifact(
            [
                {"source_id": "derived_001", "authority_class": "derived"},
                {"source_id": "na_001", "authority_class": "non-authoritative"},
            ]
        )
        result = self.gate.validate(artifact)
        assert result.ok is False
        assert result.failure_type == BROKEN_CHAIN_TERMINAL

    def test_provenance_chain_none_with_context_passes(self):
        """A context artifact with provenance_chain=None passes (no chain to validate)."""
        artifact = _valid_artifact(None)
        artifact["source_provenance"]["authority_class"] = "context"
        artifact["source_provenance"]["provenance_chain"] = None
        result = self.gate.validate(artifact)
        assert result.ok is True
