# Formation-Time Admissibility Contract
# WQ-116 — Define formation-time admissibility contract for influence-bearing state

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational invariant)
  canonical/governance/candidate_formation_admissibility.md (WQ-112 — candidate formation inputs)
  canonical/governance/persistence_layer_governance.md (WQ-113 — memory and derived artifacts)
  canonical/governance/queue_admissibility_contract.md (WQ-114 — queue admission)
  canonical/governance/source_resolution_contract.md (WQ-115 — source resolution)
  canonical/schemas/commit_bound_contract_v0_2.md (execution boundary — not weakened)

---

## Purpose

Define the unified formation-time admissibility contract governing all influence-bearing state
in the InnerLight runtime. This contract establishes that the structural impossibility of
illegal state — not downstream rejection — is the primary governance mechanism.

Any influence-bearing state that lacks required admissibility structure must be unconstructable.
Construction failure is not deferred to validation, routing, or execution admission.

This document does not replace WQ-111 through WQ-115. It sits above them as the unified
formation-time authority, establishing the shared contract from which per-class rules derive.

---

## Governing Rule

> **No influence-bearing state may be constructed unless it carries the minimum required
> admissibility structure at the moment of construction. Missing admissibility structure is
> a construction failure. Construction failures are unconstructable states — not deferred
> validation targets.**

---

## 1. Influence-Bearing State Classes (Enumerated)

The following state classes are influence-bearing. Each can shape candidate formation,
routing, scoring, or execution. All are governed by this contract.

| State Class | Description | Per-Class Contract |
|---|---|---|
| `candidate_state` | Formed proposals entering the execution boundary | WQ-112 + WQ-116 §3.1 |
| `memory_event` | Events written to canonical_memory (Tier 1 / Tier 3) or Tier 4 persistent context | WQ-113 + WQ-116 §3.2 |
| `work_queue_item` | Queue entries with `status: open` — determine which work executes | WQ-114 + WQ-116 §3.3 |
| `derived_decision_artifact` | Handoff packets, summaries, wiki entries used as formation inputs | WQ-113 §3 + WQ-116 §3.4 |
| `knowledge_state` | Knowledge layer entries used in candidate reasoning or construction | WQ-113 §2 + WQ-116 §3.4 |

The following state classes are **non-influential by structural invariant** and are excluded
from this contract's construction requirements:

| State Class | Non-Influential Mechanism |
|---|---|
| `audit_trace_state` | `non_influential: true` literal — must never drive behavior |
| `signal_state` | Informational only — must not imply commit eligibility |
| `debug_state` | Read-only observability — must not re-enter execution pipeline |
| `exploratory_reasoning_artifact` | Explicitly non-authoritative, not connected to candidate formation |

No state class may be left implicit. Any state that can reach candidate construction,
queue selection, or execution preparation is influence-bearing and governed by this contract.

---

## 2. Constructability Categories

All influence-bearing state must fall into exactly one of three constructability categories.
There is no spectrum. No state may exist in an indeterminate category.

### Category 1 — Constructable-Authoritative

State that:
- carries all required admissibility fields (see §3 per class)
- has source grounding traceable to a canonical artifact
- has explicit authority classification: `canonical` or `derived` with intact provenance chain
- satisfies freshness requirements against the current canonical state
- has not been revoked or superseded

Constructable-authoritative state may participate in candidate formation and execution.

### Category 2 — Constructable-Non-Authoritative

State that:
- carries an explicit `authority_class: "non-authoritative"` field
- carries a `reason` field stating why it cannot be verified
- carries a `usage_constraint: "context-only"` field
- is structurally prevented from determining any field of a candidate state
- is not admitted to queue `open` state
- is not used as a formation input for any influence-bearing state

Constructable-non-authoritative state may exist in the system as context. It may not
influence execution. Its non-authoritative status must be set at construction time by the
producing layer — not inferred at read time by the consuming layer.

### Category 3 — Unconstructable

State that:
- is missing any required admissibility field
- has no source grounding or has broken provenance
- has no authority classification
- is neither admissible nor explicitly marked non-authoritative

Unconstructable state must not be instantiated. If construction is attempted, the producing
layer must return a typed construction failure (see §4). No partial construction. No silent
auto-fill of missing fields. No deferral to downstream validation.

---

## 3. Minimum Required Admissibility Fields (Per State Class)

### 3.1 candidate_state

Required at construction time:

```
candidate_admissibility:
  provenance:
    source_id:          string        # identifier of producing artifact or turn
    authority_class:    string        # "canonical" | "derived" | "non-authoritative"
    produced_at:        ISO8601
    canonical_state_at: string        # canonical state identifier at production time
    provenance_chain:   list[dict]    # required for "derived"; empty for "canonical"
                                      # each entry: { source_id: string, authority_class: string }
                                      # terminal entry authority_class must be "canonical" or "source"
  authority_context:    string        # authority binding (per authority_context_contract.md)
  source_artifacts:     string[]      # list of artifact IDs grounding this candidate
  freshness_marker:     string        # canonical state identifier at formation time
  admissibility_class:  string        # "constructable-authoritative" | "constructable-non-authoritative"
```

A candidate missing any of these fields is unconstructable. Construction must fail before
any downstream evaluation, routing, or execution admission occurs.

Non-authoritative candidates must carry `usage_constraint: "context-only"` and may not
cross the execution boundary.

### 3.2 memory_event

Required at construction time for any event entering Tier 1 (session store) or Tier 3
(persistent JSONL) or Tier 4 (persistent context):

```
memory_admissibility_marker:
  admissible:           bool          # true if produced on an admissible turn
  source_turn_id:       string        # identifier of the producing turn
  admitted_at:          ISO8601       # timestamp of admissibility determination
  authority_class:      string        # "canonical" | "derived" | "non-authoritative"
```

A memory event missing this marker that is routed to an influential tier is unconstructable
as an influential event. It must not enter Tier 1, Tier 3, or Tier 4. It may be written to
`audit_trace.jsonl` as a non-influential audit record only.

### 3.3 work_queue_item

Required at construction time for any item to hold `status: open`:

```
queue_item_admissibility:
  source:               string        # originating event — must be non-speculative
  date:                 ISO8601
  priority:             string        # explicit priority classification
  signal:               string        # one of the canonical signal types
  primary_owner:        string        # single named role
  goal:                 string        # bounded objective statement
  success_criteria:     string[]      # observable, verifiable completion conditions
  constraints:          string[]      # actionable rules the owner must respect
  admissibility_basis:  string        # why this item is admissible — traceable to source
```

A work item missing any of these fields must not be assigned `status: open`. Structurally
incomplete items are drafts or non-routable records. Draft state does not confer queue
influence. An item cannot be promoted from draft to `open` without satisfying all required
fields.

### 3.4 derived_decision_artifact and knowledge_state

Required at construction time for any artifact or knowledge entry used as a formation input:

```
derived_artifact_admissibility:
  authority_class:      string        # "canonical" | "derived" | "non-authoritative"
  source:               string        # originating canonical or raw artifact ID
  provenance_chain:     list[dict]    # ordered entries to canonical root (required for "derived")
                                      # each entry: { source_id: string, authority_class: string }
                                      # terminal entry authority_class must be "canonical" or "source"
  produced_at:          ISO8601
  usage_constraint:     string        # "formation-eligible" | "context-only"
```

A derived artifact or knowledge entry used as a formation input without these fields is
unconstructable as a formation input. It may be present in the system as audit context only.

`usage_constraint: "formation-eligible"` is permitted only for `canonical` and `derived`
classes with intact provenance chains. `non-authoritative` entries must carry
`usage_constraint: "context-only"` and must not determine any field of a candidate state.

---

## 4. Formation-Time Failure Modes (Typed)

Construction failure must produce one of the following named failure types. No generic errors.
No silent swallowing. Failures are returned by the producing layer before any downstream
routing, validation, or execution admission.

| Failure Type | Trigger Condition |
|---|---|
| `MISSING_ADMISSIBILITY_FIELD` | One or more required admissibility fields absent at construction time |
| `MISSING_AUTHORITY_CLASS` | `authority_class` field absent — state cannot be classified |
| `MISSING_SOURCE_GROUNDING` | `source` or `source_artifacts` absent or empty — state cannot be traced |
| `BROKEN_PROVENANCE_CHAIN` | `provenance_chain` present but unresolvable to canonical root |
| `STALE_FORMATION_INPUT` | `canonical_state_at` or `freshness_marker` does not match current canonical state |
| `IMPLICIT_AUTHORITY` | State used as formation input without satisfying authority classification |
| `NON_AUTHORITATIVE_PROMOTION` | Non-authoritative state routed or promoted as if authoritative |
| `UNCONSTRUCTABLE_OPEN_ITEM` | Queue item assigned `status: open` with missing required admissibility fields |
| `UNCONSTRUCTABLE_MEMORY_EVENT` | Memory event routed to influential tier without `memory_admissibility_marker` |

Each failure type must be:
- returned by the producing layer at construction time
- named explicitly in the failure result
- distinguishable by the consuming layer without interpretation
- not convertible to a warning

---

## 5. Construction Failure Rule

Missing admissibility structure is a **construction failure**. This means:

1. The producing layer attempts construction.
2. Required admissibility fields are checked at construction time — before any downstream use.
3. If any required field is absent: construction fails immediately with a typed failure result.
4. The failed construction is not returned as a partial object.
5. No downstream layer receives the object to validate, route, or reject.
6. No auto-fill of missing fields occurs.
7. The failure result is returned to the caller with the typed failure mode.

Construction failure is not:
- a soft warning that allows the object to proceed with a flag
- a deferred check that runs at routing or execution admission
- a validation error returned after the object has been partially used

---

## 6. Speculative and Exploratory State

Exploratory reasoning artifacts and speculative state are not candidate_state. They must
not be routed, promoted, or used as formation inputs without first satisfying the full
constructability requirements for their target state class.

Rules:
- Exploratory state must carry `authority_class: "non-authoritative"` and
  `usage_constraint: "context-only"` to be constructable at all.
- Exploratory state must not be promoted to candidate_state without explicit re-construction
  against all required admissibility fields.
- Speculative queue entries must not be assigned `status: open`. They exist as drafts only.
- The migration boundary from exploratory artifact to influence-bearing state is explicit
  re-construction — not transformation, annotation, or in-place field addition.

---

## 7. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `commit_bound_contract_v0_2.md` | Execution boundary — not weakened. This contract governs formation, which is upstream of the execution boundary. Both required. |
| `admissibility_invariant_extended.md` (WQ-111) | Foundational invariant for all upstream state. This contract specifies the formation-time enforcement mechanism required by that invariant. |
| `candidate_formation_admissibility.md` (WQ-112) | Governs formation inputs. This contract adds: formation inputs themselves must be constructable-authoritative or constructable-non-authoritative. Missing admissibility structure on a formation input is a construction failure, not a formation input error. |
| `persistence_layer_governance.md` (WQ-113) | Governs memory and derived artifact influence. This contract adds: memory events and derived artifacts must carry admissibility fields at construction time. Events without `memory_admissibility_marker` are unconstructable as influential events. |
| `queue_admissibility_contract.md` (WQ-114) | Governs queue `open` state admission. This contract adds: the five admission checks in WQ-114 must be satisfied at construction time, not after the item is created. An item that cannot satisfy them is unconstructable as an open item. |
| `source_resolution_contract.md` (WQ-115) | Governs source resolution for governance-critical claims. This contract adds: source grounding is a required admissibility field — its absence makes the state unconstructable, not merely unresolved. |

---

## 8. Implementation Requirements

Engineering must implement against this contract by:

1. Adding construction-time field presence checks before any influence-bearing state object
   is returned to a caller.
2. Returning typed failure results (§4) on any missing required field — not exceptions, not
   None, not partial objects.
3. Ensuring construction failures occur before routing, validation, or execution admission.
4. Preserving constructable-non-authoritative paths for explicitly marked exploratory state.
5. Not auto-filling any missing admissibility field.
6. Not converting construction failures into warnings or logged-but-continued paths.

---

## 9. Testability Requirements

QA must validate:

1. Each influence-bearing state class fails construction when any required admissibility field
   is absent — verified by actual construction attempt, not contract text.
2. Each typed failure mode is produced by the corresponding trigger condition.
3. Constructable-non-authoritative state can be constructed when all required non-authoritative
   fields are present.
4. Non-authoritative state cannot be promoted or routed as authoritative.
5. Construction failures occur before any downstream routing, validation, or execution admission.
6. Exploratory state cannot be promoted to candidate_state without full re-construction.

---

## Constraints

- Do not weaken the execution boundary in `commit_bound_contract_v0_2.md`.
- Do not leave any influence-bearing state class implicit or open-ended.
- Do not define advisory-only metadata that can be omitted without consequence.
- Missing admissibility structure is unconstructable — not deferred.
- Typed failure modes must be named and enumerable — no generic errors.
- Non-authoritative marking is explicit and structural — never inferred at read time.
- Construction failures must not be converted to warnings.
- If violated → illegal states remain representable and governance stays post-hoc.

---

## Authority

This document is the canonical definition for WQ-116.
It establishes the unified formation-time admissibility contract for all influence-bearing state.
WQ-117, WQ-118, and WQ-119 derive their per-class schema requirements from this contract.
Engineering must implement construction gates against §3 and §4 of this document.
QA must validate against §9 of this document.
Runtime Truth Keeper must confirm alignment with WQ-111 through WQ-115 before WQ-120 begins.
