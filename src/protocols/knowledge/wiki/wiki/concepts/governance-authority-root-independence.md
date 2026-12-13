---
authority: derived
source: raw/governance--authority_root_independence.md
last_updated: 2026-04-05
---

# Authority Root Independence Validation (WQ-141)

Verification is only independent if the verifier does not share authority root with the committing system. A verifier that derives its authority from the same root as the system it verifies can only produce self-certification. Authority independence is a structural property, not a procedural one.

Source: `raw/governance--authority_root_independence.md`

---

## Authority Root Model

An authority root is the origin of governance authority for a system component.

**Shared authority root:** Both components governed by the same canonical governance documents; one component's authority delegated from or dependent on the other's.

**Distinct authority roots:** Each derives authority from a different, independently governed source; neither depends on the other; each can reach conclusions without consulting the other's authority model.

### Commit Path Authority Root

The commit path operates under InnerLight's canonical governance layer — specifically `canonical/schemas/commit_bound_contract_v0_2.md`, `canonical/schemas/commit_attestation_schema_v0_1.md`, `canonical/governance/` contracts, and `admissibility_gate.py` / `admissibility_closure.py`. This authority root is internal to the InnerLight system.

### External Verifier Authority Root

For independence, the external verifier's authority root must: not derive from InnerLight's internal canonical governance; not require access to InnerLight's runtime state or internal validation roles; be independently maintained; be capable of reaching a verification conclusion using only the portable proof, the declared `governance_version` contracts, and external sources (WQ-132 §3).

---

## Independence Rule

A verifier is independent if and only if: the verifier's authority root does not overlap with the committing system's authority root, and the verifier can reach a pass/fail verdict using only the portable proof and referenced governance version contracts — without input from the committing system.

### Violations of Independence

| Scenario | Violation |
|---|---|
| Verifier is a component of the InnerLight runtime | Shared authority root |
| Verifier uses InnerLight's internal validation roles (QA Tester, RTK, Architect, Engineer) | Internal role reuse |
| Verifier must query InnerLight runtime state to evaluate a proof | Runtime dependency |
| Verifier's evaluation rules defined exclusively by InnerLight canonical governance | Authority root overlap |
| InnerLight team can unilaterally change verifier's evaluation criteria | No independent governance |

### Does Not Violate Independence

- Verifier uses the same `governance_version` contracts (contracts are the shared interface; authority is separate)
- Verifier is built using open-source tools also used by InnerLight (tool sharing ≠ authority sharing)
- Verifier has read access to canonical governance documents as published artifacts

---

## Validation Artifact

Before any external verifier is used, a `verifier_independence_declaration` must be produced:

```
verifier_independence_declaration:
  verifier_id:              string
  verifier_authority_root:  string
  commit_path_authority:    "InnerLight canonical governance layer"
  roots_are_distinct:       bool      # must be true
  role_overlap:             bool      # must be false
  runtime_dependency:       bool      # must be false
  governance_independence:  bool      # must be true
  validated_by:             string    # not InnerLight runtime
  validated_at:             ISO8601
```

A declaration with `roots_are_distinct: false`, `role_overlap: true`, `runtime_dependency: true`, or `governance_independence: false` means the verifier is not independent and must not be used.

---

## Failure Modes

- `SHARED_AUTHORITY_ROOT` — verifier's authority derives from InnerLight's canonical governance layer
- `INTERNAL_ROLE_REUSE` — verifier uses InnerLight's internal validation roles
- `VERIFICATION_DEPENDS_ON_INTERNAL_STATE` — verifier cannot complete evaluation without querying InnerLight runtime
- `VERIFICATION_NOT_INDEPENDENTLY_GOVERNED` — InnerLight team can unilaterally change verifier's criteria

---

## Ownership

Architecture defines the `verifier_independence_declaration` structure (this document). Engineering produces and stores a declaration for each verifier before production use. QA confirms all failure modes are triggerable and that independence validation rejects non-independent verifiers.
