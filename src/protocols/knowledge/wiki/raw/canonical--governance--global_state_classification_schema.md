# Global State Classification Schema
# WQ-123 — Define global state classification schema (existence gating)

Authority: innerlight_v_next/canonical/governance/
Implements:
  canonical/governance/pre_existence_admissibility_invariant.md (WQ-122 — existence invariant)
Extends:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — upstream enforcement)
  canonical/governance/formation_admissibility_contract.md (WQ-116 — formation rules)
Relates to:
  canonical/governance/candidate_state_schema.md (WQ-117 — candidate construction)
  canonical/governance/work_queue_item_schema.md (WQ-119 — queue item construction)
  canonical/schemas/memory_event_schema.md (memory event base schema)
  canonical/governance/non_authoritative_elimination.md (WQ-124 — category elimination)

---

## Purpose

Define a unified existence contract that determines whether any state object is allowed to exist in the system. This schema answers one question for each state class: **what fields must be present at construction time for this object to be instantiated at all?**

This is not a classification schema applied after construction. It is a construction gate applied before the object exists.

---

## Governing Rule

> **Any state object lacking required admissibility structure cannot be instantiated. All influence-bearing state shares a unified existence contract. Schema-level rules eliminate ambiguity about what can exist.**

Construction succeeds only when all required fields are present and valid. Construction fails when any required field is absent, null, empty, or carries an unresolvable value. No partial objects. No auto-fill. No deferred validation.

---

## 1. Unified Existence Contract

All constructable state objects share this minimum existence contract:

```yaml
existence_contract:
  object_id:           string       # stable, unique identifier for this object
  created_at:          ISO8601      # immutable creation timestamp
  admissibility_class: string       # one of the enumerated constructable classes (§2)
  source_provenance:                # required for all influence-bearing state
    source_id:         string       # identifier of originating event, turn, or artifact
    authority_class:   string       # "canonical" | "derived" | "non-authoritative"
    produced_at:       ISO8601      # timestamp of source event
  authority_binding:                # required for authoritative state classes
    actor_id:          string       # acting entity (resolved, not user-supplied)
    role:              string       # "host" | "system" | "user"
    timestamp_t:       ISO8601      # bound at construction time
```

Fields marked as required may not be absent, null, or empty. Fields marked as optional may be absent but if present must be valid.

The `authority_binding` block is required for all state classes except `constructable-non-authoritative` (where it is required but may reflect the non-authoritative bound context) and `non_queue_artifact` (see §3.5).

---

## 2. Constructable Admissibility Classes (Enumeration)

All state objects must declare one of these explicit classes. No other class values are valid. Unrecognized class values cause construction failure.

| Class | Meaning | Influence-Capable? | Execution-Eligible? |
|---|---|---|---|
| `constructable-authoritative` | All admissibility fields present; authority fully resolved | Yes | Yes |
| `constructable-non-authoritative` | All fields present; explicitly marked context-only | No | No |
| `draft` | Incomplete — missing required open-state fields; not selectable | No | No |
| `speculative` | Exploratory reasoning artifact; exists outside system state | No | No |

The `speculative` class is for storage outside `work_queue.md` (see WQ-119 §3). Speculative objects cannot be retrieved by any execution or formation path.

**Non-constructable (rejection, not a class):**

If a state object would belong to none of the above classes — because it lacks required fields to even be classified — it is not a valid class: it is a construction failure. The object does not exist.

---

## 3. Per-State-Class Existence Gating Rules

### 3.1 candidate_state

Required fields for construction (from WQ-117 §1, restated here for unified contract):

```yaml
candidate_state:
  # Unified existence contract fields (§1)
  object_id:            → candidate_id
  created_at:           → formed_at
  admissibility_class:  required — "constructable-authoritative" | "constructable-non-authoritative"
  source_provenance:
    source_id:          required
    authority_class:    required — "canonical" | "derived" | "non-authoritative"
    produced_at:        required
  authority_binding:    required — see authority_context_contract.md for full schema

  # candidate_state-specific required fields
  formation_context:    required — turn_id or session_id
  source_artifacts:     required — non-empty list
  grounding_map:        required — maps each source artifact to its class
  freshness_marker:     required — canonical state identifier at formation time
```

Existence gate rejection conditions (construction fails immediately):
- Any required field absent, null, or empty → `MISSING_ADMISSIBILITY_FIELD`
- `admissibility_class` not in enumerated list → `UNKNOWN_ADMISSIBILITY_CLASS`
- `source_artifacts` empty → `EMPTY_SOURCE_ARTIFACTS`
- Any artifact unmapped in `grounding_map` → `UNMAPPED_SOURCE_ARTIFACT`
- `authority_binding` absent or incomplete → `MISSING_AUTHORITY_BINDING`
- `freshness_marker` absent → `MISSING_FRESHNESS_MARKER`

### 3.2 memory_event

Required fields for construction:

```yaml
memory_event:
  # Unified existence contract fields (§1)
  object_id:            → event_id (generated at construction)
  created_at:           → when (ISO8601, machine precision)
  admissibility_class:  required — must be "constructable-authoritative"
                                   (memory events are only constructable from admissible turns)
  source_provenance:
    source_id:          required — turn_id of the admissible turn that produced this event
    authority_class:    required — "canonical" (memory events must trace to canonical turns)
    produced_at:        required — must match `when` field

  # memory_event-specific required fields
  what:                 required — observable, verifiable event (no interpretation)
  when:                 required — ISO8601 (same as created_at)
  why:                  required — significance only, no mechanics
  who:                  required — non-empty list of agents present
  where:                required — system area or failure domain
  how:                  required — execution path / mechanism
  admissibility_marker: required — confirms event was produced under admissible conditions
                                   field value: turn_admissibility_status at time of write
                                   must be "admissible=True" — not inferred, explicit
```

Existence gate rejection conditions:
- `admissibility_marker` absent or not "admissible=True" → `INADMISSIBLE_TURN_MEMORY_WRITE`
- `source_provenance.authority_class` ≠ "canonical" → `NON_CANONICAL_MEMORY_SOURCE`
- Any of what/when/why/who/where/how absent or empty → `MISSING_MEMORY_EVENT_FIELD`
- `who` empty list → `MISSING_MEMORY_EVENT_FIELD`

Memory events must not be constructed from:
- Turns where `admissible=False` was returned by the gate
- Audit trace events or debug artifacts
- Speculative or exploratory reasoning turns

### 3.3 work_queue_item

Required fields for `status: open` construction (from WQ-119 §1, restated for unified contract):

```yaml
work_queue_item (status: open):
  # Unified existence contract fields (§1)
  object_id:            → id
  created_at:           → date
  admissibility_class:  → must be "constructable-authoritative" for status: open
  source_provenance:
    source_id:          → source (human-readable grounding description)
    authority_class:    required — "canonical" | "derived"
                                   (speculative not permitted for open items)
    produced_at:        → date

  # work_queue_item-specific required fields
  status:               required — "open"
  signal:               required — one of "structural_design" | "implementation" | "validation"
  primary_owner:        required — defined role from role_descriptions.md
  priority:             required — "P0" | "P1" | "P2" | "P3"
  goal:                 required — bounded, actionable, non-speculative
  success_criteria:     required — non-empty list of verifiable conditions
  constraints:          required — non-empty list of actionable rules
  admissibility_basis:  required — explains authority and traces to source
```

Existence gate rejection conditions (for `status: open`):
- Any required field absent → `UNCONSTRUCTABLE_OPEN_ITEM`
- `source` is speculative language → `MISSING_SOURCE_GROUNDING`
- `admissibility_basis` unresolvable → `MISSING_ADMISSIBILITY_BASIS`
- `signal` not in canonical list → `INVALID_SIGNAL`
- `primary_owner` not in role_descriptions.md → `INVALID_OWNER`

Draft items (`status: draft`) use a relaxed schema — missing required fields are permitted. Draft items are not selectable and cannot influence execution.

### 3.4 derived_artifact

Required fields for construction:

```yaml
derived_artifact:
  # Unified existence contract fields (§1)
  object_id:            required — stable artifact identifier
  created_at:           required — ISO8601
  admissibility_class:  required — "constructable-authoritative" | "constructable-non-authoritative"
  source_provenance:
    source_id:          required — identifier of canonical source(s)
    authority_class:    required — "canonical" | "derived"
                                   ("non-authoritative" permitted only with explicit marker)
    produced_at:        required
    provenance_chain:   required for "derived" — list[dict] where each entry contains
                                               { source_id: string, authority_class: string }
                                               terminal entry authority_class must be "canonical" or "source"
                                               empty only if authority_class = "canonical"

  # derived_artifact-specific required fields
  artifact_type:        required — "handoff_packet" | "summary" | "wiki_entry" | "computed_output"
  source_artifacts:     required — non-empty list of canonical source IDs
  derivation_method:    required — how this artifact was produced from sources
```

Existence gate rejection conditions:
- `source_artifacts` empty → `EMPTY_SOURCE_ARTIFACTS`
- `provenance_chain` empty when `authority_class = "derived"` → `BROKEN_PROVENANCE_CHAIN`
- `authority_class` absent or unrecognized → `UNKNOWN_ADMISSIBILITY_CLASS`
- Any required field absent → `MISSING_ADMISSIBILITY_FIELD`

A derived artifact whose provenance chain cannot be resolved to canonical sources must be marked `admissibility_class: "constructable-non-authoritative"` with an explicit `non_authoritative_marker`. It may not be used as an authoritative formation input.

---

## 4. Schema-Level Rejection Conditions (Universal)

These conditions apply to all state classes and cause construction to fail regardless of state type:

| Condition | Failure Mode | Description |
|---|---|---|
| `admissibility_class` absent | `MISSING_ADMISSIBILITY_CLASS` | All objects must declare their class |
| `admissibility_class` not in enumerated list | `UNKNOWN_ADMISSIBILITY_CLASS` | Unrecognized classes are not valid |
| `source_provenance` absent | `MISSING_SOURCE_PROVENANCE` | All influence-bearing state must trace to a source |
| `source_provenance.source_id` absent | `MISSING_SOURCE_PROVENANCE` | Source must be identifiable |
| `source_provenance.authority_class` absent | `MISSING_AUTHORITY_CLASS` | Authority class must be explicit |
| `authority_binding` absent (for authoritative classes) | `MISSING_AUTHORITY_BINDING` | Authoritative objects must carry bound authority |
| Any required field null | `MISSING_ADMISSIBILITY_FIELD` | Null is equivalent to absent |
| Any required field empty string or empty list | `MISSING_ADMISSIBILITY_FIELD` | Empty is equivalent to absent |
| Implicit defaults substituting for required fields | `IMPLICIT_AUTHORITY` | No auto-fill of required fields |

---

## 5. Explicit Absence Rules

These rules define what happens when required structure is missing:

**Missing provenance:** Object cannot be constructed. `MISSING_SOURCE_PROVENANCE`. No object is created. No fallback.

**Missing authority:** Object cannot be constructed. `MISSING_AUTHORITY_BINDING`. No ambient authority is assumed. No default role is assigned. No object is created.

**Missing source grounding:** Object cannot be constructed. `MISSING_SOURCE_GROUNDING`. Speculation is not a valid source. Derived-only reasoning without a canonical trigger is not a valid source.

**None of the above produce a "non-authoritative" fallback object.** A missing required field is not remedied by downgrading the object's authority class. The only valid response to a missing required field is construction failure.

---

## 6. Canonical Type Separation: Valid State vs Non-Existent State

The system recognizes exactly two categories at the type level:

### 6.1 Valid State (Exists in System)

An object that satisfies all construction requirements for its declared admissibility class. It exists. It may be operated on. Its authority class determines what it may do (influence execution, provide context, or remain inert as a draft).

### 6.2 Non-Existent State (Construction Failure)

An object that was attempted but failed construction. It does not exist. It has no identity, no storage location, and no representation. The construction failure result is returned to the caller. No further handling is required because there is nothing to handle.

This is a type-level distinction. There is no intermediate category — no "invalid but present," no "created but flagged," no "exists pending repair." The boundary between valid state and non-existent state is the construction gate.

---

## 7. Enforcement Architecture

This schema is enforced at three mandatory points:

### 7.1 Construction Gate (Primary)

Every state creation path must route through a typed constructor that:
1. Validates all required fields for the declared admissibility class.
2. Returns a typed failure mode if any required field is missing or invalid.
3. Returns the constructed object only if all checks pass.
4. Does not return partial objects.
5. Does not defer validation.

### 7.2 Storage Gate (Secondary)

The storage layer must not accept objects without admissibility structure. Any write path that accepts a state object must verify that the unified existence contract fields (§1) are present before persisting.

### 7.3 Influence Gate (Tertiary — WQ-111 and WQ-067)

At the influence point (formation input, queue selection, execution boundary), the existing admissibility gates (WQ-111, WQ-067/068/069) provide the final enforcement layer. These are not the primary prevention mechanism under this schema — they are a defense-in-depth layer. Objects that satisfy this schema are expected to pass the influence gates without additional rejection.

---

## 8. Testability Requirements

This schema is testable if:

1. Attempting to construct any state object without a required field returns a typed failure mode.
2. Attempting to construct with an unrecognized admissibility class returns `UNKNOWN_ADMISSIBILITY_CLASS`.
3. Attempting to construct with null or empty required fields returns `MISSING_ADMISSIBILITY_FIELD`.
4. No construction path produces a partial object.
5. Objects in storage all carry the unified existence contract fields (§1).
6. No state class has a pathway that bypasses the constructor.

Test scope (owned by QA in WQ-127): see WQ-127 success criteria.

---

## Constraints

- Do not allow partial objects to exist awaiting completion.
- Do not allow implicit defaults for required admissibility fields.
- Do not allow "non-authoritative" as a fallback for invalid or incomplete state.
- Do not defer validation — all checks run at construction.
- Do not allow storage writes that bypass the construction gate.
- If violated → invalid or incomplete state becomes representable, and existence gating loses meaning.

---

## Authority

This document is the canonical definition for WQ-123.
It implements the invariant from WQ-122 by defining per-class existence gating rules.
Engineering must implement construction gates per §3 and §4 for all state classes (WQ-125).
QA must validate that inadmissible objects cannot be instantiated (WQ-127).
This schema supersedes any implicit existence rules in prior contracts — all state classes are subject to this unified contract.
