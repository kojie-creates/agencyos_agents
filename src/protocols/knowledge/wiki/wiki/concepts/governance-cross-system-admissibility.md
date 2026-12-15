---
authority: derived
source: raw/governance--cross_system_admissibility_contract.md
last_updated: 2026-04-05
---

# Cross-System Admissibility Contract (WQ-132)

An admissibility proof must be independently verifiable by any system that receives it, without shared state, shared assumptions, or implicit trust between systems. A proof requiring knowledge of the producing system's internal state is not admissible as a portable proof. Admissibility is a composable contract, not a local property.

Source: `raw/governance--cross_system_admissibility_contract.md`

---

## Portable Admissibility Proof Structure

A portable admissibility proof is a self-contained artifact. All fields are required — a proof with any absent field is incomplete and must be rejected.

```
admissibility_proof:
  proof_id:              string
  produced_at:           ISO8601
  producing_system:      string
  candidate_state_id:    string
  provenance_chain:      ProvenanceChain   # per WQ-129 §6
  authority_classification:
    authority_class:     "canonical" | "derived"
    authority_source:    string            # externally resolvable
    authority_basis:     string
    classification_at:   ISO8601
  validation_context:
    governance_version:  string
    evaluation_rules:    string[]
    evaluated_at:        ISO8601
    evaluator_id:        string
  origin_classification:
    origin_class:        string
    external_grounding_satisfied: bool    # must match provenance_chain
    grounding_terminus:  string | null
  proof_integrity:
    proof_hash:          string
    hash_algorithm:      string
    fields_hashed:       string[]
```

---

## Independent Verification Rules

System B receiving a proof from System A must evaluate using only: (1) the proof artifact, (2) governance contracts at the declared `governance_version`, and (3) externally accessible sources in the provenance chain.

System B must NOT require access to System A's runtime state, internal memory, shared schemas not in the proof, trust assertions from A, or prior interaction context.

### Verification Steps (System B)

1. Verify `proof_hash` against listed fields. Mismatch → `PROOF_INTEGRITY_FAILURE`.
2. Confirm `governance_version` is compatible. Incompatible → `GOVERNANCE_VERSION_INCOMPATIBLE`.
3. Walk provenance chain; confirm external grounding satisfied with at least one verified `external_origin` terminus. If not → `EXTERNAL_GROUNDING_NOT_SATISFIED`.
4. Verify `authority_source` is resolvable without System A. If not → `AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE`.
5. Verify `origin_classification` consistent with provenance chain. Mismatch → `ORIGIN_CLASSIFICATION_INCONSISTENT`.
6. Confirm all required fields present. Any absent → `INCOMPLETE_PROOF`.

---

## Boundary Representation

At a system boundary, transmitted artifact must be:

```
boundary_output:
  candidate_state:     CandidateState
  admissibility_proof: AdmissibilityProof
```

An output without `admissibility_proof`, with an incomplete proof, or where `candidate_state_id` does not match, must not be transmitted.

---

## Failure Modes

- `IMPLICIT_TRUST_TRANSFER` — output emitted without complete proof, expecting acceptance from prior relationship
- `AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE` — authority_source references internal ID requiring shared context
- `UNVERIFIABLE_CLAIM` — proof field evidence not present in proof or governance_version contracts

---

## Status and Ownership

**Current status: ARCHITECTURAL** — WQ-132 defines the contract. WQ-133 (Engineering: implement proof emission) and WQ-134 (QA: validate cross-system verification) are pending. This dimension is not closed until WQ-134 passes.

See also: [Governance Completeness Definition](governance-completeness.md) — Dimension 6.
