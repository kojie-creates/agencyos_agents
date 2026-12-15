# Pre-Existence Admissibility Invariant
# WQ-122 — Define pre-existence admissibility invariant

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — upstream enforcement layer)
  canonical/schemas/commit_bound_contract_v0_2.md (WQ-067/068/069 — execution boundary)
Relates to:
  canonical/governance/global_state_classification_schema.md (WQ-123 — existence gating)
  canonical/governance/non_authoritative_elimination.md (WQ-124 — category elimination)

---

## Governing Invariant

> **Inadmissible state is unrepresentable. Its absence is not a classification decision — it is a structural precondition. No layer of the system may hold, transit, or construct state that lacks the required admissibility structure. Inadmissible state does not exist in the system. It has no representation.**

This extends `admissibility_invariant_extended.md` (WQ-111), which required that inadmissible state not *influence* execution. WQ-122 is stricter: inadmissible state may not *exist* in any form within system state space. The distinction is:

- WQ-111: inadmissible state must not influence execution (enforcement at influence point)
- WQ-122: inadmissible state must not be instantiated (enforcement at construction time)

The execution boundary (WQ-067/068/069) is not weakened. This invariant adds a prior layer: state that would fail admissibility must never be constructed at all.

---

## 1. Pre-Existence Admissibility Defined

**Pre-existence admissibility** is the property that determines whether a state object may be instantiated in the system at all — prior to any routing, evaluation, or influence check.

A state object satisfies pre-existence admissibility if and only if:

1. It carries all required admissibility structure fields at the moment of construction (not after).
2. Every required field is explicitly present — not inferred, defaulted, or deferred.
3. Its admissibility class is one of the enumerated constructable classes (see WQ-123 §2).
4. Its source provenance is traceable to a non-speculative, canonical-or-derived origin.
5. Its authority binding is valid at construction time.

If any condition above is not satisfied at construction time, the state object must not be created. Construction fails. No partial object is returned. No object is created and then validated later.

---

## 2. Distinction: Non-Authoritative Exploratory State vs Inadmissible State

These two categories are structurally distinct and must not be conflated:

### 2.1 Non-Authoritative Exploratory State

A non-authoritative exploratory state is a **valid, constructable** state object that:
- Carries all required admissibility structure fields.
- Carries an explicit `admissibility_class: "constructable-non-authoritative"` field.
- Carries a populated `non_authoritative_marker` with reason, usage_constraint, and source_of_unverifiability.
- Is structurally marked as context-only and cannot influence execution.

Non-authoritative exploratory state **exists** in the system. It is a legitimate state class. It is constructable. Its existence is bounded by the constraints in WQ-117 §5.2 and the elimination rules in WQ-124.

### 2.2 Inadmissible State

Inadmissible state is a state object that lacks required admissibility structure. It:
- Is missing one or more required admissibility fields.
- OR carries an authority binding that cannot be resolved.
- OR has no source provenance.
- OR carries an authority class that is not one of the enumerated constructable classes.

Inadmissible state is **not a classification** — it is a construction failure. The difference is categorical:

| Property | Non-Authoritative Exploratory | Inadmissible |
|---|---|---|
| Constructable? | Yes — all required fields present | No — construction fails |
| Exists in system? | Yes — as context-only state | No — does not exist |
| Influence-capable? | No — explicitly constrained | N/A — cannot exist to influence |
| Classification? | Explicit, by field | Not applicable |
| Enforcement point | Usage point (cannot cross execution boundary) | Construction time (cannot be created) |

The critical rule: **inadmissible state has no representation**. It is not a valid object with a bad classification. It is an object that cannot be constructed.

---

## 3. Global State Existence Rules

The following state classes are defined by WQ-123 and governed by this invariant:

### 3.1 States Allowed to Exist

| State Class | Constructable Classes | Required Structure |
|---|---|---|
| `candidate_state` | `constructable-authoritative`, `constructable-non-authoritative` | WQ-117 §1 fields |
| `memory_event` | Admissible (written under admissible turn) | WQ-123 §3.2 fields |
| `work_queue_item` | Open, blocked, in_progress, closed, draft | WQ-119 §1 fields (for open) |
| `derived_artifact` | Canonical, derived (with provenance) | WQ-123 §3.4 fields |
| `exploratory_reasoning_artifact` | non-authoritative (context-only) | WQ-117 §7.1 fields |

### 3.2 States That Are Unrepresentable

The following state shapes cannot be constructed. If construction is attempted, it must fail with a typed failure mode:

| Prohibited State Shape | Failure Mode | Reason |
|---|---|---|
| State object missing required admissibility fields | `MISSING_ADMISSIBILITY_FIELD` | Pre-existence condition not met |
| State object with absent or null authority binding | `MISSING_AUTHORITY_BINDING` | Authority structure required for existence |
| State object with no source provenance | `MISSING_SOURCE_PROVENANCE` | Provenance required for constructability |
| State object with unrecognized admissibility class | `UNKNOWN_ADMISSIBILITY_CLASS` | Only enumerated classes are constructable |
| State object with implicit or inferred authority | `IMPLICIT_AUTHORITY` | Explicit binding required |
| State object with speculative source grounding | `MISSING_SOURCE_GROUNDING` | Non-speculative source required |
| Partial state object awaiting field completion | `PARTIAL_CONSTRUCTION_REJECTED` | No partial objects — all fields at construction |

---

## 4. Absence of Admissibility Structure = Non-Existence

The rule is unconditional:

> **If a state object lacks required admissibility structure, it does not exist. Absence of the structure is not a trigger for classification, fallback, or repair — it is a construction-time failure that prevents the object from existing.**

Consequences:
- There is no "hold pending completion" state for inadmissible objects.
- There is no repair pathway for objects that fail construction.
- There is no default admissibility class that fills in missing fields.
- There is no fallback category (such as "unclassified") that allows partial objects to exist.

The system must behave as if inadmissible state was never attempted. The construction failure is the complete outcome. No downstream cleanup is required because nothing exists to clean up.

---

## 5. Failure Modes for Illegal Existence

These failure modes describe paths by which inadmissible state might otherwise accumulate:

### 5.1 Shadow State

**Definition:** State that exists in system memory or persistence without having passed admissibility checks, typically because it bypassed the constructor or was written directly to storage.

**Prevention:** All state creation paths must route through a gated constructor. Direct writes to storage that bypass the constructor are not permitted. Storage layer must not accept objects without admissibility structure.

**Detection:** Any state object in storage that lacks required admissibility fields is shadow state. Its presence is a violation of this invariant.

**Resolution:** Shadow state must be removed, not reclassified. It cannot be retroactively promoted to admissible by adding fields after the fact.

### 5.2 Draft Drift

**Definition:** State that begins as an incomplete draft (missing required fields) and persists in the system long enough to influence decisions, even though it cannot be executed.

**Prevention:** Draft state must be confined to the draft schema (WQ-119 §2). Draft state cannot be selected, routed, or used as a formation input. The draft schema structurally prevents influence.

**Detection:** Any draft item that participates in routing, queue selection, or candidate formation is exhibiting draft drift.

**Resolution:** Remove draft items that have been present beyond their scoping window without gaining required admissibility fields.

### 5.3 Ambiguous Authority

**Definition:** State where the authority class is present but carries an unresolvable or contradicted claim — e.g., `authority_class: "canonical"` for an artifact that cannot be traced to a canonical source.

**Prevention:** Authority class must be verified at construction time, not assumed. A claimed class that cannot be resolved is equivalent to a missing class.

**Detection:** State where authority class field is present but the claim is unsupported or contradicted by source resolution.

**Resolution:** State with ambiguous authority must fail construction. If already constructed (prior to this invariant), it must be treated as shadow state and removed.

---

## 6. Testability Requirements

This invariant is testable if and only if:

1. Every state construction path has an enforced gate that checks all required admissibility fields before returning an object.
2. Construction failures produce typed failure modes (not None, not exceptions swallowed, not partial objects).
3. No state creation path bypasses the constructor.
4. No storage layer accepts state objects without admissibility structure.
5. Tests can attempt construction of invalid state across all layers and confirm failure at construction time (not downstream).

Test scope (owned by QA in WQ-127):
- Attempt candidate_state construction without required fields → must fail at construction
- Attempt memory_event creation without source grounding → must fail at construction
- Attempt work_queue_item creation without admissibility basis → must fail at construction
- Attempt derived_artifact creation without provenance → must fail at construction
- Confirm no shadow state exists in current system storage

---

## 7. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` (WQ-111) | Foundation. WQ-111 prohibits inadmissible influence at the influence point. WQ-122 adds the prior layer: inadmissible state may not be constructed at all. WQ-111 is not weakened — it is extended upstream. |
| `commit_bound_contract_v0_2.md` (WQ-067) | Execution boundary enforcement. WQ-122 does not replace it — WQ-122 prevents construction of inadmissible state; WQ-067 governs what crosses the execution boundary. Both are required; neither is sufficient alone. |
| `candidate_state_schema.md` (WQ-117) | WQ-117 defines the candidate_state construction gate. WQ-122 provides the overarching invariant under which WQ-117 operates. All construction failures in WQ-117 §6 are instances of this invariant. |
| `work_queue_item_schema.md` (WQ-119) | WQ-119 defines the queue item construction gate. WQ-122 provides the overarching invariant. UNCONSTRUCTABLE_OPEN_ITEM failures in WQ-119 §5 are instances of this invariant. |
| `global_state_classification_schema.md` (WQ-123) | WQ-123 extends this invariant by defining the unified existence contract and required fields for each state class. WQ-122 is the invariant; WQ-123 is the schema that implements it. |
| `non_authoritative_elimination.md` (WQ-124) | WQ-124 eliminates the non-authoritative influence-bearing state category. WQ-122 provides the structural basis: if non-authoritative state cannot influence execution, the category has no function in an influence-bearing context. |

---

## Constraints

- Do not rely on downstream filtering or classification as a substitute for construction-time rejection.
- Do not allow "non-authoritative" as a fallback for invalid or incomplete state.
- Do not allow state creation followed by later validation — all checks at construction.
- Do not allow partial objects to persist pending completion.
- Do not allow shadow state to persist without removal.
- If violated → invalid state can exist and accumulate, requiring downstream cleanup — the exact condition this invariant prevents.

---

## Authority

This document is the canonical definition for WQ-122.
It extends `admissibility_invariant_extended.md` (WQ-111) by adding a pre-existence enforcement layer.
Engineering must implement construction-time gates against this invariant (WQ-125).
QA must validate that inadmissible state cannot be instantiated across all layers (WQ-127).
Product Steward must not set any work item to `status: open` without verifying pre-existence admissibility conditions.
This document is required by WQ-123 (existence gating schema) and WQ-124 (non-authoritative elimination).
