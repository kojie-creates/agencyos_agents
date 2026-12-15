# Persistence-Layer Construction Rules
# WQ-118 — Define construction rules for memory events and derived artifacts

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/formation_admissibility_contract.md (WQ-116 — §3.2, §3.4)
  canonical/governance/persistence_layer_governance.md (WQ-113 — admissibility classification)
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — influence-bearing state)
  canonical/schemas/memory_separation_contract.md (canonical_memory / audit_trace)

---

## Purpose

Define construction rules for memory events and derived artifacts so only structurally
admissible persistence-layer objects can be created as influence-bearing state. This document
extends §3.2 and §3.4 of the formation-time admissibility contract (WQ-116) by specifying
how rejected, ambiguous, and unresolved state may persist without acquiring influence.

Construction of persistence-layer objects must enforce the same formation-time admissibility
principle as candidate_state: missing admissibility structure is unconstructable — not deferred
to runtime filtering or consumer discipline.

---

## Governing Rule

> **No persisted object may be constructed as influence-bearing unless it carries all required
> admissibility structure at construction time. Missing admissibility structure is a construction
> failure, not a flag to be set later or ignored by consumers. Non-influential persistence
> paths must be structurally distinct from influence-bearing paths — sharing a single schema
> for both is prohibited.**

---

## 1. Persistence Object Classification

All persisted objects must fall into exactly one of two classes. There is no spectrum.

### 1.1 Influence-Bearing Persistence Objects

Objects that may shape candidate formation, reasoning, or execution. These objects carry
formal provenance and admissibility classification.

Objects in this class:

- Memory events routed to Tier 1 (session store), Tier 3 (persistent JSONL), or Tier 4 (persistent context)
- Derived decision artifacts (summaries, handoff packets, wiki entries) used as formation inputs
- Knowledge state entries used in candidate reasoning or governance-critical decisions
- Any persisted object that enters a retrieval path and may influence system behavior

### 1.2 Non-Influential Persistence Objects

Objects that may exist in the system for observability, debugging, or historical record, but
must never influence execution. These objects are structurally marked as non-influential.

Objects in this class:

- Audit trace entries (marked with `non_influential: true`)
- Rejected state persistence records
- Exploratory or speculative state marked explicitly non-authoritative
- Unresolved or ambiguous state pending resolution

No non-influential object may participate in any retrieval path, formation input, or
decision-influencing context.

---

## 2. Influence-Bearing Persistence Objects — Required Construction Fields

### 2.1 Memory Events (Tier 1, Tier 3, Tier 4)

Memory events entering influential tiers must carry the `memory_admissibility_marker` at
construction time. This is required, not optional, and must be present before the event
is written to any influential tier.

Required fields:

```
memory_event:
  what:               string        # observable event
  when:               ISO8601       # timestamp
  why:                string        # significance
  who:                string[]      # agents involved
  where:              string        # system area
  how:                string        # execution path

  # REQUIRED for influence-bearing status:
  memory_admissibility_marker:
    admissible:       bool          # true if produced on an admissible turn (required)
    source_turn_id:   string        # identifier of the producing turn (required)
    admitted_at:      ISO8601       # timestamp of admissibility determination (required)
    authority_class:  string        # "canonical" | "derived" | "non-authoritative" (required)
```

Construction rule: A memory event missing any of the four required admissibility marker
fields is unconstructable as an influential event. It must not enter Tier 1, Tier 3, or
Tier 4. It may only be written to `audit_trace.jsonl` (non-influential path).

Failure mode: **unconstructable_memory_event** — memory event routed to influential tier
without complete `memory_admissibility_marker`.

### 2.2 Derived Decision Artifacts and Knowledge State

Derived artifacts and knowledge entries used as formation inputs must carry explicit
provenance and authority classification at construction time.

Required fields:

```
derived_artifact:
  id:                 string        # unique identifier (required)
  type:               string        # artifact type: summary | handoff_packet | wiki_entry |
                                    # knowledge_entry | pattern_card (required)

  # REQUIRED for influence-bearing status:
  derived_artifact_admissibility:
    authority_class:  string        # "canonical" | "derived" | "non-authoritative" (required)
    source:           string        # originating canonical or raw artifact ID (required)
    produced_at:      ISO8601       # timestamp of artifact creation (required)
    produced_by:      string        # agent or process that created artifact (required)
    usage_constraint: string        # "formation-eligible" | "context-only" (required)
    provenance_chain: list[dict]    # ordered entries to canonical root (required for
                                    # authority_class="derived"; must be empty array for
                                    # authority_class="canonical"; prohibited for
                                    # authority_class="non-authoritative")
                                    # each entry: { source_id: string, authority_class: string }
                                    # terminal entry authority_class must be "canonical" or "source"
```

Construction rule: A derived artifact missing any of these required admissibility fields
is unconstructable as a formation input. It must not be admitted to candidate formation or
routing pipelines. It may be constructed as a non-influential context artifact only (see
Section 3).

Constraint: `usage_constraint: "formation-eligible"` is permitted only for `canonical`
and `derived` classes with intact, resolvable provenance chains. `non-authoritative`
entries must always carry `usage_constraint: "context-only"`.

Failure mode: **unconstructable_derived_artifact** — artifact constructed with missing
admissibility fields or invalid authority/usage_constraint combination.

---

## 3. Non-Influential Persistence Objects — Explicit Path

### 3.1 Audit Trace Entries

Rejected state, inadmissible turns, and unresolved events must persist as audit trace
entries — not as influence-bearing objects. Audit trace has its own schema and storage path.

Required fields for audit trace entries:

```
audit_event:
  what:               string        # observable event
  when:               ISO8601       # timestamp
  why:                string        # significance
  who:                string[]      # agents involved
  where:              string        # system area
  how:                string        # execution path

  # REQUIRED for non-influential status:
  admissible:         bool          # false if turn failed admissibility; true if admitted
  non_influential:    true          # literal constant — always true, never derived
  rejection_reason:   string | null # gate failure reason if admissible=false; null otherwise
  turn_id:            string        # identifier of the turn that produced this event
```

Construction rule: Audit trace entries must be written to `audit_trace.jsonl` (not to
`memory_events.jsonl`). The `non_influential` field must be the literal constant `true`
— not computed, not conditional, not derived from any other field.

Structural guarantee: By virtue of its separate file path and storage location, audit
trace entries cannot be read by retrieval paths (`memory_access.py`, `memory_retrieval.py`)
without explicit violations of the separation contract.

---

### 3.2 Exploratory and Non-Authoritative Artifacts

Exploratory reasoning, speculative work items, drafts, and other non-authoritative state
may be persisted, but only in structurally non-influential form. These objects must carry
explicit non-authoritative marking.

Required fields:

```
non_influential_artifact:
  id:                 string        # unique identifier
  type:               string        # artifact type
  content:            object        # artifact content

  # REQUIRED for non-influential status:
  authority_class:    "non-authoritative"  # literal constant (required)
  reason:             string               # why not authoritative (required)
  usage_constraint:   "context-only"       # literal constant (required)
  turn_id:            string               # producing turn ID
  produced_at:        ISO8601
```

Construction rule: An exploratory artifact missing the three required non-influential
fields (`authority_class: "non-authoritative"`, `reason`, `usage_constraint: "context-only"`)
is unconstructable as a non-influential object. It must not be persisted at all until
these fields are supplied. Partial construction (storing without complete non-influential
marking) is forbidden.

Isolation rule: Non-authoritative artifacts may exist in secondary storage and may be
read for debugging or retrospective analysis, but must never enter candidate formation,
queue selection, or decision-making pipelines.

---

### 3.3 Unresolved and Ambiguous State

State whose admissibility cannot be determined at construction time (missing source,
broken provenance chain, unresolved dependencies) must not be constructed as
influence-bearing. It must be persisted as unresolved state only.

Required fields for unresolved state:

```
unresolved_state:
  id:                 string        # unique identifier
  type:               string        # original intended artifact type
  content:            object        # partial content

  # REQUIRED for unresolved status:
  authority_class:    "non-authoritative"  # literal constant (required)
  resolution_status:  string               # "unresolved" | "awaiting_source" |
                                            # "broken_provenance" | "ambiguous" (required)
  resolution_reason:  string               # description of what is missing
  blocking_issue:     string               # what must be resolved before this can become
                                            # influence-bearing (required)
  turn_id:            string               # producing turn ID
  produced_at:        ISO8601
```

Construction rule: Unresolved state must be persisted with complete `resolution_status`
and `blocking_issue` fields. These fields identify precisely what must happen for the
state to become resolvable. Partially unresolved state (missing a blocking issue
description) is unconstructable.

Advancement rule: If the blocking issue is later resolved, the unresolved state must be
reconstructed as influence-bearing (moving through normal construction gates) rather than
in-place promoted. Unresolved → influence-bearing requires explicit re-construction.

---

## 4. Structural Separation — No Dual-Schema Objects

A single schema may not serve both influence-bearing and non-influential persistence.

### 4.1 Schema Separation Principle

The system must maintain separate schemas for:

- Influence-bearing memory events (Tier 1/3/4) — requires `memory_admissibility_marker`
- Audit trace entries (non-influential) — requires `non_influential: true` literal
- Influence-bearing derived artifacts — requires complete `derived_artifact_admissibility`
- Non-influential artifacts — requires `authority_class: "non-authoritative"` + `reason` + `usage_constraint: "context-only"`
- Unresolved state — requires `resolution_status` and `blocking_issue`

### 4.2 Prohibited Pattern

The following pattern is unconstructable and violates this contract:

```
# PROHIBITED: Single schema with optional admissibility flag
artifact:
  id: "..."
  content: {...}
  admissibility_marker: {...} # optional — present if admissible, absent if not
  non_influential: false      # optional flag
```

This pattern allows consumers to treat absence of fields as "handle as non-influential"
— violating the principle that non-influential status must be explicit and structural,
not inferred.

### 4.3 Correct Pattern

Separate schemas for separate classes:

```
# Influence-bearing path:
canonical_memory_event:
  # ... base fields ...
  memory_admissibility_marker: {...} # required, not optional

# Non-influential path:
audit_event:
  # ... base fields ...
  non_influential: true # literal constant
  rejection_reason: {...}
```

---

## 5. Invalid Persistence Objects — Unconstructable Conditions

The following object states are unconstructable and must produce typed construction
failures. They must not be instantiated at all.

### 5.1 Unconstructable Memory Events

A memory event may not be constructed if:

1. It is routed to Tier 1, Tier 3, or Tier 4 without a complete `memory_admissibility_marker`.
2. The `admissible` field is absent or null.
3. The `source_turn_id` is absent or null.
4. The `admitted_at` timestamp is absent or null.
5. The `authority_class` field is absent or not one of: `"canonical"`, `"derived"`, `"non-authoritative"`.

Failure type: **UNCONSTRUCTABLE_MEMORY_EVENT**

### 5.2 Unconstructable Derived Artifacts

A derived artifact may not be constructed if:

1. It is used as a formation input without complete `derived_artifact_admissibility` fields.
2. The `authority_class` field is absent or not one of: `"canonical"`, `"derived"`, `"non-authoritative"`.
3. The `source` field is absent or null.
4. The `produced_at` timestamp is absent or null.
5. The `usage_constraint` field is absent or invalid.
6. It carries `authority_class: "derived"` with an empty or malformed `provenance_chain`.
7. It carries `authority_class: "non-authoritative"` with `usage_constraint: "formation-eligible"`.
8. It carries `authority_class: "canonical"` with a non-empty `provenance_chain`.

Failure type: **UNCONSTRUCTABLE_DERIVED_ARTIFACT**

### 5.3 Unconstructable Non-Influential Objects

A non-influential artifact may not be constructed if:

1. It lacks an explicit `authority_class: "non-authoritative"` field.
2. It lacks a `reason` field explaining why it is non-authoritative.
3. It lacks a `usage_constraint: "context-only"` field.
4. Any of these three fields are absent or null when the object is persisted.

Failure type: **UNCONSTRUCTABLE_NON_AUTHORITATIVE**

### 5.4 Unconstructable Unresolved State

Unresolved state may not be constructed if:

1. The `resolution_status` field is absent or not one of: `"unresolved"`, `"awaiting_source"`, `"broken_provenance"`, `"ambiguous"`.
2. The `blocking_issue` field is absent or null (this field must describe precisely what prevents resolution).
3. The `authority_class` field is not `"non-authoritative"`.

Failure type: **UNCONSTRUCTABLE_UNRESOLVED_STATE**

---

## 6. Construction Failure Modes — Typed Responses

All persistence object construction failures must return one of the following typed
failure modes. Failures must not be silent, deferred, or converted to warnings.

| Failure Type | Trigger Condition |
|---|---|
| `UNCONSTRUCTABLE_MEMORY_EVENT` | Memory event missing required `memory_admissibility_marker` fields; routed to influential tier |
| `UNCONSTRUCTABLE_DERIVED_ARTIFACT` | Derived artifact missing required `derived_artifact_admissibility` fields; authority/usage_constraint invalid combination |
| `UNCONSTRUCTABLE_NON_AUTHORITATIVE` | Non-influential artifact missing explicit `authority_class: "non-authoritative"`, `reason`, or `usage_constraint: "context-only"` |
| `UNCONSTRUCTABLE_UNRESOLVED_STATE` | Unresolved state missing `resolution_status` or `blocking_issue`; `authority_class` not set to `"non-authoritative"` |
| `DUAL_SCHEMA_VIOLATION` | Object constructed against a schema that permits both influence-bearing and non-influential status without structural separation |
| `IMPLICIT_AUTHORITY_PERSISTENCE` | Object persisted without explicit authority classification — cannot determine influential vs. non-influential status |
| `INFLUENCE_LEAKAGE_CONSTRUCTION` | Non-authoritative artifact constructed with `usage_constraint` other than `"context-only"` |

---

## 7. Non-Influential Persistence Path — Explicit Construction

Any persisted state that cannot be constructed as influence-bearing must follow an
explicit non-influential path. This path must be available and must not require consumer
discipline to enforce isolation.

### 7.1 Non-Influential Persistence Points

The following persist surfaces are available for non-influential storage:

- `audit_trace.jsonl` — for all rejected or inadmissible turns
- `unresolved_artifacts.jsonl` — for state with incomplete provenance or ambiguous authority
- `/debug` observability layer — for exploratory state and speculative proposals
- Secondary storage for rejected state (identified by `non_influential: true` and persistent non-influential marking)

### 7.2 Non-Influential Routing Rule

If a memory event, derived artifact, or knowledge state cannot satisfy influence-bearing
construction requirements (missing required admissibility fields), it must be routed to
a non-influential persistence path. It must not remain constructed as partial state,
awaiting field addition later.

The routing decision is made at construction time — before any object is returned:

```
if has_all_required_admissibility_fields(obj):
  return construct_influence_bearing(obj)
else:
  return route_to_non_influential_path(obj)
  # obj is persisted non-influentially, or construction fails if
  # non-influential fields are also incomplete
```

### 7.3 Ambiguous State Handling

State whose admissibility is indeterminate at construction time must be persisted as
unresolved state — an explicit non-influential class. It must not be persisted in
partial form awaiting later determination.

Rule: If the producing layer cannot determine `memory_admissibility_marker.admissible`
at construction time, or cannot verify a derived artifact's provenance chain, the state
must be:

1. Marked explicitly non-authoritative with complete unresolved-state fields, OR
2. Rejected from construction entirely

There is no third option: persisting in a state where admissibility is unknown but the
object might be treated as influence-bearing anyway.

---

## 8. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `formation_admissibility_contract.md` (WQ-116) | This document extends §3.2 (memory_event) and §3.4 (derived_decision_artifact) by adding construction-time separation between influence-bearing and non-influential persistence. |
| `persistence_layer_governance.md` (WQ-113) | Specifies admissibility classification rules for memory and derived artifacts. This document adds: classification must be enforced structurally at construction time, not as a post-hoc tag. |
| `admissibility_invariant_extended.md` (WQ-111) | Extends admissibility to all influence-bearing state. This document specifies the construction-time mechanism for persistence layers. |
| `memory_separation_contract.md` | Defines canonical_memory and audit_trace separation. This document adds: the separation is structural at construction time, enforced by separate schemas and separate routing paths. |

---

## 9. Implementation Requirements

Engineering must implement against this contract by:

1. Adding schema definitions for influence-bearing persistence objects that require all
   admissibility fields.
2. Adding separate schema definitions for non-influential persistence objects that require
   explicit non-authoritative marking.
3. Implementing construction-time field checks for all five categories: memory events,
   derived artifacts, non-authoritative artifacts, unresolved state, and audit trace entries.
4. Returning typed failure results (§6) on any unconstructable object before persisting.
5. Routing objects that fail influence-bearing construction to non-influential paths only
   if non-influential fields are complete.
6. Preventing dual-schema objects that allow optional admissibility fields.
7. Ensuring separate file paths for influence-bearing and non-influential persistence.
8. Not auto-filling any admissibility field during construction.

---

## 10. Testability Requirements

QA must validate:

1. Each influence-bearing persistence object class fails construction when any required
   admissibility field is absent.
2. Each unconstructable condition triggers the corresponding typed failure mode.
3. Non-influential artifacts cannot be constructed without explicit `authority_class:
   "non-authoritative"`, `reason`, and `usage_constraint: "context-only"` fields.
4. Unresolved state cannot be constructed without `resolution_status` and `blocking_issue`.
5. No object is constructed in a schema that permits optional admissibility fields.
6. Memory events missing `memory_admissibility_marker` are routed to audit_trace only, not
   to Tier 1/3/4.
7. Derived artifacts are rejected from formation input without complete
   `derived_artifact_admissibility`.
8. Non-influential artifacts cannot be read by formation or retrieval paths.
9. Unresolved state cannot be advanced to influence-bearing status without full
   re-construction.
10. Separate file paths are used for influence-bearing and non-influential storage.

---

## Constraints

- Do not allow persisted summaries to masquerade as admissible source-grounded state.
- Do not allow a single schema to serve both audit-only and execution-relevant persistence
  without explicit structural separation.
- Do not rely on consumer discipline alone to prevent influence leakage — enforce
  structural separation at construction time.
- Rejected or unresolved state must be persistable only in explicitly non-influential form.
- Must extend §3.2 and §3.4 of formation_admissibility_contract.md — do not contradict them.
- If violated → inadmissible state persists as influence-bearing, bypassing governance checks.

---

## Authority

This document is the canonical definition for WQ-118.
It extends `formation_admissibility_contract.md` (WQ-116) by specifying construction-time
separation of influence-bearing and non-influential persistence.
Engineering must implement construction gates against §2, §3, §4, and §5 of this document.
QA must validate against §10 of this document.
Runtime Truth Keeper must confirm alignment with WQ-116, WQ-113, WQ-111, and WQ-094
before implementation begins.
