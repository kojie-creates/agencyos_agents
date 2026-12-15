# Authority Root Independence Validation
# WQ-141 — Ensure the external verifier operates under a different authority root than the commit path

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  canonical/governance/external_origin_grounding_invariant.md (WQ-129)
  canonical/governance/governance_completeness_definition.md (WQ-136)
  canonical/schemas/commit_bound_contract_v0_2.md
  canonical/governance/validation_authority.md
Date: 2026-04-05

---

## Governing Rule

> **Verification is only independent if the verifier does not share authority root with the
> committing system. A verifier that derives its authority from the same root as the system
> it verifies cannot produce an independent result — it can only produce self-certification.
> Authority independence is a structural property, not a procedural one. Separation of
> authority roots must be structural and explicit, not assumed or declared without evidence.**

---

## 1. Authority Root Model

### 1.1 Definition of Authority Root

An authority root is the origin of governance authority for a system component. It is the
source from which a component's right to evaluate, commit, or validate derives.

Two components share an authority root if:
- They are both governed by the same canonical governance documents as their authority source
- They both derive operational permissions from the same governance layer
- One component's authority is delegated from or dependent on the other component's authority

Two components have distinct authority roots if:
- Each derives authority from a different, independently governed source
- Neither component's authority depends on the other
- Each can operate and reach conclusions without consulting the other's authority model

### 1.2 Authority Ownership: Commit Path

The commit path in InnerLight operates under the authority of:

- `canonical/schemas/commit_bound_contract_v0_2.md` (execution boundary contract)
- `canonical/schemas/commit_attestation_schema_v0_1.md` (attestation authority)
- `canonical/governance/` contracts (admissibility invariants)
- The `admissibility_gate.py` and `admissibility_closure.py` components

The commit path's authority root is: **InnerLight canonical governance layer** — specifically
the governance documents and runtime components declared in `innerlight_v_next/canonical/`.

This authority root is internal to the InnerLight system.

### 1.3 Authority Ownership: External Verifier

An external verifier is any system or component that evaluates an admissibility proof
produced by InnerLight and determines whether the proof is valid.

For the external verifier to be independent, its authority root must:

- Not be derived from InnerLight's internal canonical governance
- Not require access to InnerLight's runtime state or internal validation roles
- Be governed by a separate governance model, independently maintained
- Be capable of reaching a verification conclusion using only the portable proof, the
  declared `governance_version` contracts, and external sources (WQ-132 §3)

**The external verifier's authority root must be distinct from the InnerLight canonical
governance layer.**

---

## 2. Independence Rule

### 2.1 The Rule

A verifier is independent if and only if:

> The verifier's authority root does not overlap with the committing system's authority root,
> and the verifier can reach a verification conclusion without any input from or access to
> the committing system beyond what is encoded in the portable proof and the referenced
> governance version contracts.

### 2.2 What Violates Independence

| Scenario | Violation |
|---|---|
| External verifier is a component of the InnerLight runtime | Shared authority root |
| External verifier's governance is administered by InnerLight team without independent oversight | Shared governance authority |
| External verifier must query InnerLight runtime state to evaluate a proof | Runtime dependency = authority dependency |
| External verifier reuses InnerLight's internal validation roles (QA Tester, Runtime Truth Keeper) | Internal role reuse = not external |
| External verifier's evaluation rules are defined exclusively by InnerLight canonical governance | Authority root overlap |
| InnerLight team can unilaterally change the verifier's evaluation criteria | No independent governance |

### 2.3 What Does Not Violate Independence

| Scenario | Acceptable |
|---|---|
| Verifier uses the same `governance_version` contracts as the committing system | Contracts are the shared interface; authority is still separate |
| Verifier is built using open-source tools also used by InnerLight | Tool sharing is not authority sharing |
| Verifier has read access to canonical governance documents as published artifacts | Reading public contracts is not sharing authority root |
| Verifier's evaluation procedure is defined by WQ-132 §3.1 | The procedure is shared; the authority to execute it is separate |

---

## 3. Authority Separation Validation

### 3.1 Required Validation Questions

Before any external verifier may be used to evaluate an InnerLight admissibility proof,
the following questions must be answered affirmatively:

1. **Root separation:** Is the verifier's governance authority administered independently
   of InnerLight's canonical governance layer?
   → If no → verifier is not independent.

2. **Role separation:** Does the verifier use roles distinct from InnerLight's internal
   validation roles (QA Tester, Runtime Truth Keeper, Architect, Engineer)?
   → If no → verifier reuses internal roles; not independent.

3. **State independence:** Can the verifier complete evaluation using only the portable
   proof, declared governance version contracts, and independently accessible external sources?
   → If no → verifier has runtime dependency; not independent.

4. **Governance independence:** Can the verifier's evaluation criteria be changed without
   InnerLight team's consent or involvement?
   → If no → verifier's authority is not independently governed.

5. **Conclusion independence:** Can the verifier reach a pass or fail verdict without
   consulting InnerLight's internal components?
   → If no → verifier's conclusions depend on internal authority.

### 3.2 Validation Artifact

For each external verifier used in cross-system admissibility verification, a validation
artifact must be produced declaring:

```
verifier_independence_declaration:
  verifier_id:              string    # identifier for the external verifier
  verifier_authority_root:  string    # description of the verifier's authority source
  commit_path_authority:    string    # "InnerLight canonical governance layer"
  roots_are_distinct:       bool      # must be true
  role_overlap:             bool      # must be false
  runtime_dependency:       bool      # must be false
  governance_independence:  bool      # must be true
  validated_by:             string    # who produced this declaration (not InnerLight runtime)
  validated_at:             ISO8601   # timestamp
```

A `verifier_independence_declaration` with `roots_are_distinct: false` or
`role_overlap: true` or `runtime_dependency: true` or `governance_independence: false`
means the verifier is not independent and must not be used.

---

## 4. Failure Modes

### 4.1 Shared Authority Root

**Definition:** The external verifier's authority derives from the same root as the commit
path — InnerLight's canonical governance layer.

**Failure mode:** `SHARED_AUTHORITY_ROOT`

**Effect:** Verification is self-certification. Any result produced is not independently valid.

**Detection:** `verifier_independence_declaration.roots_are_distinct == false`.

**Prevention:** Only use verifiers whose authority is independently governed and documented.

### 4.2 Internal Role Reuse

**Definition:** The external verifier uses InnerLight's internal validation roles (QA Tester,
Runtime Truth Keeper, or others defined in InnerLight's role governance).

**Failure mode:** `INTERNAL_ROLE_REUSE`

**Effect:** The verifier's conclusions are produced by the same authority structure being
verified. Not independent.

**Detection:** `verifier_independence_declaration.role_overlap == true`.

**Prevention:** External verifier must have its own evaluation personnel or components,
not delegated from InnerLight's internal roles.

### 4.3 Verification Dependent on Internal State

**Definition:** The verifier cannot complete evaluation without querying InnerLight's runtime
state, internal memory, or internal knowledge layer.

**Failure mode:** `VERIFICATION_DEPENDS_ON_INTERNAL_STATE`

**Effect:** Verification outcome is contingent on what InnerLight's internal state reports.
Not independent.

**Detection:** `verifier_independence_declaration.runtime_dependency == true`.

**Prevention:** Verify that the portable proof and referenced contracts contain all
information required for evaluation (WQ-132 §3).

### 4.4 Governance Authority Not Independent

**Definition:** InnerLight team can unilaterally change the verifier's evaluation criteria,
authority model, or conclusions without external oversight.

**Failure mode:** `VERIFICATION_NOT_INDEPENDENTLY_GOVERNED`

**Effect:** The independence of the verifier is nominal, not structural.

**Detection:** `verifier_independence_declaration.governance_independence == false`.

**Prevention:** External verifier's governance must be administered by an entity with no
mandatory alignment with InnerLight's governance decisions.

---

## 5. Success Criteria

- Verifier authority root is distinct from InnerLight canonical governance layer
- Verification result does not depend on InnerLight commit authority
- `verifier_independence_declaration` produced and positive for all required fields
- No internal validation roles reused as external verifier
- No runtime state dependency for verification completion
- All failure modes (§4) produce named outcomes
- Independence validated explicitly — not assumed or declared without evidence

---

## Authority

This document is the canonical definition for WQ-141.
It defines the authority independence requirement for any external verifier used in
cross-system admissibility verification (WQ-132).
Architecture must define the `verifier_independence_declaration` structure (this document).
Engineering must produce and store a `verifier_independence_declaration` for each verifier
before it is used in production.
QA must confirm all failure modes (§4) are triggerable and that independence validation
rejects non-independent verifiers.
