---
authority: derived
source: raw/governance--external_origin_grounding_invariant.md
last_updated: 2026-04-05
---

# External-Origin Grounding Invariant (WQ-129)

Admissibility cannot be satisfied by internally derived or system-generated state alone. Every admissibility proof must contain at least one dependency path terminating in a verified `external_origin` source. A fully self-contained proof graph — where all paths terminate in `internal_derived` or unverifiable `mixed_origin` — fails admissibility unconditionally.

Source: `raw/governance--external_origin_grounding_invariant.md`

---

## Source Origin Classification

There are exactly three valid origin classes. No class may be inferred or defaulted.

**`external_origin`** — source originated outside the runtime, entered through an external boundary (user input, external API, external event). The only class that can satisfy the grounding requirement.

**`internal_derived`** — generated, computed, or transformed by the InnerLight runtime (summaries, handoff packets, computed signals). Cannot satisfy external grounding.

**`mixed_origin`** — combines external and internal components. Does not automatically satisfy grounding. The external component must be explicitly identified and independently verifiable; otherwise treated as `internal_derived`.

---

## External Grounding Requirement

A proof is externally grounded if and only if at least one dependency path terminates in a source with `origin_class: external_origin` that is independently verifiable. This applies to candidate_state proofs, work_queue_item admissibility fields, derived_decision_artifact provenance chains, and cross-system proofs (WQ-132).

**Termination at `external_origin` is what matters.** Intermediate nodes in the path may be `internal_derived` or `mixed_origin`.

### What does not satisfy grounding

- All sources `internal_derived` (self-grounded)
- All `mixed_origin` with unverifiable external component
- Chain terminates in a derived summary of an external source (summary is `internal_derived`)
- External source referenced but not independently verifiable
- External grounding claimed but not encoded in provenance chain (implicit grounding is not grounding)

---

## Self-Contained Proof Graphs

A proof graph where all paths terminate in `internal_derived` or unverifiable `mixed_origin` is a self-contained proof graph. It fails admissibility with `SELF_GROUNDED_PROOF_GRAPH`. This cannot be corrected by adding more internal sources, increasing chain depth, or claiming internal sources were "originally derived from" something external.

---

## Origin Propagation

Derived artifacts inherit origin class by the most restrictive rule in their source set:

| Source composition | Derived artifact `origin_class` |
|---|---|
| All `external_origin` | `external_origin` |
| Mix of `external_origin` + `internal_derived` | `mixed_origin` |
| All `internal_derived` | `internal_derived` |
| Any `mixed_origin` + no `external_origin` | `mixed_origin` |

Derived artifacts may not claim a stronger origin than their sources warrant. Claiming `external_origin` when sources are `internal_derived` is an origin escalation violation (`DERIVED_AUTHORITY_ESCALATION`).

---

## Canonical Provenance Chain Structure

```
provenance_chain:
  - node_id:         string
    source_id:       string
    origin_class:    "external_origin" | "internal_derived" | "mixed_origin"
    produced_at:     ISO8601
    derived_from:    string[]
    external_entry:  string | null   # required for external_origin; null otherwise
    verifiable:      bool
    notes:           string | null

external_grounding_satisfied: bool   # computed from chain, not manually set
external_grounding_terminus:  string | null
```

`external_entry` must be populated for every `external_origin` node. A node claiming `external_origin` without `external_entry` is treated as `internal_derived`.

---

## Failure Modes

- `SELF_GROUNDED_PROOF_GRAPH` — no external_origin terminus in any path
- `RECURSIVE_GROUNDING` — proof graph where all nodes are derived artifacts with no actual external terminus
- `AUTHORITY_SELF_REFERENCE` — system's own execution history or internal state claimed as external_origin
- `DERIVED_AUTHORITY_ESCALATION` — derived artifact carries stronger origin_class than sources warrant

---

## Status and Ownership

Engineering implements origin validation in the admissibility evaluator (WQ-130). QA validates the external grounding invariant across all system layers (WQ-131). This invariant is required by `cross_system_admissibility_contract.md` (WQ-132).
