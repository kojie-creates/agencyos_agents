# Outcome Boundary

Status: Canonical
Owner: InnerLight OS
Purpose: Define the governance boundary that governs output release and external impact, distinct from the Execution Boundary that governs admissible state transitions.

---

## 1. Name

Outcome Boundary

---

## 2. Scope

This document governs the release gate between admissible execution and external delivery.

It does not govern:
- execution admissibility (that is the Execution Boundary's authority per commit_bound_contract_v0_2.md)
- delivery mechanics (that is artifact_handoff's authority per artifact_lifecycle.md)
- implementation correctness (that is QA Tester's authority per validation_layer_rules.md)

---

## 3. Governing Invariant

No output produced by admissible execution may be released to the user or external system without passing outcome validation.

Admissible execution is necessary but not sufficient for release.

---

## 4. Position in Lifecycle

The Outcome Boundary sits post-execution, pre-release.

In artifact lifecycle terms:

```
staged → rendered → packaged → outcome_validated → handed_off → user_visible
```

`outcome_validated` is a new lifecycle state inserted between `packaged` and `handed_off`.

In commit-bound terms: the Outcome Boundary governs what happens after a state reaches `committed_state` and produces output, but before that output crosses the delivery boundary to the user.

---

## 5. Relationship to Execution Boundary

The Execution Boundary and the Outcome Boundary are structurally separate governance layers.

| Property | Execution Boundary | Outcome Boundary |
|---|---|---|
| Governs | Whether a state transition may execute | Whether an executed output may be released |
| Position | Pre-execution | Post-execution, pre-release |
| Invariant | Only admissible states may commit | Only validated outputs may release |
| Failure mode | Inadmissible execution (blocked, non-executable) | Valid execution / invalid release |
| Authority source | commit_bound_contract_v0_2.md | This document |

The Execution Boundary is not weakened, modified, or redefined by this document.

---

## 6. Relationship to artifact_handoff

`artifact_handoff` is a delivery mechanism concern: can the delivery bundle be placed at the host-accessible path.

Outcome validation is a release authority concern: should the output be released.

These are distinct. An output may be technically deliverable (`artifact_handoff` would succeed) but not release-eligible (outcome validation fails). Outcome validation sits upstream of `artifact_handoff` — an output that fails outcome validation never reaches artifact_handoff.

`artifact_handoff` remains unchanged. It is not a subset of outcome governance. It is a downstream delivery step that executes only after outcome validation passes.

---

## 7. New Failure Mode

**`valid_execution_invalid_release`** — execution passed all admissibility conditions, output was produced correctly, but the output does not meet release conditions.

This failure mode is structurally distinct from:
- execution failure (inadmissible state transition)
- delivery failure (artifact_handoff cannot place the file)
- correctness failure (QA Tester found implementation drift)
- truth failure (claims not supported by evidence)

---

## 8. New Lifecycle State: outcome_validated

**Definition:** The packaged output has passed outcome validation and is cleared for delivery.

**Observable trigger:** Runtime Truth Keeper has validated the output against release conditions and issued a release clearance.

**Evidence fields:**
- Outcome validation verdict: `release_cleared` or `release_blocked`
- Validation timestamp
- Verifier role: Runtime Truth Keeper

**Prior state:** `packaged`
**Next state:** `handed_off`

**Blocked stage when failed:** `outcome_validation`

---

## 9. New blocked_stage: outcome_validation

When outcome validation fails, the artifact lifecycle halts with:

- `blocked_stage: outcome_validation`
- `reason: <specific release condition that failed>`

This blocked_stage must be recognized by:
- delta packet system (host_router.py)
- friction mapping
- /debug surface

---

## 10. Ownership

Outcome validation is owned by the Runtime Truth Keeper.

This extends RTK's boundary from "claims about execution are truthful" to "outputs are release-eligible."

RTK gains a new handoff path:
- `handoff_out_on_release_blocked` — output fails outcome validation, returned to the owning role with explicit release condition failure

---

## 11. Truthfulness Constraint

The Outcome Boundary validates release conditions that the system can observe and verify. It does not claim to prevent all possible negative external outcomes.

The invariant is: "no release without outcome validation." The invariant is not: "outcome validation guarantees safe external outcomes."

---

## 12. Authority

- `canonical/governance/outcome_boundary.md` — this document (release gate definition)
- `canonical/schemas/commit_bound_contract_v0_2.md` — Execution Boundary (admissibility gate, unmodified)
- `canonical/schemas/artifact_lifecycle.md` — artifact lifecycle states (to be updated with `outcome_validated`)
- `canonical/governance/validation_layer_rules.md` — validation layer roles including RTK
