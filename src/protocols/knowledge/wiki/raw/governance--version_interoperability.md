# Version Interoperability
# WQ-160 — Cross-version consistency for mixed-version adjudication

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  canonical/governance/admissibility_schema.md (WQ-146)
Status: canonical design record — do not modify without a new WQ item

---

## Governing Rule

> **A decision produced under schema version N must be reproducible under schema version N+1
> with explicit, machine-readable diff output showing any divergence. Mixed-version nodes
> must negotiate a common evaluation schema before adjudication. If negotiation fails,
> the system fails closed — it does not degrade to unversioned evaluation.**

This document defines the structural contracts for version interoperability across nodes
running different schema versions. It covers schema negotiation, compatibility classification,
cross-version replay, version binding, and failure modes.

---

## Section 1 — Version Binding Rules

Every decision packet must declare the schema version under which it was evaluated. Version
binding is not optional metadata — it is a structural requirement for replay, audit, and
cross-node consistency.

### 1.1 Required Fields

```
version_binding:
  schema_version:        string        # semver identifier of the evaluation schema used
  schema_hash:           string        # content hash of the schema definition at this version
  hash_algorithm:        string        # algorithm used (e.g., SHA-256)
  bound_at:              ISO8601       # timestamp when version was bound to this decision
  node_id:               string        # identifier of the node that performed evaluation
```

All fields are required. A decision packet missing any `version_binding` field is inadmissible.

### 1.2 Binding Invariant

Version binding occurs once, at evaluation time. It is immutable after binding. A decision
packet must not be re-bound to a different schema version after evaluation. Re-binding is
a version integrity violation.

### 1.3 Schema Hash Rule

`schema_hash` is computed over the canonical schema definition — not over derived artifacts,
runtime representations, or configuration. Two nodes running the same schema version must
produce identical `schema_hash` values. A mismatch in `schema_hash` for the same
`schema_version` string indicates schema corruption and must be treated as
`VERSION_INTEGRITY_FAILURE`.

---

## Section 2 — Schema Negotiation

When two nodes running different schema versions must co-evaluate a decision, they must
negotiate a common evaluation schema before adjudication begins.

### 2.1 Negotiation Protocol

1. Each node advertises its `schema_version` and `schema_hash`.
2. The receiving node compares the advertised version against its own.
3. If versions are identical and hashes match → proceed with shared version. No negotiation needed.
4. If versions differ → consult the compatibility matrix (§3).
   - If compatible → the **lower** version is the common evaluation schema. The node running
     the higher version downgrades its evaluation to the lower version's schema.
   - If incompatible → negotiation fails. See §6 (Failure Modes).
5. If versions are identical but hashes differ → reject with `VERSION_INTEGRITY_FAILURE`.

### 2.2 Downgrade Evaluation Rule

A node running schema version M (where M > N) that agrees to evaluate under version N must:

- Use the version N schema definition exactly as published
- Not apply version M extensions, fields, or rules during evaluation
- Bind the resulting decision to version N (not version M)

Partial downgrade — applying some but not all version N constraints — is a negotiation
violation and produces an inadmissible result.

### 2.3 Negotiation Record

Every negotiated evaluation must produce a negotiation record:

```
negotiation_record:
  initiator_node:        string        # node that initiated the adjudication
  initiator_version:     string        # schema version of the initiator
  responder_node:        string        # node that received the adjudication request
  responder_version:     string        # schema version of the responder
  negotiated_version:    string        # the agreed-upon common schema version
  negotiated_at:         ISO8601       # timestamp of agreement
  downgrade_node:        string | null # node that downgraded (null if versions matched)
```

The negotiation record must be attached to the decision packet. A cross-version decision
without a negotiation record is inadmissible.

---

## Section 3 — Compatibility Matrix

The compatibility matrix classifies schema changes as compatible or incompatible. It
determines whether two versions can co-evaluate.

### 3.1 Compatible Changes

A schema change from version N to version N+1 is compatible if and only if:

- **Field addition:** New fields are added with explicit defaults. Evaluation under version N
  ignores the new fields. Evaluation under version N+1 with version N inputs uses the defaults.
- **Constraint relaxation:** A constraint in version N+1 accepts a strict superset of what
  version N accepts. Evaluation under version N remains valid under version N+1.
- **Documentation-only change:** No structural, field, or constraint changes.

### 3.2 Incompatible Changes

A schema change is incompatible if any of the following hold:

- **Field removal:** A field present in version N is absent in version N+1.
- **Field retype:** A field's type changes between versions.
- **Constraint tightening:** Version N+1 rejects inputs that version N accepted.
- **Semantic redefinition:** A field's meaning changes even if its name and type are preserved.
- **Evaluation function change:** The admissibility function produces different outputs for
  identical inputs between versions.

### 3.3 Matrix Structure

The compatibility matrix is a versioned artifact maintained alongside schema definitions:

```
compatibility_matrix:
  entries:
    - version_pair:      [string, string]   # [older_version, newer_version]
      compatible:        bool               # true if co-evaluation is permitted
      change_class:      string[]           # list of change classifications applied
                                            # e.g., ["field_addition", "constraint_relaxation"]
      breaking_fields:   string[] | null    # fields involved in incompatible changes (if any)
      migration_path:    string | null      # reference to migration contract (if exists)
      recorded_at:       ISO8601            # timestamp of matrix entry creation
```

Every schema version bump must produce a new compatibility matrix entry. A version pair
without a matrix entry is treated as incompatible by default.

### 3.4 Transitivity

Compatibility is not transitive. Version A compatible with B, and B compatible with C,
does not imply A is compatible with C. Each pair must have an explicit matrix entry.

---

## Section 4 — Cross-Version Replay Contract

A decision made under schema version N must be replayable under schema version N+1. Replay
is the mechanism for verifying that version changes do not silently alter decision outcomes.

### 4.1 Replay Definition

Replay means: given a decision packet bound to version N, re-evaluate the same inputs under
version N+1's schema and produce a replay result.

### 4.2 Replay Result Structure

```
replay_result:
  original_decision:
    decision_id:         string            # identifier of the original decision
    schema_version:      string            # version N
    outcome:             string            # the original decision outcome
  replay_evaluation:
    schema_version:      string            # version N+1
    outcome:             string            # the replayed decision outcome
    evaluated_at:        ISO8601           # timestamp of replay evaluation
  divergence:
    diverged:            bool              # true if outcomes differ
    diff:                DivergenceDiff[]  # list of field-level differences (empty if no divergence)
  replay_integrity:
    inputs_hash:         string            # hash of inputs used in replay
    inputs_match:        bool              # true if replay inputs match original inputs exactly
```

### 4.3 Divergence Diff Structure

```
DivergenceDiff:
  field:                 string            # the field or evaluation step that diverged
  version_n_value:       any               # value or result under version N
  version_n1_value:      any               # value or result under version N+1
  change_class:          string            # classification of the divergence
                                           # e.g., "new_field_default", "constraint_change",
                                           # "semantic_shift"
```

### 4.4 Replay Rules

1. Replay must use the exact inputs from the original decision. Input substitution invalidates
   the replay.
2. `inputs_match` must be verified before the replay outcome is compared. If inputs cannot
   be reconstructed → replay is `REPLAY_INPUT_UNAVAILABLE` and the result is inconclusive.
3. If `diverged == true` and the change is classified as incompatible (§3.2), the version
   transition has broken replay validity. This must be surfaced as `REPLAY_DIVERGENCE_DETECTED`.
4. If `diverged == true` but the change is classified as compatible (§3.1), the divergence
   must be in new-field defaults only. Any other divergence in a compatible transition is a
   compatibility matrix error.
5. Replay must be deterministic. Given the same original decision and the same version N+1
   schema, replay must always produce the same result.

### 4.5 Replay Validity Window

Replay is required for the immediately adjacent version pair (N → N+1). Replay across
non-adjacent versions (N → N+2) is permitted but not required. Non-adjacent replay must
chain through each intermediate version and report cumulative divergence.

---

## Section 5 — Mixed-Version Decision Consistency

The goal of this contract is that mixed-version nodes produce the same decisions. This
section defines what "same decision" means and the conditions under which it holds.

### 5.1 Decision Equivalence

Two decisions are equivalent if and only if:

- They evaluate the same inputs
- They produce the same outcome (admissible / inadmissible / unresolved)
- Any divergence is limited to fields introduced in the newer version with default values

### 5.2 Consistency Guarantee

Mixed-version consistency is guaranteed when:

1. The versions are compatible per the compatibility matrix (§3)
2. Negotiation selects the common schema version (§2)
3. Both nodes evaluate under the negotiated version exactly
4. Version binding records the negotiated version (§1)

### 5.3 Consistency Is Not Guaranteed When

- Versions are incompatible (negotiation fails, no co-evaluation occurs)
- A node applies its native version instead of the negotiated version
- The compatibility matrix entry is missing (treated as incompatible)

---

## Section 6 — Failure Modes

### 6.1 Negotiation Failure — Incompatible Versions

**Trigger:** Two nodes attempt co-evaluation but their versions are incompatible per §3.

**Behavior:** Fail closed. No co-evaluation occurs. No decision is produced. The adjudication
request is rejected with `VERSION_INCOMPATIBLE`.

**Not permitted:** Degraded evaluation, partial schema application, unversioned fallback,
or silent version coercion.

### 6.2 Version Integrity Failure

**Trigger:** Two nodes report the same `schema_version` but different `schema_hash` values.

**Behavior:** Fail closed with `VERSION_INTEGRITY_FAILURE`. The node pair must not co-evaluate
until the hash discrepancy is resolved. This indicates schema corruption or unauthorized
schema modification.

### 6.3 Missing Version Binding

**Trigger:** A decision packet arrives without a `version_binding` block or with incomplete
binding fields.

**Behavior:** The packet is inadmissible. It must not be evaluated, replayed, or forwarded.
Rejection reason: `VERSION_BINDING_ABSENT`.

### 6.4 Replay Divergence

**Trigger:** Replay under version N+1 produces a different outcome than the original
decision under version N, and the change class is incompatible.

**Behavior:** Surface `REPLAY_DIVERGENCE_DETECTED`. The version transition is flagged as
breaking. The compatibility matrix must be corrected to reflect incompatibility for this
version pair. Decisions under version N remain valid under version N — they are not
retroactively invalidated.

### 6.5 Shard-Local Correctness Fallback

**Trigger:** Any failure in §6.1–§6.4 that prevents cross-version co-evaluation.

**Behavior:** Each node falls back to shard-local correctness — it evaluates using its own
schema version independently, binds decisions to its own version, and does not claim
cross-version consistency. Shard-local decisions are valid within the node's version scope
but are not portable across version boundaries until interoperability is restored.

---

## Section 7 — Verification Requirements

This contract is testable if and only if:

1. A decision packet with complete `version_binding` is accepted; one with missing fields
   is rejected with `VERSION_BINDING_ABSENT`.
2. Two nodes on the same version with matching hashes co-evaluate without negotiation.
3. Two nodes on compatible versions negotiate to the lower version and produce equivalent
   decisions.
4. Two nodes on incompatible versions fail closed with `VERSION_INCOMPATIBLE` — no decision
   is produced.
5. Same version with mismatched hashes fails with `VERSION_INTEGRITY_FAILURE`.
6. A decision under version N replayed under version N+1 produces a `replay_result` with
   explicit `divergence` diff (empty if no divergence).
7. A replay divergence on an incompatible change produces `REPLAY_DIVERGENCE_DETECTED`.
8. On negotiation failure, each node falls back to shard-local correctness and does not
   claim cross-version validity.

---

## Constraints

- Version binding is mandatory on every decision packet — no exceptions.
- Negotiation must complete before evaluation begins — never concurrent.
- Compatibility matrix entries are required for every version pair — missing entries default to incompatible.
- Replay must use original inputs exactly — input substitution invalidates the replay.
- Failure mode is always fail closed — never degrade to unversioned evaluation.
- If violated → shard-local correctness; cross-version consistency is not claimed.

---

## Authority

This document is the canonical definition for WQ-160.
It governs cross-version schema negotiation, compatibility classification, replay, and
version binding for all nodes participating in mixed-version adjudication.
Engineering must implement version binding per §1, negotiation per §2, and replay per §4.
QA must validate mixed-version consistency per §7.
This document is required by any node that participates in cross-version evaluation.
