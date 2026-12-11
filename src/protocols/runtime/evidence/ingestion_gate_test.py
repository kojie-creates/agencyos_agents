"""
Tests for Document Ingestion Verification Gate — WQ-UNI-3374.

Covers:
  REQ-3374-001: Every downstream use requires ingestion proof.
  REQ-3374-002: All ingestion states produce expected downstream behavior.
  REQ-3374-003: Missing/insufficient proof fails closed.
  REQ-3374-004: Verification evidence inspectable.
  REQ-3374-005: Source-reference authority preserved through transformations.
"""

from __future__ import annotations

import uuid

import pytest

from src.protocols.runtime.evidence.ingestion_gate import IngestionGate, IngestionRecord
from src.protocols.runtime.evidence.shared_envelope import IngestionVerificationState


# =========================================================================
# REQ-3374-001: Every downstream use requires ingestion proof
# =========================================================================


class TestIngestionProofRequired:
    """Block summaries, reports, citations, decisions, public claims when proof missing."""

    def test_block_summary_when_no_proof(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-001", "summary")
        assert result.allowed is False
        assert "No ingestion proof" in result.limitation_text
        assert result.state == IngestionVerificationState.not_ingested

    def test_block_report_when_no_proof(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-002", "report")
        assert result.allowed is False

    def test_block_citation_when_no_proof(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-003", "citation")
        assert result.allowed is False

    def test_block_decision_when_no_proof(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-004", "decision")
        assert result.allowed is False

    def test_block_public_claim_when_no_proof(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-005", "public_claim")
        assert result.allowed is False

    def test_invalid_target_fails_closed(self) -> None:
        gate = IngestionGate()
        result = gate.check("src-006", "invalid_target")
        assert result.allowed is False
        assert "Unknown downstream target" in result.limitation_text


# =========================================================================
# REQ-3374-002: All ingestion states produce expected downstream behavior
# =========================================================================


class TestIngestionStateBehavior:
    """Every ingestion state produces expected downstream behavior."""

    @pytest.mark.parametrize(
        "state",
        [
            IngestionVerificationState.verified,
            IngestionVerificationState.checkpointed,
            IngestionVerificationState.human_adjudicated,
        ],
    )
    def test_fully_ingested_states_allow_use(self, state: IngestionVerificationState) -> None:
        gate = IngestionGate()
        gate.record_ingestion("src-full", state=state, content_hash="abc123")
        result = gate.check("src-full", "report")
        assert result.allowed is True
        assert result.state == state
        assert result.content_hash == "abc123"
        # Source-reference authority preserved (REQ-3374-005)
        assert result.source_ref == "src-full"

    def test_partially_ingested_allows_bounded_claims(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-partial",
            state=IngestionVerificationState.partially_ingested,
            content_hash="def456",
        )
        result = gate.check("src-partial", "citation")
        assert result.allowed is True
        assert "bounded claims" in result.limitation_text

    def test_stale_fails_closed(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-stale",
            state=IngestionVerificationState.stale,
            content_hash="ghi789",
        )
        result = gate.check("src-stale", "report")
        assert result.allowed is False
        assert "stale" in result.limitation_text

    def test_invalid_fails_closed(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-invalid",
            state=IngestionVerificationState.invalid,
            content_hash="jkl012",
        )
        result = gate.check("src-invalid", "decision")
        assert result.allowed is False
        assert "invalid" in result.limitation_text or "failed" in result.limitation_text

    def test_redacted_allows_with_limitation(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-redacted",
            state=IngestionVerificationState.redacted,
            content_hash="mno345",
        )
        result = gate.check("src-redacted", "public_claim")
        assert result.allowed is True
        assert "redacted" in result.limitation_text

    def test_unsupported_fails_closed(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-unsup",
            state=IngestionVerificationState.unsupported,
            content_hash="pqr678",
        )
        result = gate.check("src-unsup", "summary")
        assert result.allowed is False
        assert "unsupported" in result.limitation_text

    def test_not_ingested_fails_closed(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-notingested",
            state=IngestionVerificationState.not_ingested,
            content_hash="stu901",
        )
        result = gate.check("src-notingested", "report")
        assert result.allowed is False
        assert "not ingested" in result.limitation_text

    def test_all_contract_states_covered(self) -> None:
        """Verify every enum value is handled by the gate."""
        gate = IngestionGate()
        all_states = list(IngestionVerificationState)

        for state in all_states:
            src = f"src-cover-{state.value}"
            gate.record_ingestion(src, state=state, content_hash="x")
            result = gate.check(src, "report")
            # Every state must produce a deterministic result
            assert isinstance(result.allowed, bool)
            assert result.state == state

        # 9 states
        assert len(all_states) == 9


# =========================================================================
# REQ-3374-003: Missing/insufficient proof fails closed
# =========================================================================


class TestFailClosed:
    """No silent treat-as-complete for missing or insufficient proof."""

    def test_no_ingestion_record_fails_closed(self) -> None:
        gate = IngestionGate()
        result = gate.check("unknown-src", "report")
        assert result.allowed is False

    def test_empty_gate_fails_closed_for_any_target(self) -> None:
        gate = IngestionGate()
        for target in ["summary", "report", "citation", "decision", "public_claim"]:
            result = gate.check("any-src", target)
            assert result.allowed is False, f"target={target} should fail closed"

    def test_partial_ingestion_does_not_silently_become_full(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "partial-src",
            state=IngestionVerificationState.partially_ingested,
            content_hash="hash1",
        )
        result = gate.check("partial-src", "citation")
        assert result.allowed is True
        # Must carry limitation text — not a silent pass
        assert len(result.limitation_text) > 0

    def test_invalid_does_not_silently_become_valid(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "invalid-src",
            state=IngestionVerificationState.invalid,
            content_hash="hash2",
        )
        result = gate.check("invalid-src", "report")
        assert result.allowed is False

    def test_new_gate_has_no_sources(self) -> None:
        gate = IngestionGate()
        assert gate.list_sources() == []


# =========================================================================
# REQ-3374-004: Verification evidence inspectable
# =========================================================================


class TestEvidenceInspectable:
    """Proof records and artifact paths available for QA and Truth Keeper."""

    def test_get_ingestion_state_returns_state(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-state", state=IngestionVerificationState.verified, content_hash="h1"
        )
        assert gate.get_ingestion_state("src-state") == IngestionVerificationState.verified

    def test_get_ingestion_state_returns_none_for_missing(self) -> None:
        gate = IngestionGate()
        assert gate.get_ingestion_state("nonexistent") is None

    def test_get_proof_returns_full_record(self) -> None:
        gate = IngestionGate()
        proof_ref = gate.record_ingestion(
            "src-proof", state=IngestionVerificationState.checkpointed, content_hash="h2",
        )
        record = gate.get_proof("src-proof")
        assert record is not None
        assert record.proof_ref == proof_ref
        assert record.source_id == "src-proof"
        assert record.state == IngestionVerificationState.checkpointed
        assert record.content_hash == "h2"
        assert len(record.recorded_at) > 0  # timestamp present

    def test_get_proof_returns_none_for_missing(self) -> None:
        gate = IngestionGate()
        assert gate.get_proof("nonexistent") is None

    def test_proof_ref_is_valid_uuid(self) -> None:
        gate = IngestionGate()
        proof_ref = gate.record_ingestion(
            "src-uuid", state=IngestionVerificationState.verified, content_hash="h3",
        )
        # Verify it's a valid UUID
        parsed = uuid.UUID(proof_ref)
        assert str(parsed) == proof_ref

    def test_list_sources_returns_all_records(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion("src-a", IngestionVerificationState.verified, "h1")
        gate.record_ingestion("src-b", IngestionVerificationState.stale, "h2")
        assert len(gate.list_sources()) == 2

    def test_metadata_preserved_in_proof(self) -> None:
        gate = IngestionGate()
        meta = {"parser": "pdf", "page_count": 42, "provenance": "upload"}
        gate.record_ingestion(
            "src-meta",
            state=IngestionVerificationState.verified,
            content_hash="h4",
            metadata=meta,
        )
        record = gate.get_proof("src-meta")
        assert record is not None
        assert record.metadata == meta


# =========================================================================
# REQ-3374-005: Source-reference authority preserved
# =========================================================================


class TestSourceReferenceAuthority:
    """Summaries and reports carry source refs, proof refs, and hash/provenance."""

    def test_result_carries_source_ref(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-auth", state=IngestionVerificationState.verified, content_hash="h1"
        )
        result = gate.check("src-auth", "report")
        assert result.source_ref == "src-auth"

    def test_result_carries_proof_ref(self) -> None:
        gate = IngestionGate()
        proof_ref = gate.record_ingestion(
            "src-auth2", state=IngestionVerificationState.verified, content_hash="h2"
        )
        result = gate.check("src-auth2", "report")
        assert result.proof_ref == proof_ref

    def test_result_carries_content_hash(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-auth3", state=IngestionVerificationState.verified, content_hash="h3"
        )
        result = gate.check("src-auth3", "report")
        assert result.content_hash == "h3"

    def test_multiple_sources_preserved_independently(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-x", state=IngestionVerificationState.verified, content_hash="hash_x"
        )
        gate.record_ingestion(
            "src-y", state=IngestionVerificationState.invalid, content_hash="hash_y"
        )
        result_x = gate.check("src-x", "citation")
        result_y = gate.check("src-y", "citation")

        assert result_x.allowed is True
        assert result_x.source_ref == "src-x"
        assert result_x.content_hash == "hash_x"

        assert result_y.allowed is False
        assert result_y.source_ref == "src-y"
        assert result_y.content_hash == "hash_y"

    def test_content_hash_in_record_matches_check(self) -> None:
        gate = IngestionGate()
        gate.record_ingestion(
            "src-match",
            state=IngestionVerificationState.checkpointed,
            content_hash="abc123def456",
        )
        record = gate.get_proof("src-match")
        result = gate.check("src-match", "summary")
        assert record is not None
        assert record.content_hash == result.content_hash

    def test_proof_ref_in_record_matches_check(self) -> None:
        gate = IngestionGate()
        proof_ref = gate.record_ingestion(
            "src-proof-match",
            state=IngestionVerificationState.human_adjudicated,
            content_hash="h7",
        )
        record = gate.get_proof("src-proof-match")
        result = gate.check("src-proof-match", "decision")
        assert record is not None
        assert record.proof_ref == result.proof_ref

    def test_state_consistency_across_calls(self) -> None:
        """Same source queried multiple times returns consistent results."""
        gate = IngestionGate()
        gate.record_ingestion(
            "src-consistent",
            state=IngestionVerificationState.verified,
            content_hash="h8",
        )
        r1 = gate.check("src-consistent", "report")
        r2 = gate.check("src-consistent", "report")
        assert r1.allowed == r2.allowed
        assert r1.state == r2.state
        assert r1.proof_ref == r2.proof_ref
        assert r1.content_hash == r2.content_hash
