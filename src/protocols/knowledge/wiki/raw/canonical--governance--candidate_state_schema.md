# Candidate State Schema
# WQ-117 — Define canonical candidate_state schema and allowed formations

Authority: innerlight_v_next/canonical/governance/
Derives from:
  canonical/governance/formation_admissibility_contract.md (WQ-116 §3.1 — base field set)
  canonical/governance/candidate_formation_admissibility.md (WQ-112 — formation input rules)
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational invariant)
  canonical/schemas/commit_bound_contract_v0_2.md (execution boundary)
  canonical/schemas/authority_context_contract.md (authority binding)

---

## Purpose

Define the canonical schema for candidate_state such that a candidate cannot be instantiated without:
- Explicit provenance grounding to a known source
- Binding to an authority_context
- Enumerated source artifact classes that ground the candidate
- A freshness marker tying the candidate to current canonical state
- An admissibility class that determines participation rights

Separate exploratory state from candidate_state structurally so that exploratory reasoning cannot accidentally acquire influence.

Define formation-time invalid conditions that make construction fail immediately, before any downstream routing or execution admission.

---

## Governing Rule

> **A candidate_state cannot be instantiated unless it carries all required fields from §3.1 of formation_admissibility_contract.md plus explicit enumeration of allowed source artifact classes, freshness binding, and admissibility classification. Missing any required field is a construction failure.**

---

## 1. Required Fields (Extension of WQ-116 §3.1)

Every candidate_state must carry the following fields at construction time. No field may be absent, null, empty, or defaulted.

```
candidate_state:
  # — Identity and Lifecycle —
  candidate_id:         string        # stable identifier for this candidate proposal
  formed_at:            ISO8601       # immutable timestamp of candidate construction
  formation_context:    string        # turn_id or session_id that produced this candidate

  # — Admissibility Structure (Required - from WQ-116 §3.1) —
  candidate_admissibility:
    provenance:
      source_id:          string      # identifier of producing artifact or turn
      authority_class:    string      # "canonical" | "derived" | "non-authoritative"
      produced_at:        ISO8601
      canonical_state_at: string      # canonical state identifier at production time
      provenance_chain:   list[dict]  # required for "derived"; empty array for "canonical"
                                      # each entry: { source_id: string, authority_class: string }
                                      # terminal entry authority_class must be "canonical" or "source"

    authority_context:    object      # see authority_context_contract.md
                                      # required fields: actor_id, role, capability_set, timestamp_t

    source_artifacts:     string[]    # list of artifact IDs grounding this candidate
                                      # empty array prohibited — at least one source required

    freshness_marker:     string      # canonical state identifier at formation time
                                      # must match current canonical state or candidate is stale

    admissibility_class:  string      # "constructable-authoritative" | "constructable-non-authoritative"

  # — Source Artifact Enumeration (New in WQ-117) —
  source_artifact_classes:
    allowed_classes:      string[]    # enumerated classes allowed to ground this candidate
                                      # see §2 for complete list of allowed classes

    grounding_map:        object      # artifact_id → artifact_class for all source_artifacts
                                      # must match allowed_classes; no unmapped artifacts

  # — Explicit Non-Authoritative Marking (if applicable) —
  non_authoritative_marker:           # required only if admissibility_class = "constructable-non-authoritative"
    reason:               string      # why this candidate cannot be verified as authoritative
    usage_constraint:     string      # literal value: "context-only"
    source_of_unverifiability: string # "unresolved_provenance" | "broken_chain" | "stale_input" |
                                      # "ambiguous_authority" | "exploratory_reasoning"
```

---

## 2. Allowed Source Artifact Classes

A candidate_state may only be grounded by source artifacts from this enumerated set. Any source artifact not in this list makes the candidate construction fail.

### 2.1 Canonical Sources (Authority-Bearing)

| Class | Description | Usage Rule |
|---|---|---|
| `canonical_event` | Event written to canonical_memory tier 1 or tier 3 | Direct formation input; no re-interpretation required |
| `canonical_artifact` | Artifact marked `authority_class: "canonical"` at write time | Direct formation input; source fully traceable |
| `work_queue_item` | Work item with `status: open` and complete admissibility fields | Grounds task-driven candidates; admissibility already verified |
| `resolved_entity_reference` | Entity resolved from canonical reference layer (projects, profiles, etc.) | Direct identity grounding; no ambiguity |

### 2.2 Derived Sources (Authority-Traceable)

| Class | Description | Usage Rule |
|---|---|---|
| `derived_decision_artifact` | Handoff packet or summary with intact provenance chain to canonical root | Permitted only if `provenance_chain` is complete and unbroken |
| `derived_knowledge_entry` | Knowledge layer entry with explicit canonical source provenance | Permitted only if source can be resolved and is not stale |
| `composite_artifact` | Artifact synthesized from multiple canonical or derived sources | Permitted only if all component sources are enumerated and traceable |

### 2.3 Non-Authoritative Sources (Context-Only)

| Class | Description | Usage Rule |
|---|---|---|
| `exploratory_reasoning_artifact` | Artifact marked `authority_class: "non-authoritative"` and `usage_constraint: "context-only"` | May be present in candidate formation context but may not determine any field of the candidate state |
| `signal_state` | Observed or inferred signal — scored, ranked, but not canonical | Must be marked as context; cannot anchor candidate decisions |
| `audit_context` | Information from audit_trace or observability layer | Context-only; explicitly non-influential; must not shape formation decisions |

### 2.4 Prohibited Source Classes

The following may not ground a candidate_state:

| Class | Reason |
|---|---|
| `implicit_context` | No explicit source marking or provenance — rejected at construction time |
| `ambient_authority` | Inferred from system state without explicit binding — rejected |
| `unclassified_artifact` | No `authority_class` field — rejected |
| `memory_without_admissibility_marker` | Memory retrieved without `memory_admissibility_marker` — rejected |
| `derived_summary_only` | Summary used as sole authority instead of resolving source — rejected |

---

## 3. Grounding Map Requirements

Every candidate_state must include a `grounding_map` that explicitly enumerates each source artifact and its class.

```
grounding_map:
  artifact_1_id: "canonical_event"              # explicit class assignment
  artifact_2_id: "derived_decision_artifact"    # explicit class assignment
  artifact_3_id: "exploratory_reasoning_artifact" # explicit class assignment (if present)
```

Rules:
- Every artifact in `source_artifacts[]` must have an entry in `grounding_map`.
- Every class in `grounding_map` must be listed in `allowed_classes[]`.
- No artifact may appear in `source_artifacts[]` without a corresponding `grounding_map` entry.
- If `grounding_map` is missing any artifact from `source_artifacts[]`, construction fails immediately with `MISSING_GROUNDING_DECLARATION`.

---

## 4. Freshness Binding

The `freshness_marker` field ties the candidate to the current canonical state at formation time.

Rules:
- `freshness_marker` must be set to the current canonical state identifier at the moment of candidate construction.
- If the candidate was formed against a prior canonical state and is being evaluated now, the freshness marker no longer matches the current canonical state.
- A candidate with a `freshness_marker` that does not match the current canonical state is stale and must be:
  - Rejected at the formation boundary with failure mode `STALE_FORMATION_INPUT`, or
  - Re-formed against the current canonical state (treated as a new candidate), or
  - Marked as expired and removed from evaluation.
- If `freshness_marker` is absent or null, construction fails immediately with `MISSING_FRESHNESS_MARKER`.

---

## 5. Authority Classification Rules

Every candidate must carry an explicit `admissibility_class` field. No candidate may be left in an indeterminate authority state.

### 5.1 Constructable-Authoritative

A candidate is constructable-authoritative if all of the following hold at construction time:

1. All required admissibility fields are present (§1).
2. All source artifacts are from classes in §2.1 or §2.2 (canonical or derived sources).
3. If derived sources are used, the provenance chain is complete and resolvable.
4. The `freshness_marker` matches the current canonical state.
5. No field value was determined by a non-authoritative input.
6. `authority_context` is fully populated and valid.

A constructable-authoritative candidate may:
- Cross the execution boundary.
- Participate in routing and scoring.
- Be used as a formation input for downstream candidates.
- Determine fields of work queue items.

A constructable-authoritative candidate may NOT:
- Carry `usage_constraint: "context-only"`.
- Carry `non_authoritative_marker`.

### 5.2 Constructable-Non-Authoritative

A candidate is constructable-non-authoritative if:

1. All required admissibility fields are present (§1).
2. The `non_authoritative_marker` is explicitly set with:
   - `reason`: a string explaining why authority cannot be verified
   - `usage_constraint`: literal value "context-only"
   - `source_of_unverifiability`: one of the enumerated reasons
3. At least one source artifact is from class §2.3 (non-authoritative).
4. OR: all source artifacts are from §2.1 or §2.2, but the candidate was formed during exploratory reasoning and is explicitly marked as non-authoritative by the producing layer.

A constructable-non-authoritative candidate may:
- Exist in the system as context.
- Inform formation of exploratory artifacts.
- Be observed and logged.

A constructable-non-authoritative candidate may NOT:
- Cross the execution boundary.
- Be routed as authoritative or as open work.
- Determine any field of an authoritative candidate.
- Participate in queue selection or routing.
- Be promoted to authoritative status without full re-construction.

### 5.3 Unconstructable (Rejection)

A candidate is unconstructable if any of the following hold:

- Any required field from §1 is absent, null, or empty.
- `admissibility_class` is absent, null, or not one of the two allowed values.
- `source_artifacts` is empty or absent.
- Any artifact in `source_artifacts` appears in `grounding_map` with a class from §2.4 (prohibited).
- Any artifact in `source_artifacts` is missing from `grounding_map`.
- Any artifact's class in `grounding_map` is not listed in `allowed_classes`.
- `authority_context` is missing or any of its required fields are absent.
- `freshness_marker` does not match the current canonical state.
- `admissibility_class = "constructable-non-authoritative"` but `non_authoritative_marker` is absent.
- A field value was determined by a non-authoritative input, but the field is not labeled as such.

Construction must fail immediately with a typed failure mode (§6). No partial construction. No auto-fill.

---

## 6. Formation-Time Invalid Conditions (Immediate Failure)

These conditions cause construction to fail immediately, before the candidate object is returned.

| Invalid Condition | Failure Mode | Trigger |
|---|---|---|
| Missing required admissibility field | `MISSING_ADMISSIBILITY_FIELD` | Any field in §1 absent or null |
| Missing authority classification | `MISSING_ADMISSIBILITY_CLASS` | `admissibility_class` absent or null |
| Empty source artifacts | `EMPTY_SOURCE_ARTIFACTS` | `source_artifacts` is empty array or absent |
| Missing grounding map | `MISSING_GROUNDING_MAP` | `grounding_map` object absent |
| Unmapped artifact | `UNMAPPED_SOURCE_ARTIFACT` | Artifact in `source_artifacts` has no `grounding_map` entry |
| Prohibited source class | `PROHIBITED_SOURCE_CLASS` | Artifact's class in `grounding_map` is from §2.4 |
| Disallowed source class | `DISALLOWED_SOURCE_CLASS` | Artifact's class in `grounding_map` not in `allowed_classes` |
| Stale freshness | `STALE_FRESHNESS_MARKER` | `freshness_marker` does not match current canonical state |
| Missing authority_context | `MISSING_AUTHORITY_CONTEXT` | `authority_context` absent or any required field missing |
| Non-authoritative field without marking | `UNMARKED_NON_AUTHORITATIVE_FIELD` | Field determined by non-authoritative input but not labeled |
| Non-authoritative marker without marking | `MISSING_NON_AUTHORITATIVE_MARKER` | `admissibility_class = "constructable-non-authoritative"` but marker absent |
| Broken provenance chain | `BROKEN_PROVENANCE_CHAIN` | `authority_class = "derived"` but provenance_chain is empty or unresolvable |
| Ambiguous authority | `IMPLICIT_AUTHORITY` | Authority classification missing or inferred (not explicit) |

---

## 7. Separation of Exploratory State from Candidate State

Exploratory reasoning artifacts are not candidate_state. They are explicitly non-authoritative and cannot accidentally acquire influence.

### 7.1 Exploratory Artifact Schema

Exploratory artifacts are a separate schema:

```
exploratory_reasoning_artifact:
  artifact_id:          string
  produced_at:          ISO8601
  authority_class:      string        # literal: "non-authoritative"
  usage_constraint:     string        # literal: "context-only"
  reason:               string        # "speculative", "hypothetical", "working draft", "analysis"
  formation_context:    string        # turn_id or session_id that produced this

  # — NO candidate_id, NO authority_context, NO freshness_marker —
  # — These fields are structurally absent, not optional —
```

### 7.2 Migration Boundary

Promoting an exploratory artifact to candidate_state requires explicit re-construction:

1. The exploratory artifact does NOT automatically become a candidate.
2. The producing layer must explicitly invoke candidate construction.
3. Candidate construction must verify all required fields (§1) are present or generated.
4. If any required field cannot be satisfied:
   - Construction fails with a typed failure mode.
   - The exploratory artifact remains exploratory.
   - No partial upgrade occurs.
5. If all required fields can be satisfied, a new candidate_state object is created (not a mutation of the artifact).

The migration is not a transformation or annotation. It is a full re-construction against current canonical state.

Rules:
- Exploratory artifacts may not carry `candidate_id`, `authority_context`, or `freshness_marker`.
- If an exploratory artifact receives these fields, it has crossed the migration boundary and is no longer exploratory.
- No in-place field addition to exploratory artifacts converts them to candidates.
- The two structures are distinct and separately constructable.

---

## 8. Non-Authoritative Exploratory State in Candidates

If a candidate's source includes exploratory reasoning (from §2.3 classes), the candidate must explicitly mark non-authoritative fields:

```
candidate_state:
  ...all required fields from §1...

  candidate_field_1: "value_from_canonical_source"
  # ↑ No marking needed; source is canonical or derived

  candidate_field_2: "value_from_exploratory_context"
  field_2_source_class: "exploratory_reasoning_artifact"    # explicit marking
  field_2_authority: "non-authoritative"                     # explicit marking
  # ↑ Both markings required; this field cannot determine downstream behavior
```

Rules:
- If a candidate uses exploratory context, only fields whose values come from non-exploratory sources are authoritative.
- Fields determined by exploratory context must be labeled with both:
  - The source artifact class it came from (§2.3).
  - An explicit authority marking.
- A candidate containing any field determined by a non-authoritative source must be classified as `constructable-non-authoritative` (§5.2).
- A candidate classified as `constructable-authoritative` must not contain any field determined by a non-authoritative source.

---

## 9. Validation Sequence at Construction Time

Construction proceeds in this order. If any step fails, construction halts and returns a typed failure mode.

```
1. Field presence check (§1)
   → All required fields present? No → MISSING_ADMISSIBILITY_FIELD

2. Admissibility class validity (§5)
   → admissibility_class in ["constructable-authoritative", "constructable-non-authoritative"]?
      No → MISSING_ADMISSIBILITY_CLASS

3. Source artifacts check (§1)
   → source_artifacts non-empty? No → EMPTY_SOURCE_ARTIFACTS

4. Grounding map completeness (§3)
   → For each artifact in source_artifacts: in grounding_map? No → UNMAPPED_SOURCE_ARTIFACT

5. Source class validation (§3)
   → For each class in grounding_map:
     - In allowed_classes? No → DISALLOWED_SOURCE_CLASS
     - Not in prohibited list (§2.4)? No → PROHIBITED_SOURCE_CLASS

6. Authority context validation (from authority_context_contract.md)
   → authority_context present and all fields valid? No → MISSING_AUTHORITY_CONTEXT

7. Freshness check (§4)
   → freshness_marker matches current canonical state? No → STALE_FRESHNESS_MARKER

8. Provenance chain validation (§1)
   → If authority_class = "derived": provenance_chain non-empty and resolvable?
      No → BROKEN_PROVENANCE_CHAIN

9. Non-authoritative marking check (§5.2)
   → If admissibility_class = "constructable-non-authoritative": non_authoritative_marker present?
      No → MISSING_NON_AUTHORITATIVE_MARKER

10. Non-authoritative field tracking (§8)
    → For each field sourced from non-authoritative input:
      - Field marked with source class? No → UNMARKED_NON_AUTHORITATIVE_FIELD
      - Candidate marked constructable-non-authoritative? No → INVALID_FIELD_AUTHORITY_MISMATCH

11. Success
    → candidate_state object returned to caller with all fields populated
```

---

## 10. Examples

### Example 1: Constructable-Authoritative Candidate

```
candidate_state:
  candidate_id: "cand_20250405_001"
  formed_at: "2025-04-05T14:30:00Z"
  formation_context: "turn_5_arch_reasoning"

  candidate_admissibility:
    provenance:
      source_id: "turn_5_arch_reasoning"
      authority_class: "canonical"
      produced_at: "2025-04-05T14:30:00Z"
      canonical_state_at: "state_004_wq117_merged"
      provenance_chain: []

    authority_context:
      actor_id: "claude"
      role: "system"
      capability_set: ["candidate_formation", "schema_definition"]
      timestamp_t: "2025-04-05T14:30:00Z"

    source_artifacts: ["formation_admissibility_contract.md", "authority_context_contract.md"]
    freshness_marker: "state_004_wq117_merged"
    admissibility_class: "constructable-authoritative"

  source_artifact_classes:
    allowed_classes: ["canonical_artifact", "canonical_event"]
    grounding_map:
      "formation_admissibility_contract.md": "canonical_artifact"
      "authority_context_contract.md": "canonical_artifact"

  # No non_authoritative_marker (this is authoritative)
```

Validation: All checks pass. Candidate is constructable and may cross execution boundary.

### Example 2: Constructable-Non-Authoritative Candidate (Exploratory Reasoning)

```
candidate_state:
  candidate_id: "cand_20250405_exp_001"
  formed_at: "2025-04-05T14:35:00Z"
  formation_context: "turn_6_exploratory_analysis"

  candidate_admissibility:
    provenance:
      source_id: "turn_6_exploratory_analysis"
      authority_class: "non-authoritative"
      produced_at: "2025-04-05T14:35:00Z"
      canonical_state_at: "state_004_wq117_merged"
      provenance_chain: []

    authority_context:
      actor_id: "claude"
      role: "system"
      capability_set: ["candidate_formation"]
      timestamp_t: "2025-04-05T14:35:00Z"

    source_artifacts: ["candidate_state_schema.md", "schema_analysis_artifact_001"]
    freshness_marker: "state_004_wq117_merged"
    admissibility_class: "constructable-non-authoritative"

  source_artifact_classes:
    allowed_classes: ["canonical_artifact", "exploratory_reasoning_artifact"]
    grounding_map:
      "candidate_state_schema.md": "canonical_artifact"
      "schema_analysis_artifact_001": "exploratory_reasoning_artifact"

  non_authoritative_marker:
    reason: "Candidate includes exploratory analysis not grounded in verification"
    usage_constraint: "context-only"
    source_of_unverifiability: "exploratory_reasoning"
```

Validation: All checks pass. Candidate is constructable but marked non-authoritative. May not cross execution boundary.

### Example 3: Unconstructable Candidate (Missing Authority Context)

```
candidate_state:
  candidate_id: "cand_20250405_bad_001"
  formed_at: "2025-04-05T14:40:00Z"
  formation_context: "turn_7_inference"

  candidate_admissibility:
    provenance:
      source_id: "turn_7_inference"
      authority_class: "canonical"
      produced_at: "2025-04-05T14:40:00Z"
      canonical_state_at: "state_004_wq117_merged"
      provenance_chain: []

    # authority_context: ABSENT — required field missing

    source_artifacts: ["work_queue.md"]
    freshness_marker: "state_004_wq117_merged"
    admissibility_class: "constructable-authoritative"
```

Construction fails immediately with: `MISSING_AUTHORITY_CONTEXT — candidate proposal lacks required authority binding`

No partial candidate object is returned. The failure is reported to the caller before any downstream use.

---

## 11. Implementation Requirements

Engineering must:

1. Implement construction-time checks for all fields in §1 before returning a candidate object.
2. Implement the validation sequence in §9 in the specified order.
3. Return typed failure modes (§6) for any validation failure — not exceptions, not None, not partial objects.
4. Prevent construction from proceeding past any validation failure.
5. Implement the grounding_map structure with enforcement that all source artifacts are mapped.
6. Enforce that candidates classified as `constructable-authoritative` do not contain fields determined by non-authoritative inputs.
7. Preserve the structural separation of exploratory_reasoning_artifact and candidate_state — do not allow in-place mutation of exploratory artifacts into candidates.
8. Ensure the migration boundary (§7.2) requires explicit re-construction, not transformation.

---

## 12. Testability Requirements

QA must validate:

1. Candidate construction fails when any required field from §1 is absent.
2. Candidate construction fails when any source artifact is not in the allowed_classes enumeration.
3. Candidate construction fails when grounding_map is incomplete (missing artifact).
4. Candidate construction fails when admissibility_class is not one of the two allowed values.
5. Candidate construction fails when authority_context is absent or incomplete.
6. Candidate construction fails when freshness_marker does not match current canonical state.
7. Constructable-authoritative candidates do not carry non_authoritative_marker.
8. Constructable-non-authoritative candidates carry non_authoritative_marker with all required fields.
9. Exploratory artifacts cannot be promoted to candidates without full re-construction.
10. Fields determined by non-authoritative sources are explicitly marked and prevent the candidate from being classified as authoritative.
11. Each typed failure mode (§6) is produced by the corresponding invalid condition.

---

## Constraints

- Do not allow ambient authority or implied provenance (violates WQ-116).
- Do not allow derived summaries alone to ground candidate_state (violates WQ-112).
- Do not collapse exploratory state and candidate_state into one structure (violates separation).
- Schema must be implementable without downstream inference (all decisions made at construction time).
- Must extend §3.1 of formation_admissibility_contract.md without contradicting it.
- No field may be optional without explicit conditional rule.
- All required fields must be present at construction time, not inferred later.

---

## Authority

This document is the canonical definition for WQ-117.
It specifies the canonical_state_schema for all candidate_state construction.
Engineering must implement construction gates against §1 and §9 of this document.
QA must validate against §12 of this document.
This schema is required by WQ-118 (queue_admissibility_schema) and WQ-119 (derived_artifact_schema).
Runtime Truth Keeper must confirm this schema is implemented before WQ-120 (integration validation) begins.
