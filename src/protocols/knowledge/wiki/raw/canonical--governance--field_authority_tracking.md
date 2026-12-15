# Field-Level Authority Tracking
# WQ-174 — Per-Field Authority Tracking on Candidate State

Authority: innerlight_v_next/canonical/governance/
Derives from:
  canonical/governance/candidate_state_schema.md (WQ-117 — §8, §9 step 10)
  canonical/governance/candidate_formation_admissibility.md (WQ-112 — §3)
  canonical/governance/non_authoritative_elimination.md (WQ-124)

---

## Purpose

Define the canonical schema and enforcement rules for per-field authority tracking on candidate_state. Every field on a candidate must carry its source class and authority level so that non-authoritative inputs cannot silently promote candidate fields to authoritative status.

This document replaces the inline field-annotation pattern from WQ-117 §8 (`field_2_source_class`, `field_2_authority`) with a structured, centralized `field_authority_map` that is machine-enforceable at construction time.

---

## Governing Rule

> **Every field on a candidate_state whose value was determined by a formation input must have a corresponding entry in `field_authority_map`. Fields without an entry default to `authority_class: "non-authoritative"` (fail-closed). A candidate containing any non-authoritative field must be classified `constructable-non-authoritative`.**

---

## 1. Schema Definition

### 1.1 `field_authority_map` Structure

`field_authority_map` is a required top-level field on `candidate_state`, sibling to `candidate_admissibility` and `source_artifact_classes`.

```
candidate_state:
  # ... existing fields from WQ-117 §1 ...

  field_authority_map:                    # REQUIRED — must be present at construction time
    <field_name>:                         # one entry per value-bearing field on the candidate
      source_class:       string          # artifact class from WQ-117 §2 that determined this field's value
      authority_class:    string          # "authoritative" | "non-authoritative"
      source_artifact_id: string          # artifact_id from source_artifacts[] that provided this value
```

### 1.2 Field Naming Convention

- `<field_name>` uses dot-notation for nested fields (e.g., `candidate_admissibility.provenance.source_id`).
- Structural container fields (objects that hold other fields but carry no value themselves) do not require entries. Only leaf fields that hold determined values require entries.

### 1.3 Authority Class Values

| Value | Meaning | Source Requirement |
|---|---|---|
| `authoritative` | Field value was determined by a canonical or derived source (WQ-117 §2.1 or §2.2) with intact provenance | `source_class` must be from §2.1 or §2.2 of WQ-117 |
| `non-authoritative` | Field value was determined by a non-authoritative source (WQ-117 §2.3) or source cannot be verified | `source_class` must be from §2.3 of WQ-117, OR field has no entry (fail-closed default) |

No other values are permitted. This is a binary classification per WQ-124.

### 1.4 Relationship to `source_artifacts[]` and `grounding_map`

- Every `source_artifact_id` referenced in `field_authority_map` must exist in `candidate_admissibility.source_artifacts[]`.
- The class recorded in `field_authority_map[field].source_class` must match the class recorded in `source_artifact_classes.grounding_map[source_artifact_id]`.
- These are cross-validation constraints, not redundant data. The grounding map tracks artifact-level classification; the field authority map tracks which artifact determined which field.

---

## 2. Validation Rules

### 2.1 Completeness Rule (Fail-Closed)

Every value-bearing field on the candidate that was determined by a formation input must have an entry in `field_authority_map`. A field without an entry is treated as `authority_class: "non-authoritative"` for enforcement purposes.

This means:
- If a field is missing from the map, the candidate cannot be `constructable-authoritative`.
- The producing layer must explicitly enumerate all field sources. There is no implicit authority.

### 2.2 Consistency Rule

For each entry in `field_authority_map`:
1. `source_artifact_id` must exist in `candidate_admissibility.source_artifacts[]`. Violation: `FIELD_AUTHORITY_DANGLING_REFERENCE`.
2. `source_class` must match `source_artifact_classes.grounding_map[source_artifact_id]`. Violation: `FIELD_AUTHORITY_CLASS_MISMATCH`.
3. If `source_class` is from WQ-117 §2.3 (non-authoritative sources), then `authority_class` must be `"non-authoritative"`. Violation: `FIELD_AUTHORITY_ILLEGAL_PROMOTION`.
4. If `source_class` is from WQ-117 §2.1 or §2.2, then `authority_class` may be `"authoritative"` only if the source artifact's provenance chain is intact. Otherwise it must be `"non-authoritative"`.

### 2.3 Candidate-Level Consistency Rule

- If any field in `field_authority_map` has `authority_class: "non-authoritative"`, the candidate must be classified `constructable-non-authoritative`.
- If any value-bearing field is absent from `field_authority_map`, the candidate must be classified `constructable-non-authoritative` (fail-closed default applies).
- A candidate classified `constructable-authoritative` must have all value-bearing fields present in `field_authority_map` with `authority_class: "authoritative"`.

### 2.4 No Inference Rule

- `authority_class` in the field map must be set explicitly by the producing layer at construction time.
- The construction gate must not infer authority class from the source class. The producing layer declares; the gate validates consistency.
- This prevents the gate from becoming an authority-granting mechanism.

---

## 3. Interaction with Candidate-Level `non_authoritative_marker` (WQ-169)

The `non_authoritative_marker` (WQ-117 §1, WQ-169) operates at the candidate level. The `field_authority_map` operates at the field level. Their interaction is as follows:

### 3.1 Upward Propagation (Field to Candidate)

If `field_authority_map` contains any entry with `authority_class: "non-authoritative"`:
- The candidate must carry `admissibility_class: "constructable-non-authoritative"`.
- The candidate must carry a `non_authoritative_marker` with:
  - `reason`: must reference the specific non-authoritative fields.
  - `usage_constraint`: `"context-only"`.
  - `source_of_unverifiability`: must be one of the enumerated reasons from WQ-117 §1.

This is a structural entailment: non-authoritative fields force the candidate-level marker. There is no override.

### 3.2 Downward Consistency (Candidate to Field)

If `non_authoritative_marker` is present (candidate is non-authoritative):
- At least one field in `field_authority_map` must have `authority_class: "non-authoritative"`, OR
- The candidate-level non-authority derives from a formation-context reason (e.g., `exploratory_reasoning`) that applies to the candidate as a whole rather than to individual fields.

If `non_authoritative_marker` is absent (candidate claims authoritative):
- No field in `field_authority_map` may have `authority_class: "non-authoritative"`.
- No value-bearing field may be absent from `field_authority_map` (fail-closed would make it non-authoritative).

### 3.3 Precedence

- Field-level authority is the ground truth. Candidate-level authority is derived from it.
- If there is a conflict (e.g., candidate claims authoritative but a field is non-authoritative), construction fails with `FIELD_CANDIDATE_AUTHORITY_CONFLICT`.
- The candidate-level marker may not override field-level authority in either direction.

---

## 4. Failure Modes

These failure modes extend WQ-117 §6. They are checked during validation step 10 of WQ-117 §9.

| Failure Mode | Trigger |
|---|---|
| `MISSING_FIELD_AUTHORITY_MAP` | `field_authority_map` is absent, null, or not a dict |
| `FIELD_AUTHORITY_DANGLING_REFERENCE` | `source_artifact_id` in a field entry does not exist in `source_artifacts[]` |
| `FIELD_AUTHORITY_CLASS_MISMATCH` | `source_class` in a field entry does not match `grounding_map` for that artifact |
| `FIELD_AUTHORITY_ILLEGAL_PROMOTION` | `authority_class: "authoritative"` on a field whose `source_class` is from WQ-117 §2.3 |
| `UNMARKED_NON_AUTHORITATIVE_FIELD` | Value-bearing field absent from `field_authority_map` on a candidate claiming `constructable-authoritative` (existing failure mode from WQ-117, now structurally enforced) |
| `FIELD_CANDIDATE_AUTHORITY_CONFLICT` | Candidate-level authority classification contradicts field-level authority evidence |
| `FIELD_AUTHORITY_INCOMPLETE_MAP` | `field_authority_map` is present but does not cover all value-bearing fields on a candidate claiming `constructable-authoritative` |

---

## 5. Enforcement Point

### 5.1 Construction Gate (Primary)

`CandidateConstructionGate` is the primary enforcement point. The following checks are added to the existing validation sequence (WQ-117 §9), inserted between current step 9 and step 10:

```
9a. Field authority map presence check
    -> field_authority_map present and is a dict? No -> MISSING_FIELD_AUTHORITY_MAP

9b. Field authority map consistency check
    -> For each entry in field_authority_map:
      - source_artifact_id in source_artifacts[]? No -> FIELD_AUTHORITY_DANGLING_REFERENCE
      - source_class matches grounding_map[source_artifact_id]? No -> FIELD_AUTHORITY_CLASS_MISMATCH
      - If source_class is §2.3: authority_class == "non-authoritative"? No -> FIELD_AUTHORITY_ILLEGAL_PROMOTION

9c. Field-candidate authority consistency check
    -> If admissibility_class == "constructable-authoritative":
      - All value-bearing fields in field_authority_map? No -> FIELD_AUTHORITY_INCOMPLETE_MAP
      - Any entry has authority_class "non-authoritative"? Yes -> FIELD_CANDIDATE_AUTHORITY_CONFLICT
    -> If admissibility_class == "constructable-non-authoritative":
      - non_authoritative_marker present? (already checked at step 9)
      - Marker reason references non-authoritative fields? (informational, not blocking)
```

Step 10 of WQ-117 §9 (`UNMARKED_NON_AUTHORITATIVE_FIELD`) is now structurally enforced by steps 9a-9c and may be simplified to delegate to the field authority map check.

### 5.2 Formation Gate (Not Required)

Formation gates operate on inputs, not on the candidate structure. Field authority tracking is a property of the constructed candidate, not of individual inputs. Therefore:

- Formation gates do not enforce `field_authority_map`.
- Formation gates continue to enforce input-level provenance and authority classification (WQ-112).
- The construction gate consumes the formation gate's output (classified inputs) and uses it to validate `field_authority_map` consistency.

### 5.3 No Post-Construction Enforcement

`field_authority_map` is immutable after construction. There is no mechanism to upgrade or downgrade field authority after the candidate is constructed. Authority changes require full re-construction (consistent with WQ-117 §7.2 migration boundary).

---

## 6. Exempt Fields

The following fields on `candidate_state` are structural metadata and do not require entries in `field_authority_map`:

- `candidate_id` — generated at construction time, not determined by a formation input.
- `formed_at` — system timestamp, not determined by a formation input.
- `formation_context` — session metadata, not a determined value.
- `field_authority_map` itself — the map does not track its own authority.
- Container objects that hold sub-fields but carry no value (e.g., `candidate_admissibility` as a container, `source_artifact_classes` as a container).

All other fields — including `candidate_admissibility.provenance.*`, `candidate_admissibility.freshness_marker`, `candidate_admissibility.admissibility_class`, and any domain-specific candidate fields — require entries.

---

## 7. Example

### 7.1 Authoritative Candidate with Complete Field Authority Map

```
candidate_state:
  candidate_id: "cand_20260406_001"
  formed_at: "2026-04-06T10:00:00Z"
  formation_context: "turn_12_task_reasoning"

  candidate_admissibility:
    provenance:
      source_id: "turn_12_task_reasoning"
      authority_class: "canonical"
      produced_at: "2026-04-06T10:00:00Z"
      canonical_state_at: "state_042"
      provenance_chain: []
    authority_context:
      actor_id: "claude"
      role: "system"
      capability_set: ["candidate_formation"]
      timestamp_t: "2026-04-06T10:00:00Z"
    source_artifacts: ["wq_item_174", "candidate_state_schema.md"]
    freshness_marker: "state_042"
    admissibility_class: "constructable-authoritative"

  source_artifact_classes:
    allowed_classes: ["work_queue_item", "canonical_artifact"]
    grounding_map:
      "wq_item_174": "work_queue_item"
      "candidate_state_schema.md": "canonical_artifact"

  field_authority_map:
    "candidate_admissibility.provenance.source_id":
      source_class: "work_queue_item"
      authority_class: "authoritative"
      source_artifact_id: "wq_item_174"
    "candidate_admissibility.provenance.authority_class":
      source_class: "canonical_artifact"
      authority_class: "authoritative"
      source_artifact_id: "candidate_state_schema.md"
    "candidate_admissibility.freshness_marker":
      source_class: "canonical_artifact"
      authority_class: "authoritative"
      source_artifact_id: "candidate_state_schema.md"
    # ... remaining value-bearing fields ...
```

### 7.2 Non-Authoritative Candidate with Mixed Field Authority

```
candidate_state:
  candidate_id: "cand_20260406_exp_001"
  formed_at: "2026-04-06T10:05:00Z"
  formation_context: "turn_13_exploratory"

  candidate_admissibility:
    # ... standard fields ...
    admissibility_class: "constructable-non-authoritative"

  source_artifact_classes:
    allowed_classes: ["canonical_artifact", "exploratory_reasoning_artifact"]
    grounding_map:
      "candidate_state_schema.md": "canonical_artifact"
      "exploration_artifact_007": "exploratory_reasoning_artifact"

  field_authority_map:
    "candidate_admissibility.provenance.source_id":
      source_class: "canonical_artifact"
      authority_class: "authoritative"
      source_artifact_id: "candidate_state_schema.md"
    "proposed_approach":
      source_class: "exploratory_reasoning_artifact"
      authority_class: "non-authoritative"
      source_artifact_id: "exploration_artifact_007"

  non_authoritative_marker:
    reason: "Field 'proposed_approach' determined by exploratory reasoning artifact"
    usage_constraint: "context-only"
    source_of_unverifiability: "exploratory_reasoning"
```

---

## 8. Engineering Constraints

Engineering must:

1. Add `field_authority_map` as a required top-level field on `candidate_state`. This is additive — no existing fields change.
2. Implement validation steps 9a, 9b, 9c as specified in §5.1, inserted into the existing `CandidateConstructionGate.validate()` sequence.
3. Add the failure mode constants from §4 to `construction_gates.py`.
4. Not infer `authority_class` from `source_class` — the producing layer must set both explicitly.
5. Not modify any files in `runtime/router/` or `runtime/admissibility/` beyond `construction_gates.py`.
6. Not modify existing candidate_state fields — `field_authority_map` is purely additive.
7. Treat `field_authority_map` as immutable after construction — no post-construction mutation API.

---

## 9. Testability Requirements

QA must validate:

1. Construction fails with `MISSING_FIELD_AUTHORITY_MAP` when `field_authority_map` is absent.
2. Construction fails with `FIELD_AUTHORITY_DANGLING_REFERENCE` when a field entry references an artifact not in `source_artifacts[]`.
3. Construction fails with `FIELD_AUTHORITY_CLASS_MISMATCH` when `source_class` contradicts `grounding_map`.
4. Construction fails with `FIELD_AUTHORITY_ILLEGAL_PROMOTION` when a non-authoritative source class is marked authoritative.
5. Construction fails with `FIELD_AUTHORITY_INCOMPLETE_MAP` when an authoritative candidate omits a value-bearing field from the map.
6. Construction fails with `FIELD_CANDIDATE_AUTHORITY_CONFLICT` when candidate-level and field-level authority contradict.
7. `UNMARKED_NON_AUTHORITATIVE_FIELD` (WQ-117) is now enforced structurally through the field authority map.
8. Authoritative candidates with complete, consistent field authority maps pass construction.
9. Non-authoritative candidates with mixed field authority and correct `non_authoritative_marker` pass construction.

---

## Authority

This document is the canonical definition for WQ-174.
It governs per-field authority tracking on all candidate_state construction.
Engineering must implement construction gate checks against §2 and §5 of this document.
QA must validate against §9 of this document.
This specification depends on WQ-117 (candidate_state_schema) and WQ-169 (non_authoritative_marker).
