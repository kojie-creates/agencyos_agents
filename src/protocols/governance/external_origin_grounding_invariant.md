# External-Origin Grounding Invariant
# WQ-129 — Enforce external-origin grounding requirement for admissibility

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/pre_existence_admissibility_invariant.md (WQ-122)
  canonical/governance/admissibility_invariant_extended.md (WQ-111)
  canonical/governance/formation_admissibility_contract.md (WQ-116)
Relates to:
  canonical/governance/cross_system_admissibility_contract.md (WQ-132)
  runtime/admissibility/admissibility_closure.py (WQ-070)

---

## Governing Invariant

> **Admissibility cannot be satisfied by internally derived or system-generated state alone.
> Every admissibility proof must contain at least one dependency path that terminates in an
> external_origin source. A proof graph that is fully self-contained — where all dependencies
> are internal_derived or mixed_origin without an external_origin terminus — is inadmissible
> by definition. This is not a runtime check that can be bypassed. It is a structural
> precondition for admissibility.**

This extends `pre_existence_admissibility_invariant.md` (WQ-122), which establishes that
inadmissible state is unrepresentable. WQ-129 adds a necessary condition: state constructed
from internally closed provenance chains satisfies no admissibility requirement, regardless
of whether it passes structural field checks.

---

## 1. Source Origin Classification

Every source referenced in a provenance chain must carry an explicit `origin_class` field.
There are exactly three valid classes. No class may be inferred or defaulted.

### 1.1 `external_origin`

A source that:
- originated outside the InnerLight runtime system
- was not generated, derived, computed, or transformed by the system
- entered the system from an external boundary (user input, external data, external event)
- carries a verifiable external entry point that can be confirmed independently

Examples: user-provided input, external API response, external file loaded at session boundary,
external event received through a transport layer.

**External-origin sources are the only sources that can satisfy the external grounding
requirement. Their presence must be traceable and non-implicit.**

### 1.2 `internal_derived`

A source that:
- was generated, computed, transformed, or derived by the InnerLight runtime
- is a product of system processing (summaries, handoff packets, derived artifacts, computed signals)
- cannot be traced to an external boundary without passing through at least one system-produced
  transformation step

Examples: derived summaries, handoff packets, computed scores, system-generated work items,
internally produced knowledge entries.

**Internal-derived sources may participate in provenance chains but cannot satisfy the
external grounding requirement. A chain composed entirely of internal_derived sources
is self-grounded and inadmissible.**

### 1.3 `mixed_origin`

A source that:
- combines external and internal components in a single artifact
- has components traceable to external_origin but has been transformed by the system
- cannot be cleanly classified as purely external or purely internal

Rules for mixed_origin:
- A mixed_origin source does not automatically satisfy the external grounding requirement.
- The external component within a mixed_origin source must be explicitly identified and
  independently verifiable to count as external grounding.
- If the external component cannot be isolated and verified, the source is treated as
  internal_derived for admissibility purposes.
- A chain that terminates only in mixed_origin sources where the external component is
  unverifiable is treated as self-grounded.

---

## 2. External Grounding Requirement

### 2.1 The Requirement

An admissibility proof is externally grounded if and only if:

> **At least one dependency path in the proof graph terminates in a source with
> `origin_class: external_origin` that is independently verifiable.**

This requirement applies to:
- `candidate_state` admissibility proofs
- `work_queue_item` admissibility basis fields
- `derived_decision_artifact` provenance chains when used as formation inputs
- cross-system admissibility proofs (WQ-132)

### 2.2 Dependency Path Termination

A dependency path terminates at its earliest source — the source with no further dependencies
in the proof graph. Termination at `external_origin` means the earliest resolvable source in
the path carries `origin_class: external_origin`.

Intermediate nodes in the path may be `internal_derived` or `mixed_origin`. What matters is
the terminus.

### 2.3 What Does Not Satisfy Grounding

The following do not satisfy the external grounding requirement:

| Scenario | Why Insufficient |
|---|---|
| All sources `internal_derived` | Self-grounded — no external terminus |
| All sources `mixed_origin` with unverifiable external component | External component cannot be confirmed |
| Chain terminates in a derived summary of an external source | The summary is internal_derived; the external source must be directly referenced |
| External source referenced but not independently verifiable | Verifiability is required, not just classification |
| External grounding claimed but not encoded in provenance chain | Implicit grounding is not grounding |

---

## 3. Admissibility Failure: Self-Contained Proof Graphs

### 3.1 Definition

A self-contained proof graph is a provenance structure in which:
- all dependency paths terminate in `internal_derived` sources, OR
- all dependency paths terminate in `mixed_origin` sources where external components are
  not independently verifiable

### 3.2 Failure Condition

A self-contained proof graph must fail admissibility evaluation with the failure mode:

`SELF_GROUNDED_PROOF_GRAPH`

This failure is non-negotiable. A self-contained proof graph cannot be corrected by:
- adding more internal sources
- increasing the depth of the provenance chain
- claiming that an internal source was "originally derived from" something external
- adding a mixed_origin classification without isolating the external component

### 3.3 No Implicit Grounding

External grounding must be encoded explicitly in the provenance chain. The following
are not acceptable substitutes:

- Asserting that the system was initialized with external data (without tracing to it)
- Assuming that all user-facing operations have external grounding (without verifying it)
- Inferring external grounding from the nature of the content
- Relying on shared assumptions between system components about external input

---

## 4. Origin Propagation Through Derived Artifacts

### 4.1 Propagation Rule

When a derived artifact is produced from sources, its `origin_class` is determined by the
most restrictive origin in its source set:

| Source composition | Derived artifact origin_class |
|---|---|
| All sources `external_origin` | `external_origin` |
| Mix of `external_origin` and `internal_derived` | `mixed_origin` |
| All sources `internal_derived` | `internal_derived` |
| Any source `mixed_origin` + no `external_origin` | `mixed_origin` |

### 4.2 Preservation Requirement

Derived artifacts used as formation inputs must carry the `origin_class` of their source
composition — they may not claim a stronger origin than their sources warrant.

A derived artifact claiming `external_origin` when its sources are `internal_derived` is an
origin escalation violation (see §5.3).

### 4.3 Chain Integrity

Provenance chains must preserve origin classification at every step. Origin class must be
explicitly carried at each node in the chain — it may not be inferred from the terminal node
or from the content of the artifact.

---

## 5. Failure Modes

### 5.1 Recursive Grounding

**Definition:** A proof graph where a source that is itself a derived artifact claims external
grounding by referencing another derived artifact that references yet another derived artifact —
with no actual external_origin terminus at any point.

**Detection:** Walk the full provenance chain. If no node carries `origin_class: external_origin`
that is independently verifiable, the chain is recursively self-grounded.

**Failure mode:** `RECURSIVE_GROUNDING`

**Prevention:** Origin classification must be verified at chain construction time, not at
evaluation time. Constructing a provenance chain without resolving to an external terminus
must fail construction.

### 5.2 Authority Self-Reference

**Definition:** A system component asserts that its own outputs are externally grounded because
they were generated by the system (treating system authority as external grounding).

**Detection:** Any source where the external_origin claim is the system's own execution history,
internal state, or self-generated audit records.

**Failure mode:** `AUTHORITY_SELF_REFERENCE`

**Prevention:** The InnerLight runtime and all its components are `internal_derived` by
definition. System execution, internal state, and self-generated outputs are never
`external_origin` regardless of how they are classified.

### 5.3 Derived Authority Escalation

**Definition:** A derived artifact carries an `origin_class` stronger than its source
composition warrants — e.g., a derived artifact assembled from `internal_derived` sources
that claims `origin_class: external_origin`.

**Detection:** At derivation time, the `origin_class` of each source must be checked against
the propagation rule (§4.1). A mismatch is an escalation.

**Failure mode:** `DERIVED_AUTHORITY_ESCALATION`

**Prevention:** Origin class for derived artifacts must be computed from source composition
at construction time. It must not be set by the producing layer without reading source origins.

---

## 6. Canonical Provenance Chain Representation with Origin Tracking

Every provenance chain used in an admissibility proof must be encoded in the following structure.
This is the canonical representation. Partial or abbreviated representations are not admitted.

```
provenance_chain:
  - node_id:         string        # unique identifier for this chain node
    source_id:       string        # identifier of the source artifact or input
    origin_class:    string        # "external_origin" | "internal_derived" | "mixed_origin"
    produced_at:     ISO8601       # timestamp of this node's production
    derived_from:    string[]      # source_ids this node was derived from (empty for terminal nodes)
    external_entry:  string | null # for external_origin: the entry point identifier (required)
                                   # for internal_derived or mixed_origin: null
    verifiable:      bool          # whether this node's origin claim can be independently verified
    notes:           string | null # optional — for mixed_origin, describes which component is external

external_grounding_satisfied: bool  # true iff at least one path terminates in external_origin
                                    # with verifiable: true
external_grounding_terminus:  string | null  # node_id of the external_origin terminus (if satisfied)
```

Rules:
- `external_entry` must be populated for every node with `origin_class: external_origin`.
  A node claiming external_origin without an `external_entry` identifier is treated as
  `internal_derived`.
- `verifiable: true` requires that `external_entry` is present and the entry point can be
  confirmed without relying on shared assumptions between system components.
- `external_grounding_satisfied` must be computed from the chain — it must not be set
  manually without verification.

---

## 7. Testability Requirements

This invariant is testable if and only if:

1. Every admissibility evaluator checks `external_grounding_satisfied` before passing
   a proof as admissible.
2. Self-contained proof graphs produce `SELF_GROUNDED_PROOF_GRAPH` failures deterministically.
3. Provenance chain construction gates enforce origin_class at each node at construction time.
4. Tests can construct fully internal dependency graphs and confirm admissibility failure.
5. Tests can construct mixed-origin graphs with unverifiable external components and confirm
   admissibility failure.
6. Tests can confirm that chains with a verified external_origin terminus pass the grounding check.
7. Failure modes for recursive grounding, authority self-reference, and derived authority
   escalation are each triggerable and distinguishable.

Test scope (owned by QA in WQ-131):
- Fully internal proof graph → must fail with `SELF_GROUNDED_PROOF_GRAPH`
- Mixed-origin proof graph, external component unverifiable → must fail
- Derived-only artifact chain, no external terminus → must fail
- Valid chain with verified external_origin terminus → must pass grounding check
- Recursive grounding scenario → must fail with `RECURSIVE_GROUNDING`
- Authority self-reference scenario → must fail with `AUTHORITY_SELF_REFERENCE`
- Derived authority escalation scenario → must fail with `DERIVED_AUTHORITY_ESCALATION`

---

## Constraints

- Do not allow implicit or inferred external grounding.
- Do not allow internal state to satisfy the external grounding requirement recursively.
- Do not allow a mixed_origin classification to substitute for an identified and verifiable
  external component.
- Origin classification must be explicit, structural, and carried in the provenance chain —
  never inferred from content or context.
- If violated → the system can self-certify invalid state as admissible, making governance
  self-referential and unverifiable.

---

## Authority

This document is the canonical definition for WQ-129.
It extends `pre_existence_admissibility_invariant.md` (WQ-122) by adding external grounding
as a required condition for admissibility.
Engineering must implement origin validation in the admissibility evaluator (WQ-130).
QA must validate the external grounding invariant across all system layers (WQ-131).
This document is required by `cross_system_admissibility_contract.md` (WQ-132) as the
provenance chain representation used in portable admissibility proofs.
