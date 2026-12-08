# Cross-System Admissibility Contract
# WQ-132 — Define cross-system admissibility contract

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/pre_existence_admissibility_invariant.md (WQ-122)
  canonical/governance/external_origin_grounding_invariant.md (WQ-129)
  canonical/governance/formation_admissibility_contract.md (WQ-116)
Relates to:
  canonical/schemas/commit_bound_contract_v0_2.md (execution boundary)

---

## Governing Rule

> **An admissibility proof must be independently verifiable by any system that receives it,
> without shared state, shared assumptions, or implicit trust between systems. A proof that
> requires knowledge of the producing system's internal state to evaluate is not admissible
> as a portable proof. Admissibility is not a local property — it is a composable contract.**

This contract governs how admissibility is represented and verified at system boundaries.
It does not replace WQ-122 (existence) or WQ-129 (external grounding). Both are required
as preconditions. This contract adds the composability layer: proofs that satisfy internal
requirements must also be expressible and verifiable externally.

---

## 1. Portable Admissibility Proof — Canonical Structure

A portable admissibility proof is a self-contained artifact that carries everything an
independent system needs to verify admissibility without communication with the producing system.

```
admissibility_proof:
  proof_id:              string        # unique identifier for this proof
  produced_at:           ISO8601       # timestamp of proof production
  producing_system:      string        # identifier of the system that produced this proof
  candidate_state_id:    string        # identifier of the state this proof covers

  provenance_chain:      ProvenanceChain  # as defined in WQ-129 §6
                                          # must include external_grounding_satisfied and terminus

  authority_classification:
    authority_class:     string        # "canonical" | "derived"
    authority_source:    string        # the source that confers authority — must be externally resolvable
    authority_basis:     string        # the rule or contract under which authority is claimed
    classification_at:   ISO8601       # timestamp of classification

  validation_context:
    governance_version:  string        # version identifier for the governance contracts used
    evaluation_rules:    string[]      # list of governance rule IDs applied during evaluation
    evaluated_at:        ISO8601       # timestamp of evaluation
    evaluator_id:        string        # identifier of the evaluating component

  origin_classification:
    origin_class:        string        # "external_origin" | "internal_derived" | "mixed_origin"
                                       # of the candidate_state itself (derived per WQ-129 §4)
    external_grounding_satisfied: bool # must match provenance_chain.external_grounding_satisfied
    grounding_terminus:  string | null # node_id of external_origin terminus (if satisfied)

  proof_integrity:
    proof_hash:          string        # hash of the canonical proof fields for tamper detection
    hash_algorithm:      string        # algorithm used (e.g., SHA-256)
    fields_hashed:       string[]      # list of fields included in hash computation
```

All fields are required. A proof with any absent field is incomplete and must be rejected by
any receiving system.

---

## 2. Required Fields — Definitions and Rules

### 2.1 `provenance_chain`

The provenance chain from WQ-129 §6. Must be fully populated. Must include:
- At least one dependency path
- `external_grounding_satisfied` computed from the chain (not manually set)
- `external_grounding_terminus` if grounding is satisfied

A proof with an empty or abbreviated provenance chain is incomplete.

### 2.2 `authority_classification`

The authority under which the candidate_state makes its claim.

- `authority_source` must be a reference to an artifact or source that is resolvable
  without access to the producing system's internal state.
- `authority_basis` must name the governance rule or contract — not describe it.
- An authority classification that requires shared knowledge to interpret is not portable.

### 2.3 `validation_context`

The evaluation context at time of proof production.

- `governance_version` enables independent systems to confirm they are evaluating against
  the same rule set.
- `evaluation_rules` must list each rule ID applied — not summarize them.
- A receiving system may reject a proof if its governance version is incompatible.

### 2.4 `origin_classification`

Derived from the provenance chain per WQ-129 §4.1.

- `external_grounding_satisfied` must be consistent with the provenance chain. A mismatch
  is a proof integrity failure.
- `origin_class` must reflect the candidate_state's derived origin — not be asserted
  independently of the provenance chain.

### 2.5 `proof_integrity`

A tamper-detection mechanism.

- The hash covers the canonical fields listed in `fields_hashed`.
- Receiving systems must verify the hash before evaluating the proof.
- A proof with a hash mismatch is rejected regardless of its apparent content.

---

## 3. Independent Verification Rules

An independent system (System B) receiving a proof from a producing system (System A) must
be able to evaluate admissibility using only:

1. The proof artifact itself
2. The governance contracts at the `governance_version` specified
3. External sources referenced in the provenance chain (independently accessible)

System B must not require:

- Access to System A's runtime state
- Access to System A's internal memory or knowledge layer
- Shared schemas not identified in the proof's `governance_version`
- Trust assertions from System A that are not encoded in the proof
- Any context established through prior interaction between A and B

### 3.1 Verification Steps

System B's verification procedure:

1. Verify `proof_hash` against the listed fields using `hash_algorithm`.
   If mismatch → reject with `PROOF_INTEGRITY_FAILURE`.

2. Confirm `governance_version` is compatible with System B's governance contracts.
   If incompatible → reject with `GOVERNANCE_VERSION_INCOMPATIBLE`.

3. Walk the `provenance_chain` and confirm `external_grounding_satisfied` is consistent
   with at least one path terminating in `external_origin` with `verifiable: true`.
   If not → reject with `EXTERNAL_GROUNDING_NOT_SATISFIED`.

4. Verify `authority_classification.authority_source` is resolvable without System A.
   If not resolvable → reject with `AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE`.

5. Verify `origin_classification` is consistent with the provenance chain.
   If mismatch → reject with `ORIGIN_CLASSIFICATION_INCONSISTENT`.

6. Confirm all required proof fields are present and non-null.
   If any absent → reject with `INCOMPLETE_PROOF`.

If all steps pass → proof is admissible as a portable proof.

---

## 4. Boundary Representation

At a system boundary, the transmitted artifact must be:

```
boundary_output:
  candidate_state:       CandidateState    # the state being transmitted
  admissibility_proof:   AdmissibilityProof  # the proof as defined in §1
```

Rules:
- An output without an `admissibility_proof` must not be transmitted at a system boundary.
- An output with an incomplete proof must not be transmitted.
- The `candidate_state` and `admissibility_proof` must be consistent — the proof's
  `candidate_state_id` must match the transmitted `candidate_state`.
- The proof must have been produced at the same time as or after the `candidate_state`.

---

## 5. Failure Modes

### 5.1 Implicit Trust Transfer

**Definition:** System A emits an output with the expectation that System B will accept it
as admissible based on prior interaction, shared context, or the producing system's reputation,
without encoding admissibility structure in the proof.

**Detection:** Any output at a system boundary that does not carry a complete
`admissibility_proof` or relies on System B knowing details not in the proof.

**Failure mode:** `IMPLICIT_TRUST_TRANSFER`

**Prevention:** Outputs at system boundaries must carry complete proofs. System B must treat
all proofs as first-time evaluations without memory of prior exchanges.

### 5.2 Authority Leakage

**Definition:** An authority claim in the proof is encoded in a form that is only interpretable
with access to System A's internal state or authority model — making it impossible for System B
to verify independently.

**Detection:** `authority_classification.authority_source` references an internal ID,
internal schema, or internal context not accessible externally.

**Failure mode:** `AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE`

**Prevention:** Authority sources in portable proofs must reference externally accessible
governance documents, named contracts, or versioned governance artifacts — never internal IDs
that require shared context.

### 5.3 Unverifiable Claims

**Definition:** The proof contains claims (about origin, authority, grounding) that cannot
be verified by an independent system because the evidence is inside System A and not encoded
in the proof.

**Detection:** Any proof field that requires knowledge not present in the proof itself or
in the referenced `governance_version` contracts.

**Failure mode:** `UNVERIFIABLE_CLAIM`

**Prevention:** All evidence required to verify each proof field must be either:
- encoded in the proof's provenance_chain, OR
- resolvable from the referenced governance_version contracts

---

## 6. Testability Requirements

This contract is testable if and only if:

1. A complete proof can be produced and independently evaluated without sharing state.
2. Each failure mode (§5) is triggerable and produces the named failure result.
3. Proofs with incomplete fields are rejected at the receiving system.
4. Proofs with hash mismatches are rejected before evaluation.
5. Proofs with external grounding not satisfied are rejected.
6. A valid cross-system exchange (System A produces → System B evaluates) reaches
   consistent admissibility decisions.

Test scope (owned by QA in WQ-134):
- Complete valid proof → independent system accepts
- Incomplete proof (missing field) → rejection with `INCOMPLETE_PROOF`
- Hash mismatch → rejection with `PROOF_INTEGRITY_FAILURE`
- Self-grounded proof → rejection with `EXTERNAL_GROUNDING_NOT_SATISFIED`
- Unresolvable authority source → rejection with `AUTHORITY_NOT_INDEPENDENTLY_RESOLVABLE`
- Manipulated proof → rejection based on hash failure or explicit mismatch

---

## Constraints

- Do not allow reliance on external system assertions to satisfy verification.
- Do not require shared memory or hidden context between systems.
- Boundary representation must be candidate_state + admissibility_proof only.
- Proofs must be evaluated as if they are from an unknown first-time source.
- Proof integrity (hash) must be verified before field-level evaluation.
- If violated → alignment remains local and non-composable; cross-system governance fails.

---

## Authority

This document is the canonical definition for WQ-132.
It extends `external_origin_grounding_invariant.md` (WQ-129) to the cross-system boundary.
Engineering must implement proof emission per §1 and §4 of this document (WQ-133).
QA must validate cross-system verification per §3.1 of this document (WQ-134).
This document is required by any system that receives or produces outputs at a system boundary.
