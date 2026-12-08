"""
WQ-133 — Tests for ProofEmitter and ProofVerifier

Validates admissibility proof emission and independent verification per:
  context/governance/cross_system_admissibility_contract.md (WQ-132)

Test scope (from WQ-132 §6 and WQ-133 success criteria):
  - Valid emission produces complete boundary_output
  - All outputs include verifiable admissibility proofs
  - Emission blocked when grounding not satisfied
  - Emission blocked when candidate_id missing
  - Emission blocked when authority_class missing
  - Independent verification (System B) of a valid proof passes
  - Verification rejects incomplete proof (missing field)
  - Verification rejects hash mismatch (tampered proof)
  - Verification rejects self-grounded proof
  - Verification rejects unresolvable authority source
  - Boundary output structure: candidate_state + admissibility_proof
  - Outputs cannot be emitted without full proof context
"""

import pytest
from .external_origin_validator import ExternalOriginValidator, OriginValidationResult
from .proof_emitter import (
    ProofEmitter,
    ProofVerifier,
    AdmissibilityProof,
    BoundaryOutput,
    EmissionResult,
    VerificationResult,
    EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED,
    EMISSION_BLOCKED_MISSING_CANDIDATE_ID,
    EMISSION_BLOCKED_MISSING_AUTHORITY,
    EMISSION_BLOCKED_INCOMPLETE_PROOF,
    PROOF_INTEGRITY_FAILURE,
    GOVERNANCE_VERSION_INCOMPATIBLE,
    EXTERNAL_GROUNDING_NOT_SATISFIED,
    AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE,
    ORIGIN_CLASSIFICATION_INCONSISTENT,
    INCOMPLETE_PROOF,
    GOVERNANCE_VERSION,
    HASHED_FIELDS,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _external_node(node_id="ext_001", external_entry="user_input_session_boundary"):
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "external_origin",
        "external_entry": external_entry,
        "verifiable": True,
    }


def _internal_node(node_id="int_001"):
    return {
        "node_id": node_id,
        "source_id": node_id,
        "origin_class": "internal_derived",
        "external_entry": None,
        "verifiable": False,
    }


def _valid_candidate_admissibility(external_entry="user_input"):
    return {
        "provenance": {
            "source_id": "context_src_001",
            "authority_class": "context",
            "produced_at": "2026-04-05T00:00:00+00:00",
            "context_state_at": "state_v1",
            "provenance_chain": [_external_node("ext_001", external_entry)],
        },
        "authority_context": "innerlight_session",
        "source_artifacts": ["artifact_001"],
        "freshness_marker": "state_v1",
        "admissibility_class": "constructable-authoritative",
    }


def _valid_candidate_state(candidate_id="cand_001"):
    return {
        "candidate_id": candidate_id,
        "candidate_admissibility": _valid_candidate_admissibility(),
        "content": "test candidate content",
    }


def _get_valid_origin_result(admissibility=None):
    """Run the validator against a valid chain and return the result."""
    validator = ExternalOriginValidator()
    if admissibility is None:
        admissibility = _valid_candidate_admissibility()
    return validator.validate_candidate_admissibility(admissibility)


@pytest.fixture
def emitter():
    return ProofEmitter()


@pytest.fixture
def verifier():
    return ProofVerifier()


@pytest.fixture
def valid_emission(emitter):
    """A pre-computed valid emission for reuse in verification tests."""
    candidate = _valid_candidate_state()
    admissibility = candidate["candidate_admissibility"]
    origin_result = _get_valid_origin_result(admissibility)
    return emitter.emit(candidate, admissibility, origin_result)


# ---------------------------------------------------------------------------
# Emission — valid cases
# ---------------------------------------------------------------------------


class TestProofEmissionValid:

    def test_valid_emission_succeeds(self, emitter):
        """Valid candidate with external grounding produces emitted=True."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        assert result.emitted is True
        assert result.boundary_output is not None
        assert result.failure_type is None

    def test_boundary_output_contains_candidate_state(self, emitter):
        """BoundaryOutput carries the original candidate_state."""
        candidate = _valid_candidate_state("cand_xyz")
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        assert result.boundary_output.candidate_state["candidate_id"] == "cand_xyz"

    def test_boundary_output_contains_proof(self, emitter):
        """BoundaryOutput.admissibility_proof is an AdmissibilityProof instance."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        assert isinstance(
            result.boundary_output.admissibility_proof, AdmissibilityProof
        )

    def test_proof_candidate_state_id_matches(self, emitter):
        """proof.candidate_state_id matches the emitted candidate_id."""
        candidate = _valid_candidate_state("cand_abc")
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        assert (
            result.boundary_output.admissibility_proof.candidate_state_id == "cand_abc"
        )

    def test_proof_has_all_required_fields(self, emitter):
        """Emitted proof has all nine required fields non-empty."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        proof = result.boundary_output.admissibility_proof

        assert proof.proof_id
        assert proof.produced_at
        assert proof.producing_system
        assert proof.candidate_state_id
        assert proof.provenance_chain is not None
        assert proof.authority_classification
        assert proof.validation_context
        assert proof.origin_classification
        assert proof.proof_integrity

    def test_proof_external_grounding_satisfied_true(self, emitter):
        """Emitted proof has external_grounding_satisfied=True."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        proof = result.boundary_output.admissibility_proof
        assert proof.origin_classification["external_grounding_satisfied"] is True

    def test_proof_integrity_hash_present(self, emitter):
        """Emitted proof has proof_hash and hash_algorithm in proof_integrity."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        proof = result.boundary_output.admissibility_proof
        assert "proof_hash" in proof.proof_integrity
        assert proof.proof_integrity["hash_algorithm"] == "sha256"
        assert proof.proof_integrity["fields_hashed"] == HASHED_FIELDS

    def test_proof_governance_version_present(self, emitter):
        """Emitted proof carries the context governance_version."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        proof = result.boundary_output.admissibility_proof
        assert proof.validation_context["governance_version"] == GOVERNANCE_VERSION

    def test_emission_produces_unique_proof_ids(self, emitter):
        """Two emissions of the same candidate produce different proof_ids."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]
        origin_result = _get_valid_origin_result(admissibility)

        r1 = emitter.emit(candidate, admissibility, origin_result)
        r2 = emitter.emit(candidate, admissibility, origin_result)
        assert (
            r1.boundary_output.admissibility_proof.proof_id
            != r2.boundary_output.admissibility_proof.proof_id
        )


# ---------------------------------------------------------------------------
# Emission — blocked cases
# ---------------------------------------------------------------------------


class TestProofEmissionBlocked:

    def test_emission_blocked_when_grounding_not_satisfied(self, emitter):
        """Emission blocked when origin_validation_result.grounding_satisfied=False."""
        candidate = _valid_candidate_state()
        admissibility = candidate["candidate_admissibility"]

        # Internal-only chain — grounding not satisfied
        internal_admissibility = dict(admissibility)
        internal_admissibility["provenance"] = dict(admissibility["provenance"])
        internal_admissibility["provenance"]["provenance_chain"] = [_internal_node()]

        validator = ExternalOriginValidator()
        bad_origin = validator.validate_candidate_admissibility(internal_admissibility)
        assert bad_origin.grounding_satisfied is False

        result = emitter.emit(candidate, internal_admissibility, bad_origin)
        assert result.emitted is False
        assert result.failure_type == EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED
        assert result.boundary_output is None

    def test_emission_blocked_when_candidate_id_missing(self, emitter):
        """Emission blocked when candidate_state has no id field."""
        candidate = {"content": "no id here"}
        admissibility = _valid_candidate_admissibility()
        origin_result = _get_valid_origin_result(admissibility)

        result = emitter.emit(candidate, admissibility, origin_result)
        assert result.emitted is False
        assert result.failure_type == EMISSION_BLOCKED_MISSING_CANDIDATE_ID

    def test_emission_blocked_when_authority_class_missing(self, emitter):
        """Emission blocked when authority_class absent from provenance."""
        candidate = _valid_candidate_state()
        admissibility = _valid_candidate_admissibility()
        admissibility["provenance"] = dict(admissibility["provenance"])
        admissibility["provenance"]["authority_class"] = ""

        origin_result = _get_valid_origin_result(admissibility)
        # Force grounding satisfied by patching — in real usage this would come from validator
        # Use a manually constructed OriginValidationResult to isolate this test
        from .external_origin_validator import NodeOriginResult

        patched_origin = OriginValidationResult(
            grounding_satisfied=True,
            grounding_terminus="ext_001",
            failure_type=None,
            node_results=[],
            detail="patched for test",
        )
        result = emitter.emit(candidate, admissibility, patched_origin)
        assert result.emitted is False
        assert result.failure_type == EMISSION_BLOCKED_MISSING_AUTHORITY


# ---------------------------------------------------------------------------
# Independent verification — valid cases
# ---------------------------------------------------------------------------


class TestProofVerificationValid:

    def test_valid_proof_passes_all_verification_steps(self, verifier, valid_emission):
        """A proof produced by ProofEmitter passes all six verification steps."""
        assert valid_emission.emitted is True
        proof = valid_emission.boundary_output.admissibility_proof

        result = verifier.verify(proof)
        assert result.verified is True
        assert result.failure_type is None

    def test_independent_system_verification_consistent(self, verifier, valid_emission):
        """Independent verifier (System B) reaches same decision as producer (System A)."""
        proof = valid_emission.boundary_output.admissibility_proof

        # Verify twice — simulates two independent evaluations
        r1 = verifier.verify(proof)
        r2 = verifier.verify(proof)
        assert r1.verified == r2.verified
        assert r1.failure_type == r2.failure_type


# ---------------------------------------------------------------------------
# Independent verification — failure cases
# ---------------------------------------------------------------------------


class TestProofVerificationFailures:

    def test_tampered_proof_hash_fails(self, verifier, valid_emission):
        """Tampered proof_hash → PROOF_INTEGRITY_FAILURE."""
        proof = valid_emission.boundary_output.admissibility_proof
        tampered_integrity = dict(proof.proof_integrity)
        tampered_integrity["proof_hash"] = "deadbeef" * 8

        tampered_proof = AdmissibilityProof(
            proof_id=proof.proof_id,
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=proof.validation_context,
            origin_classification=proof.origin_classification,
            proof_integrity=tampered_integrity,
        )
        result = verifier.verify(tampered_proof)
        assert result.verified is False
        assert result.failure_type == PROOF_INTEGRITY_FAILURE

    def test_wrong_governance_version_fails(self, verifier, valid_emission):
        """Incompatible governance_version → GOVERNANCE_VERSION_INCOMPATIBLE."""
        proof = valid_emission.boundary_output.admissibility_proof
        bad_ctx = dict(proof.validation_context)
        bad_ctx["governance_version"] = "innerlight-v0.0.0-unknown"

        # Rebuild proof with bad governance version and recompute hash
        from .proof_emitter import _compute_proof_hash

        bad_proof_pre = AdmissibilityProof(
            proof_id=proof.proof_id,
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=bad_ctx,
            origin_classification=proof.origin_classification,
            proof_integrity={},
        )
        new_hash = _compute_proof_hash(bad_proof_pre)
        bad_proof = AdmissibilityProof(
            proof_id=proof.proof_id,
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=bad_ctx,
            origin_classification=proof.origin_classification,
            proof_integrity={
                "proof_hash": new_hash,
                "hash_algorithm": "sha256",
                "fields_hashed": HASHED_FIELDS,
            },
        )
        result = verifier.verify(bad_proof)
        assert result.verified is False
        assert result.failure_type == GOVERNANCE_VERSION_INCOMPATIBLE

    def test_self_grounded_proof_fails_verification(self, verifier, emitter):
        """Proof with self-grounded chain cannot be constructed — grounding blocked at emission."""
        candidate = _valid_candidate_state()
        admissibility = _valid_candidate_admissibility()
        admissibility["provenance"] = dict(admissibility["provenance"])
        admissibility["provenance"]["provenance_chain"] = [_internal_node()]

        validator = ExternalOriginValidator()
        bad_origin = validator.validate_candidate_admissibility(admissibility)
        result = emitter.emit(candidate, admissibility, bad_origin)
        # Self-grounded proofs are blocked at emission — they cannot reach verification
        assert result.emitted is False
        assert result.failure_type == EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED

    def test_incomplete_proof_fails_verification(self, verifier, valid_emission):
        """Proof missing required field → INCOMPLETE_PROOF."""
        proof = valid_emission.boundary_output.admissibility_proof
        # Construct proof with empty proof_id
        incomplete = AdmissibilityProof(
            proof_id="",
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=proof.validation_context,
            origin_classification=proof.origin_classification,
            proof_integrity=proof.proof_integrity,
        )
        result = verifier.verify(incomplete)
        assert result.verified is False
        assert result.failure_type == INCOMPLETE_PROOF

    def test_non_proof_object_fails_verification(self, verifier):
        """Non-AdmissibilityProof input → INCOMPLETE_PROOF."""
        result = verifier.verify({"proof_id": "fake"})
        assert result.verified is False
        assert result.failure_type == INCOMPLETE_PROOF

    def test_inconsistent_grounding_terminus_fails(self, verifier, valid_emission):
        """Mismatched grounding_terminus → ORIGIN_CLASSIFICATION_INCONSISTENT."""
        proof = valid_emission.boundary_output.admissibility_proof
        bad_origin = dict(proof.origin_classification)
        bad_origin["grounding_terminus"] = "wrong_node_id"

        from .proof_emitter import _compute_proof_hash

        bad_proof_pre = AdmissibilityProof(
            proof_id=proof.proof_id,
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=proof.validation_context,
            origin_classification=bad_origin,
            proof_integrity={},
        )
        new_hash = _compute_proof_hash(bad_proof_pre)
        bad_proof = AdmissibilityProof(
            proof_id=proof.proof_id,
            produced_at=proof.produced_at,
            producing_system=proof.producing_system,
            candidate_state_id=proof.candidate_state_id,
            provenance_chain=proof.provenance_chain,
            authority_classification=proof.authority_classification,
            validation_context=proof.validation_context,
            origin_classification=bad_origin,
            proof_integrity={
                "proof_hash": new_hash,
                "hash_algorithm": "sha256",
                "fields_hashed": HASHED_FIELDS,
            },
        )
        result = verifier.verify(bad_proof)
        assert result.verified is False
        assert result.failure_type == ORIGIN_CLASSIFICATION_INCONSISTENT
