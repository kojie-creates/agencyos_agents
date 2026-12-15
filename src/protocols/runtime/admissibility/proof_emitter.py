"""
WQ-133 — Admissibility Proof Emission at System Boundary

Serializes admissibility proofs for system boundary output per:
  context/governance/cross_system_admissibility_contract.md (WQ-132)

Responsibilities:
  - Build complete AdmissibilityProof structures from candidate_admissibility
    and external-origin validation results.
  - Compute proof_integrity hash over context fields.
  - Wrap candidate_state + admissibility_proof into a BoundaryOutput.
  - Block emission when proof is incomplete.
  - Enable independent verification by external systems (WQ-132 §3.1).

Authority:
  context/governance/cross_system_admissibility_contract.md (WQ-132)
  context/governance/external_origin_grounding_invariant.md (WQ-129)

Usage:
  from src.protocols.runtime.admissibility.proof_emitter import ProofEmitter, EmissionResult

  emitter = ProofEmitter()
  result = emitter.emit(
      candidate_state=candidate,
      candidate_admissibility=candidate["candidate_admissibility"],
      origin_validation_result=origin_result,
  )
  if result.emitted:
      boundary_output = result.boundary_output
  else:
      # blocked — result.failure_type has the reason
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .external_origin_validator import OriginValidationResult, ExternalOriginValidator


# ---------------------------------------------------------------------------
# Governance version identifier — bumped when governance contracts change
# ---------------------------------------------------------------------------

GOVERNANCE_VERSION = "innerlight-v1.0.0-wq132"

# Evaluation rules applied during proof production (WQ-132 §2.3)
EVALUATION_RULES = [
    "WQ-067",  # execution boundary gate
    "WQ-111",  # extended admissibility invariant
    "WQ-116",  # formation-time admissibility contract
    "WQ-122",  # pre-existence admissibility invariant
    "WQ-129",  # external-origin grounding invariant
    "WQ-132",  # cross-system admissibility contract
]

# Fields included in proof_integrity hash (WQ-132 §2.5)
HASHED_FIELDS = [
    "proof_id",
    "produced_at",
    "producing_system",
    "candidate_state_id",
    "authority_classification",
    "validation_context",
    "origin_classification",
]

PRODUCING_SYSTEM_ID = "innerlight-runtime"

# Typed failure constants for emission
EMISSION_BLOCKED_INCOMPLETE_PROOF = "EMISSION_BLOCKED_INCOMPLETE_PROOF"
EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED = "EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED"
EMISSION_BLOCKED_MISSING_CANDIDATE_ID = "EMISSION_BLOCKED_MISSING_CANDIDATE_ID"
EMISSION_BLOCKED_MISSING_AUTHORITY = "EMISSION_BLOCKED_MISSING_AUTHORITY"
EMISSION_BLOCKED_HASH_FAILURE = "EMISSION_BLOCKED_HASH_FAILURE"
EMISSION_BLOCKED_INTERNAL_ERROR = "EMISSION_BLOCKED_INTERNAL_ERROR"


# ---------------------------------------------------------------------------
# Output types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AdmissibilityProof:
    """
    Portable admissibility proof per WQ-132 §1.

    All fields required. A proof with any absent field is incomplete and must
    be rejected by any receiving system (WQ-132 §3.1 step 6).
    """

    proof_id: str
    produced_at: str  # ISO8601
    producing_system: str
    candidate_state_id: str
    provenance_chain: List[Dict[str, Any]]  # WQ-129 §6 nodes
    authority_classification: Dict[
        str, str
    ]  # authority_class, authority_source, authority_basis, classification_at
    validation_context: Dict[
        str, Any
    ]  # governance_version, evaluation_rules, evaluated_at, evaluator_id
    origin_classification: Dict[
        str, Any
    ]  # origin_class, external_grounding_satisfied, grounding_terminus
    proof_integrity: Dict[str, str]  # proof_hash, hash_algorithm, fields_hashed


@dataclass(frozen=True)
class BoundaryOutput:
    """
    context boundary output per WQ-132 §4.

    candidate_state + admissibility_proof — the only permitted boundary form.
    """

    candidate_state: Dict[str, Any]
    admissibility_proof: AdmissibilityProof


@dataclass(frozen=True)
class EmissionResult:
    """
    Result of a proof emission attempt.

    Fields:
        emitted:        True if emission succeeded and boundary_output is populated.
        boundary_output: The boundary output when emitted=True; None otherwise.
        failure_type:   Named failure mode when emitted=False; None when emitted=True.
        detail:         Human-readable context.
    """

    emitted: bool
    boundary_output: Optional[BoundaryOutput]
    failure_type: Optional[str]
    detail: str


# ---------------------------------------------------------------------------
# Verifier — standalone independent verification per WQ-132 §3.1
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VerificationResult:
    """
    Result of independent proof verification per WQ-132 §3.1.

    Fields:
        verified:       True if all six verification steps pass.
        failure_type:   Named failure mode when verified=False.
        detail:         Human-readable context.
    """

    verified: bool
    failure_type: Optional[str]
    detail: str


# Verification failure constants from WQ-132 §3.1
PROOF_INTEGRITY_FAILURE = "PROOF_INTEGRITY_FAILURE"
GOVERNANCE_VERSION_INCOMPATIBLE = "GOVERNANCE_VERSION_INCOMPATIBLE"
EXTERNAL_GROUNDING_NOT_SATISFIED = "EXTERNAL_GROUNDING_NOT_SATISFIED"
AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE = "AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE"
ORIGIN_CLASSIFICATION_INCONSISTENT = "ORIGIN_CLASSIFICATION_INCONSISTENT"
INCOMPLETE_PROOF = "INCOMPLETE_PROOF"


class ProofVerifier:
    """
    Independent proof verifier per WQ-132 §3.1.

    Implements the six-step verification procedure. Requires only the proof
    artifact and compatible governance contracts — no shared state with producer.
    """

    COMPATIBLE_GOVERNANCE_VERSIONS = {GOVERNANCE_VERSION}

    def verify(self, proof: Any) -> VerificationResult:
        """
        Verify a proof per WQ-132 §3.1 six-step procedure.

        Step 1: Hash integrity
        Step 2: Governance version compatibility
        Step 3: External grounding satisfied
        Step 4: Authority independently resolvable
        Step 5: Origin classification consistent with provenance chain
        Step 6: All required fields present
        """
        try:
            return self._verify(proof)
        except Exception as exc:
            return VerificationResult(
                verified=False,
                failure_type=PROOF_INTEGRITY_FAILURE,
                detail=f"verification_failure: {exc}",
            )

    def _verify(self, proof: Any) -> VerificationResult:
        # Step 6 first: all required fields must be present
        completeness = self._check_completeness(proof)
        if not completeness.verified:
            return completeness

        # Step 1: verify hash integrity
        integrity = self._verify_hash(proof)
        if not integrity.verified:
            return integrity

        # Step 2: governance version compatibility
        gov_version = proof.validation_context.get("governance_version", "")
        if gov_version not in self.COMPATIBLE_GOVERNANCE_VERSIONS:
            return VerificationResult(
                verified=False,
                failure_type=GOVERNANCE_VERSION_INCOMPATIBLE,
                detail=f"governance_version '{gov_version}' is not compatible with this verifier",
            )

        # Step 3: external grounding satisfied
        origin_cls = proof.origin_classification
        if not origin_cls.get("external_grounding_satisfied", False):
            return VerificationResult(
                verified=False,
                failure_type=EXTERNAL_GROUNDING_NOT_SATISFIED,
                detail="origin_classification.external_grounding_satisfied is False",
            )

        # Cross-check provenance_chain grounding
        validator = ExternalOriginValidator()
        chain_result = validator.validate_provenance_chain(proof.provenance_chain)
        if not chain_result.grounding_satisfied:
            return VerificationResult(
                verified=False,
                failure_type=EXTERNAL_GROUNDING_NOT_SATISFIED,
                detail=(
                    f"provenance_chain grounding check failed: {chain_result.failure_type} — "
                    f"{chain_result.detail}"
                ),
            )

        # Consistency: origin_classification must match chain result
        if origin_cls.get("grounding_terminus") != chain_result.grounding_terminus:
            return VerificationResult(
                verified=False,
                failure_type=ORIGIN_CLASSIFICATION_INCONSISTENT,
                detail=(
                    f"origin_classification.grounding_terminus '{origin_cls.get('grounding_terminus')}' "
                    f"does not match computed terminus '{chain_result.grounding_terminus}'"
                ),
            )

        # Step 4: authority independently resolvable
        auth = proof.authority_classification
        authority_source = auth.get("authority_source", "")
        if not authority_source or self._is_internal_only_reference(authority_source):
            return VerificationResult(
                verified=False,
                failure_type=AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE,
                detail=(
                    f"authority_source '{authority_source}' requires internal system "
                    "knowledge to resolve — not independently verifiable"
                ),
            )

        # Step 5: origin_classification consistent with provenance chain
        claimed_origin = origin_cls.get("origin_class")
        if claimed_origin not in (
            "external_origin",
            "internal_derived",
            "mixed_origin",
        ):
            return VerificationResult(
                verified=False,
                failure_type=ORIGIN_CLASSIFICATION_INCONSISTENT,
                detail=f"origin_class '{claimed_origin}' is not a valid origin class",
            )

        return VerificationResult(
            verified=True,
            failure_type=None,
            detail="all six verification steps passed",
        )

    def _check_completeness(self, proof: Any) -> VerificationResult:
        """Step 6: all required proof fields present and non-None."""
        if not isinstance(proof, AdmissibilityProof):
            return VerificationResult(
                verified=False,
                failure_type=INCOMPLETE_PROOF,
                detail="proof is not an AdmissibilityProof instance",
            )
        required_attrs = [
            "proof_id",
            "produced_at",
            "producing_system",
            "candidate_state_id",
            "provenance_chain",
            "authority_classification",
            "validation_context",
            "origin_classification",
            "proof_integrity",
        ]
        missing = [a for a in required_attrs if not getattr(proof, a, None)]
        if missing:
            return VerificationResult(
                verified=False,
                failure_type=INCOMPLETE_PROOF,
                detail=f"missing required proof fields: {missing}",
            )
        return VerificationResult(verified=True, failure_type=None, detail="complete")

    def _verify_hash(self, proof: AdmissibilityProof) -> VerificationResult:
        """Step 1: recompute hash and compare to stored proof_hash."""
        integrity = proof.proof_integrity
        stored_hash = integrity.get("proof_hash", "")
        algorithm = integrity.get("hash_algorithm", "sha256")
        if algorithm != "sha256":
            return VerificationResult(
                verified=False,
                failure_type=PROOF_INTEGRITY_FAILURE,
                detail=f"unsupported hash algorithm: '{algorithm}'",
            )
        computed = _compute_proof_hash(proof)
        if computed != stored_hash:
            return VerificationResult(
                verified=False,
                failure_type=PROOF_INTEGRITY_FAILURE,
                detail="proof_hash does not match recomputed hash — proof may have been tampered",
            )
        return VerificationResult(
            verified=True, failure_type=None, detail="hash verified"
        )

    def _is_internal_only_reference(self, authority_source: str) -> bool:
        """True if authority_source looks like an internal system ID."""
        internal_prefixes = ("innerlight_internal", "runtime_state", "system_state")
        lower = authority_source.lower()
        return any(lower.startswith(p) for p in internal_prefixes)


# ---------------------------------------------------------------------------
# Hash computation
# ---------------------------------------------------------------------------


def _compute_proof_hash(proof: AdmissibilityProof) -> str:
    """
    Compute SHA-256 over the context hashed fields per WQ-132 §2.5.

    Uses deterministic JSON serialization (sorted keys).
    """
    hash_payload: Dict[str, Any] = {
        "proof_id": proof.proof_id,
        "produced_at": proof.produced_at,
        "producing_system": proof.producing_system,
        "candidate_state_id": proof.candidate_state_id,
        "authority_classification": proof.authority_classification,
        "validation_context": proof.validation_context,
        "origin_classification": proof.origin_classification,
    }
    serialized = json.dumps(hash_payload, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Emitter
# ---------------------------------------------------------------------------


class ProofEmitter:
    """
    WQ-133 — Admissibility proof emitter for system boundary outputs.

    Builds complete AdmissibilityProof structures and wraps them with
    candidate_state into BoundaryOutput. Blocks emission when proof is
    incomplete or grounding is not satisfied.

    Fails closed: any exception produces a blocked EmissionResult.
    """

    def emit(
        self,
        candidate_state: Dict[str, Any],
        candidate_admissibility: Dict[str, Any],
        origin_validation_result: OriginValidationResult,
    ) -> EmissionResult:
        """
        Produce a BoundaryOutput containing the candidate_state and a
        complete admissibility proof.

        Args:
            candidate_state:          The state to be emitted at the boundary.
            candidate_admissibility:  The candidate_admissibility dict from the
                                      candidate_state (WQ-116 §3.1).
            origin_validation_result: Result from ExternalOriginValidator —
                                      must have grounding_satisfied=True.

        Returns:
            EmissionResult with emitted=True and boundary_output when successful,
            or emitted=False with failure_type when blocked.
        """
        try:
            return self._emit(
                candidate_state, candidate_admissibility, origin_validation_result
            )
        except Exception as exc:
            return EmissionResult(
                emitted=False,
                boundary_output=None,
                failure_type=EMISSION_BLOCKED_INTERNAL_ERROR,
                detail=f"emission_failure: {exc}",
            )

    def _emit(
        self,
        candidate_state: Dict[str, Any],
        candidate_admissibility: Dict[str, Any],
        origin_result: OriginValidationResult,
    ) -> EmissionResult:
        # Block if grounding not satisfied — do not emit without external grounding
        if not origin_result.grounding_satisfied:
            return EmissionResult(
                emitted=False,
                boundary_output=None,
                failure_type=EMISSION_BLOCKED_GROUNDING_NOT_SATISFIED,
                detail=(
                    f"emission blocked — external grounding not satisfied: "
                    f"{origin_result.failure_type}: {origin_result.detail}"
                ),
            )

        # Extract candidate_state_id
        candidate_state_id = (
            candidate_state.get("candidate_id")
            or candidate_state.get("id")
            or candidate_state.get("state_id")
        )
        if not candidate_state_id:
            return EmissionResult(
                emitted=False,
                boundary_output=None,
                failure_type=EMISSION_BLOCKED_MISSING_CANDIDATE_ID,
                detail="candidate_state has no candidate_id / id / state_id field",
            )

        # Extract authority fields from candidate_admissibility
        provenance = candidate_admissibility.get("provenance", {})
        authority_class = provenance.get("authority_class", "")
        if not authority_class:
            return EmissionResult(
                emitted=False,
                boundary_output=None,
                failure_type=EMISSION_BLOCKED_MISSING_AUTHORITY,
                detail="candidate_admissibility.provenance.authority_class is absent",
            )

        now = datetime.now(timezone.utc).isoformat()
        proof_id = f"proof_{secrets.token_hex(12)}"

        # Build authority_classification (WQ-132 §2.2)
        authority_source = provenance.get("source_id", "")
        authority_classification = {
            "authority_class": authority_class,
            "authority_source": authority_source,
            "authority_basis": f"formation_admissibility_contract_WQ-116/{authority_class}",
            "classification_at": provenance.get("produced_at", now),
        }

        # Build validation_context (WQ-132 §2.3)
        validation_context = {
            "governance_version": GOVERNANCE_VERSION,
            "evaluation_rules": EVALUATION_RULES,
            "evaluated_at": now,
            "evaluator_id": PRODUCING_SYSTEM_ID,
        }

        # Build origin_classification (WQ-132 §2.4) from origin_result
        # Derive origin_class from provenance_chain result
        # If grounding satisfied → at minimum mixed or external; use terminus node's class
        # Conservative: use external_origin when grounding is satisfied
        origin_classification = {
            "origin_class": (
                "external_origin"
                if origin_result.grounding_satisfied
                else "internal_derived"
            ),
            "external_grounding_satisfied": origin_result.grounding_satisfied,
            "grounding_terminus": origin_result.grounding_terminus,
        }

        # Extract provenance_chain for proof
        provenance_chain = provenance.get("provenance_chain", [])

        # Build the proof (without integrity hash yet)
        proof_data = AdmissibilityProof(
            proof_id=proof_id,
            produced_at=now,
            producing_system=PRODUCING_SYSTEM_ID,
            candidate_state_id=str(candidate_state_id),
            provenance_chain=provenance_chain,
            authority_classification=authority_classification,
            validation_context=validation_context,
            origin_classification=origin_classification,
            proof_integrity={},  # placeholder — replaced below
        )

        # Compute hash over context fields
        proof_hash = _compute_proof_hash(proof_data)

        # Rebuild with integrity hash (frozen dataclass — reconstruct)
        proof = AdmissibilityProof(
            proof_id=proof_id,
            produced_at=proof_data.produced_at,
            producing_system=proof_data.producing_system,
            candidate_state_id=proof_data.candidate_state_id,
            provenance_chain=proof_data.provenance_chain,
            authority_classification=proof_data.authority_classification,
            validation_context=proof_data.validation_context,
            origin_classification=proof_data.origin_classification,
            proof_integrity={
                "proof_hash": proof_hash,
                "hash_algorithm": "sha256",
                "fields_hashed": HASHED_FIELDS,
            },
        )

        # Completeness check — should never fail at this point but enforced defensively
        verifier = ProofVerifier()
        completeness = verifier._check_completeness(proof)
        if not completeness.verified:
            return EmissionResult(
                emitted=False,
                boundary_output=None,
                failure_type=EMISSION_BLOCKED_INCOMPLETE_PROOF,
                detail=f"proof completeness check failed: {completeness.detail}",
            )

        boundary_output = BoundaryOutput(
            candidate_state=candidate_state,
            admissibility_proof=proof,
        )

        return EmissionResult(
            emitted=True,
            boundary_output=boundary_output,
            failure_type=None,
            detail=f"proof emitted — proof_id: {proof_id}",
        )
