# Non-Authoritative Influence-Bearing State: Elimination
# WQ-124 — Eliminate non-authoritative influence-bearing state category

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/governance/pre_existence_admissibility_invariant.md (WQ-122 — existence invariant)
  canonical/governance/global_state_classification_schema.md (WQ-123 — existence gating)
Extends:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — upstream enforcement)
  canonical/governance/formation_admissibility_contract.md (WQ-116 — formation-time contract)
Relates to:
  canonical/governance/candidate_state_schema.md (WQ-117 — candidate construction)
  canonical/governance/work_queue_item_schema.md (WQ-119 — queue item construction)

---

## Purpose

Define the elimination of the "non-authoritative but influence-capable" state category.

Under the prior model (WQ-111), non-authoritative state was a permitted category for influence-bearing state — provided it was explicitly marked and constrained to context-only use. WQ-124 eliminates this category: a state object that can influence execution must be admissible. No influence-capable state may exist in a non-authoritative classification.

This document defines:
1. What is being eliminated and why.
2. The strict separation boundary between exploratory state and admissible state.
3. The migration path for existing non-authoritative state representations.
4. How exploratory reasoning is handled outside system state.
5. Failure modes for authority leakage through exploratory channels.

---

## Governing Rule

> **No state object that can influence execution may exist in a non-authoritative classification. Authority classification for influence-bearing state is binary: constructable-authoritative or non-existent. Non-authoritative influence-bearing state is a contradiction in terms and cannot be constructed.**

---

## 1. What Is Being Eliminated

### 1.1 The Prior Category

Under WQ-111 §2, Category B was defined as:

> **Category B — Explicitly Non-Authoritative:** State that is present in the system but is structurally marked as non-authoritative and therefore cannot influence execution. Non-authoritative marking must be explicit — not inferred, assumed, or defaulted.

This category served as a holding area for state that was structurally present but not eligible for execution. It was designed to be safe because influence was explicitly blocked.

### 1.2 Why the Category Is Eliminated

The category introduced a structural ambiguity that violated the pre-existence invariant (WQ-122):

1. **The state exists.** It is constructed, stored, and addressable. Even with execution blocked, its presence represents inadmissible state that has been given a representation.

2. **The blocking depends on runtime enforcement.** If the non-authoritative marker is misread, missing at read time, or bypassed, influence becomes possible. The blocking is behavioral, not structural.

3. **The category creates a leakage surface.** Influence-bearing state classified as non-authoritative creates a pathway by which exploratory reasoning or ungrounded state can accumulate — waiting to be "reclassified" or exploited by components that don't check the marker.

4. **WQ-122 requires non-existence, not non-influence.** The pre-existence invariant says inadmissible state must not be constructed. Non-authoritative influence-bearing state is a state that is inadmissible for influence — by WQ-122, it should not be constructed as an influence-bearing object.

### 1.3 What Remains Valid

The elimination targets **influence-bearing** non-authoritative state specifically. The following non-authoritative categories remain valid and are not eliminated:

| State Class | Non-Authoritative Status | Reason It Remains |
|---|---|---|
| `exploratory_reasoning_artifact` | Valid — non-authoritative by structural definition | Not influence-bearing; structurally excluded from all formation paths |
| `constructable-non-authoritative candidate_state` | Valid — for candidates used as context-only | Exists as context, not as an open work or execution input |
| Speculative queue ideas in `speculative_ideas.md` | Valid — non-authoritative by storage separation | Not in `work_queue.md`; not selectable; not formation inputs |

The rule is: **if a state object is influence-capable, it must be admissible.** Non-authoritative state that is not influence-capable (exploratory artifacts, context-only candidates, speculative ideas in dedicated storage) is unaffected.

---

## 2. Strict Separation Boundary

### 2.1 Exploratory State (Non-Existent for System Purposes)

Exploratory reasoning produces **exploratory_reasoning_artifacts** — objects that are structurally excluded from all system state operations. They:

- Do not carry `candidate_id`, `authority_context`, or `freshness_marker`.
- Cannot be retrieved by any execution path, queue selection path, or formation path.
- Cannot be used as formation inputs for authoritative candidates.
- Cannot be stored in `work_queue.md`, `canonical_memory`, or any system state store.
- Are stored in dedicated exploratory storage (session scratch, working notes, or equivalent) that is not addressable by system formation or execution paths.
- Exist only for the duration of the exploratory reasoning session that produced them.

For system state purposes, exploratory reasoning artifacts do not exist. They are invisible to all system operations.

### 2.2 Admissible State (Exists and Influence-Capable)

Admissible state — `constructable-authoritative` — is the only state class that may influence execution. It:

- Carries all required admissibility structure fields.
- Has a resolvable authority binding.
- Has traceable source provenance.
- Has an explicit admissibility class.
- Has passed the construction gate.

There is no middle classification. A state object that can influence execution is either constructable-authoritative or it does not exist.

### 2.3 The Boundary in Practice

| Operation | Exploratory State Behavior | Admissible State Behavior |
|---|---|---|
| Construction | Exploratory artifact schema (WQ-117 §7.1) — lightweight, no execution fields | Full admissibility schema (WQ-117 §1, WQ-123 §3) |
| Storage | Dedicated exploratory store; invisible to system state | System state stores (memory, queue, candidate layer) |
| Retrieval | Not addressable by formation or execution paths | Addressable by formation and execution paths |
| Formation input | May not ground any authoritative field | May ground authoritative fields (with class check) |
| Execution crossing | Structurally impossible — no execution fields | Permitted for constructable-authoritative class |
| Lifetime | Session-scoped; not persisted | Persisted per schema lifecycle |

---

## 3. Migration Path for Existing Non-Authoritative State Representations

### 3.1 Inventory

Engineering must identify all existing state objects carrying `authority_class: "non-authoritative"` or `admissibility_class: "constructable-non-authoritative"` that reside in influence-bearing state stores:
- `canonical_memory` (Tier 1, Tier 3, Tier 4)
- `work_queue.md`
- Candidate formation layer
- Derived artifact stores used as formation inputs

### 3.2 Classification

For each identified object, classify it under one of three dispositions:

**A. Reclassify as admissible:** If the object can satisfy all required admissibility fields (WQ-123 §3) and authority can be resolved, reclassify it via full re-construction. The old object is removed; a new constructable-authoritative object is created in its place.

**B. Move to exploratory storage:** If the object is not actually influence-bearing (it was stored in an influence-bearing location but never used as a formation input), remove it from the system state store and archive it in exploratory storage — or discard it if it has no ongoing value.

**C. Remove:** If the object cannot be reclassified as admissible, cannot be safely moved to exploratory storage, and is not currently blocking active work, remove it. Non-authoritative objects in influence-bearing stores that cannot be made admissible must be removed.

### 3.3 No In-Place Promotion

Non-authoritative objects cannot be promoted to admissible in-place by adding fields. Re-classification requires:
1. Removing the existing object from system state.
2. Explicitly constructing a new admissible object from canonical sources.
3. Verifying the new object passes all construction gates.

In-place field addition that changes an object from non-authoritative to authoritative is a WQ-122 violation — the construction gate was bypassed.

### 3.4 Migration Deadline

All non-authoritative state in influence-bearing stores must be migrated, moved, or removed before WQ-125 (existence gating implementation) is marked complete. WQ-125 implementation will add construction-time gates that prevent new non-authoritative influence-bearing objects. Existing objects must be cleared before those gates are active so the system starts from a clean baseline.

---

## 4. How Exploratory Reasoning Is Handled Outside System State

Exploratory reasoning is a legitimate and necessary part of system operation. Its elimination from influence-bearing state does not eliminate it from the system — it relocates it.

### 4.1 Exploratory Reasoning Layer

Exploratory reasoning operates in a dedicated, structurally isolated layer that is:
- Not addressable by formation, routing, or execution paths.
- Not subject to admissibility gates (it is not producing admissible state).
- Session-scoped by default: exploratory artifacts do not persist between sessions unless explicitly archived.
- Subject to the exploratory_reasoning_artifact schema (WQ-117 §7.1).

### 4.2 Exploratory-to-Admissible Path

When exploratory reasoning produces a result that warrants promotion to an admissible state:

1. The exploratory artifact is identified as a candidate for promotion.
2. A new admissible state object is constructed explicitly from canonical sources — not from the exploratory artifact itself.
3. The exploratory artifact serves as a reference (pointing to what to construct) but not as a source (not grounding the admissible object).
4. If canonical sources cannot be found to ground the new object, promotion does not occur. The exploratory insight remains exploratory.
5. The exploratory artifact is not modified, annotated, or promoted — it remains exploratory or is discarded.

This path preserves the value of exploratory reasoning (surfacing insights, identifying patterns, proposing directions) while ensuring the resulting system state is grounded in canonical sources, not in exploratory outputs.

### 4.3 Constraints on Exploratory Reasoning Layer

- Exploratory artifacts must not carry fields from the admissibility schema (candidate_id, authority_binding, freshness_marker).
- Exploratory artifacts must not be persisted in system state stores.
- Exploratory artifacts must not be passed as inputs to authoritative candidate construction.
- If an exploratory artifact is accidentally stored in a system state location, it must be treated as shadow state (WQ-122 §5.1) and removed.

---

## 5. Failure Modes for Authority Leakage Through Exploratory Channels

These failure modes describe paths by which exploratory state could acquire unauthorized influence despite structural separation:

### 5.1 Exploratory-to-Formation Leakage

**Definition:** An exploratory artifact is passed as a source artifact to an authoritative candidate constructor, causing non-authoritative reasoning to ground an authoritative field.

**Prevention:** Candidate constructors must check the admissibility class and source artifact class of all formation inputs. `exploratory_reasoning_artifact` class inputs may not determine any authoritative field (WQ-117 §8).

**Detection:** A constructable-authoritative candidate whose `grounding_map` includes an entry with class `exploratory_reasoning_artifact` for any field that is authoritative.

**Resolution:** Construction failure at the gate. The candidate cannot be created. If already created (prior to this enforcement), the candidate must be invalidated and re-formed.

### 5.2 Soft Reclassification

**Definition:** An exploratory artifact is annotated with admissibility fields (in-place) to change its effective authority class without going through the full construction gate.

**Prevention:** The construction gate is the only valid path for creating an admissible state object. In-place annotation or mutation of exploratory artifacts is not a valid path.

**Detection:** A state object in system storage that carries both exploratory artifact fields (lack of construction timestamp from the admissibility gate, no formal candidate_id in the admissibility gate log) and admissibility fields.

**Resolution:** Treat as shadow state (WQ-122 §5.1). Remove and re-construct if admissibility can be satisfied from canonical sources.

### 5.3 Non-Authoritative Queue Contamination

**Definition:** A work queue item carries `admissibility_class: "constructable-non-authoritative"` or lacks an admissibility class but holds `status: open`.

**Prevention:** WQ-123 §3.3 requires all `status: open` items to carry `admissibility_class: "constructable-authoritative"`. Open items without this class cannot be constructed.

**Detection:** Any `status: open` item in `work_queue.md` that does not carry `admissibility_class: "constructable-authoritative"`.

**Resolution:** Block the item (`status: blocked`) or remove it. Do not allow it to remain open.

### 5.4 Exploratory Memory Write

**Definition:** A memory event is written to canonical_memory from a turn where admissibility was not verified or was false.

**Prevention:** WQ-123 §3.2 requires all memory events to carry `admissibility_marker: "admissible=True"` from the turn that produced them.

**Detection:** A memory event in canonical_memory without an `admissibility_marker`, or with a marker that records `admissible=False`.

**Resolution:** Remove the event from canonical_memory. It cannot be made retroactively admissible.

### 5.5 Derived Artifact Authority Promotion

**Definition:** A derived artifact's authority class is promoted from "non-authoritative" to "canonical" or "derived" by annotating it after construction, without re-constructing it from canonical sources.

**Prevention:** Authority class must be set at construction time and is immutable. No post-construction mutation of authority class is permitted.

**Detection:** A derived artifact whose authority class in storage differs from the class recorded in the construction audit log.

**Resolution:** Treat as shadow state. Remove and re-construct if authority can be established from canonical sources.

---

## 6. Binary Authority Classification for Influence-Bearing State

The prior model allowed three states for influence-bearing objects:
- Admissible
- Explicitly non-authoritative (present but blocked)
- Unmarked (violation)

WQ-124 collapses this to two states for influence-bearing objects:
- **Admissible** (constructable-authoritative) — exists, may influence
- **Does not exist** — construction failed; no representation

The unmarked and non-authoritative categories are eliminated as valid states for influence-bearing objects. The binary rule:

> If a state object is influence-bearing, it is admissible or it does not exist. There is no third option.

---

## 7. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` (WQ-111) | WQ-111 §2 defined Category B (explicitly non-authoritative) as a valid holding category. WQ-124 eliminates Category B for influence-bearing state. WQ-111's Category A (admissible) remains. WQ-111 is not revoked — its enforcement rules at influence points remain; this document adds a prior constraint that eliminates the category before construction. |
| `pre_existence_admissibility_invariant.md` (WQ-122) | WQ-122 provides the structural basis: inadmissible state must not exist. WQ-124 applies this to the non-authoritative category: if non-authoritative influence-bearing state cannot influence, it should not exist as influence-bearing state. WQ-124 is the application of WQ-122 to this specific category. |
| `global_state_classification_schema.md` (WQ-123) | WQ-123 defines the constructable classes. WQ-124 defines the constraint that influence-bearing state may only use the `constructable-authoritative` class — not `constructable-non-authoritative`. WQ-123 §2 is amended by this document for influence-bearing state. |
| `candidate_state_schema.md` (WQ-117) | WQ-117 §5.2 defines `constructable-non-authoritative` candidates. This remains valid — non-authoritative candidates may exist for context-only purposes (e.g., holding exploratory analysis). They may not function as open work items or execution inputs. WQ-124 does not eliminate the class; it eliminates its use for influence-bearing purposes. |
| `formation_admissibility_contract.md` (WQ-116) | WQ-116 §1 lists influence-bearing state classes. WQ-124 adds the constraint that all listed classes must be `constructable-authoritative` when constructed for influence-bearing use. Non-authoritative instances of these classes must not be created in influence-bearing stores. |

---

## Constraints

- Do not allow exploratory artifacts to persist in system state stores.
- Do not allow "temporary" influence-bearing state without admissibility.
- Do not allow in-place promotion of non-authoritative state to authoritative.
- Do not allow authority class mutation after construction.
- Migration must complete before WQ-125 gates are activated.
- If violated → invalid influence channels reappear through soft classifications, and the binary authority rule collapses.

---

## Authority

This document is the canonical definition for WQ-124.
It eliminates the non-authoritative influence-bearing state category for all influence-capable state.
Engineering must apply migration path (§3) and implement construction-time enforcement (WQ-125).
QA must validate elimination: no non-authoritative state exists in influence-bearing stores after migration (WQ-127).
The `admissibility_invariant_extended.md` (WQ-111) Category B description is superseded by this document for all influence-bearing state classes.
