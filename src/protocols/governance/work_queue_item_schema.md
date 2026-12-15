# Work Queue Item Schema
# WQ-119 — Define constructable work queue item schema with admission-time grounding

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/formation_admissibility_contract.md (WQ-116 — §3.3)
  canonical/governance/queue_admissibility_contract.md (WQ-114 — upstream enforcement)
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational)
  canonical/governance/queue_rules.md (item selection and status)

---

## Purpose

Define the canonical schema for work_queue items with explicit structural gates preventing
ungrounded, speculative, or source-less work from reaching `status: open`. Incomplete items
are structurally prevented from becoming executable. This document makes unconstructable
open-state shapes impossible to represent.

---

## Governing Rule

> **A work_queue item may only be constructed with `status: open` if all required admissibility
> fields are present at construction time. Missing required fields make the item unconstructable
> as an open item. Structurally incomplete items are draft records only and cannot influence
> queue selection.**

---

## 1. Constructable Open-State Work Item Schema

A work_queue item holding `status: open` MUST carry the following fields at construction time.
All fields are required. Missing any field makes the item unconstructable as an open item.

### 1.1 Core Identity Fields

```yaml
id:                 string              # unique item identifier (required)
date:               ISO8601             # creation timestamp (required)
status:             "open"              # MUST be "open" for this schema (required)
                                        # valid values: "open" | "in_progress" | "closed" | "blocked"
                                        # other status values may use simplified schema (see §2)
```

### 1.2 Sourcing and Admissibility Fields

```yaml
source:             string              # originating event or finding
                                        # must be non-speculative, human-readable
                                        # examples:
                                        #   "observed runtime friction in session 14"
                                        #   "governance gap identified in WQ-114 audit"
                                        #   "explicit user request from Product Steward"
                                        # invalid: "derived from wiki", "inferred from patterns"
                                        # (required for status: open)

admissibility_basis: string             # why this item is admissible
                                        # must reference the source and explain authority
                                        # must be traceable to canonical or validated source
                                        # examples:
                                        #   "blocking issue in three separate runs (refs: S14, S15, S18)"
                                        #   "gaps documented in WQ-114 compliance audit"
                                        #   "explicit directional request from Steward on 2026-04-05"
                                        # (required for status: open)
```

### 1.3 Ownership and Signal Fields

```yaml
primary_owner:      string              # single named role responsible for execution
                                        # must be a defined role from role_descriptions.md
                                        # examples: "Architect", "Engineering", "Product Steward"
                                        # (required for status: open)

signal:             string              # canonical signal type that triggered this item
                                        # must be one of:
                                        #   - "structural_design"
                                        #   - "implementation"
                                        #   - "validation"
                                        #   - "resolution"
                                        # (required for status: open)
```

### 1.4 Work Specification Fields

```yaml
priority:           string              # explicit priority classification
                                        # must be one of: "P0" | "P1" | "P2" | "P3"
                                        # (required for status: open)

goal:               string              # bounded objective statement
                                        # must be:
                                        #   - actionable and specific
                                        #   - achievable within defined constraints
                                        #   - not speculative or exploratory
                                        # examples:
                                        #   "implement admissibility checks in queue layer"
                                        #   "audit current queue for inadmissible items"
                                        # (required for status: open)

success_criteria:   string[]            # observable, verifiable completion conditions
                                        # each criterion must be:
                                        #   - testable without interpretation
                                        #   - scoped to the goal
                                        #   - independently verifiable
                                        # examples:
                                        #   "schema file exists at canonical/governance/work_queue_item_schema.md"
                                        #   "all items in work_queue.md have admissibility_basis field"
                                        # (required for status: open)

constraints:        string[]            # actionable rules the owner must respect
                                        # each constraint must be:
                                        #   - enforceable by the owner
                                        #   - grounded in existing governance or architecture
                                        #   - not aspirational
                                        # examples:
                                        #   "do not weaken the execution boundary in commit_bound_contract_v0_2.md"
                                        #   "must extend §3.3 of formation_admissibility_contract.md"
                                        # (required for status: open)
```

### 1.5 Metadata Fields

```yaml
supporting_roles:   string[]            # roles that contribute to execution (optional)
                                        # examples: ["QA Tester", "Engineering"]

notes:              string              # context or clarifications (optional)
                                        # must not contain source grounding or admissibility reasoning
                                        # (that belongs in admissibility_basis)
```

---

## 2. Draft Work Item Schema

Items that do not satisfy all required fields in §1 MUST be stored as draft records, not as
`status: open` items. Draft items are structurally prevented from reaching queue selection.

### 2.1 Draft Item Structure

```yaml
id:                 string              # unique item identifier
date:               ISO8601             # creation timestamp
status:             "draft"             # MUST be "draft" for incomplete items
                                        # draft items cannot be selected or executed

# Any subset of fields from §1 may be present
# missing required fields are allowed in draft status
goal:               string              # (optional in draft)
signal:             string              # (optional in draft)
source:             string              # (optional in draft)
admissibility_basis: string             # (optional in draft)
# ... other fields from §1.4 may be present or absent

# Additional metadata for draft tracking
status_reason:      string              # why this is a draft
                                        # examples:
                                        #   "waiting for source event confirmation"
                                        #   "goal requires further scoping"
                                        #   "blocked on WQ-111 completion"
                                        # (optional)

promotion_path:     string              # what fields are needed to promote to open
                                        # (optional — auto-generated or manual)
```

### 2.2 Draft-to-Open Promotion Rules

A draft item may be promoted to `status: open` only if:

1. All required fields from §1 are now present.
2. The promotion is explicit (not automatic or inferred).
3. A new constructor call is made with all required fields.
4. The item is re-validated against §1 requirements.

Promotion is not a field addition or status mutation. It is explicit re-construction with all
required fields present.

---

## 3. Speculative Item Storage (Non-Queue)

Speculative ideas, exploratory work, and unvalidated concepts must not be stored in `work_queue.md`.
They belong in a separate storage layer (`ideas.md` or equivalent) outside the execution queue.

### 3.1 Speculative Item Record Structure

```yaml
id:                 string              # unique identifier for tracking
date:               ISO8601             # when the idea was captured
idea_summary:       string              # brief description of the concept
origin:             string              # where it came from
                                        # examples:
                                        #   "exploratory reasoning in session 23"
                                        #   "wiki suggestion from team discussions"
                                        #   "inferred pattern from session analysis"

status:             "speculative"       # explicit non-queue marker

authority_class:    "non-authoritative" # required field — prevents queue influence
usage_constraint:   "context-only"      # required field — prevents formation input

# Related items (optional)
related_wq_items:   string[]            # references to related queue items
related_friction:   string[]            # friction signals it might address
blocked_on:         string[]            # work that must complete first

notes:              string              # capture reasoning and context
```

### 3.2 Speculative Storage Location

- File: `/canonical/governance/speculative_ideas.md` or equivalent
- Not integrated into `work_queue.md`
- Not subject to queue admission checks
- Not selectable for execution
- May be reviewed periodically by Product Steward for promotion to draft or open items

### 3.3 Promoting Speculative to Executable

To move a speculative item to the execution queue:

1. Product Steward receives the item.
2. A real source event or friction signal is identified (not speculative reasoning).
3. Item is constructed as a draft with `status: draft` in `work_queue.md`.
4. Required admissibility fields are filled.
5. Item is promoted to `status: open` via explicit re-construction.
6. Speculative record may be archived or removed.

---

## 4. Invalid Open-State Shapes (Unconstructable)

The following item shapes are unconstructable as `status: open` items. Attempting to construct
them must return a typed failure (see §5).

| Invalid Shape | Reason | Failure Mode |
|---|---|---|
| Item missing `source` field | No grounding — cannot trace to event | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `admissibility_basis` field | No authority explanation | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `goal` field | No bounded objective | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `success_criteria` field | No verifiable completion | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `constraints` field | No enforceability frame | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `signal` field | No canonical signal type | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `primary_owner` field | No named responsibility | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item missing `priority` field | No priority classification | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item with `signal` not in canonical list | Invalid signal | `UNCONSTRUCTABLE_OPEN_ITEM` |
| Item with `source` describing speculation | Ungrounded origin | `MISSING_SOURCE_GROUNDING` |
| Item with `admissibility_basis` referencing only wiki or derived content | No canonical grounding | `MISSING_SOURCE_GROUNDING` |
| Item with `primary_owner` not in role_descriptions.md | Invalid role | `UNCONSTRUCTABLE_OPEN_ITEM` |

---

## 5. Construction-Time Failure Modes

Attempting to construct an item with `status: open` that violates §4 MUST return one of these
typed failures. No silent creation. No partial objects. No deferral to validation.

| Failure Type | Condition | Returned By |
|---|---|---|
| `UNCONSTRUCTABLE_OPEN_ITEM` | Any required field absent at construction time | queue item constructor |
| `MISSING_SOURCE_GROUNDING` | `source` field absent or contains speculative language | queue item constructor |
| `MISSING_ADMISSIBILITY_BASIS` | `admissibility_basis` field absent or unresolvable | queue item constructor |
| `INVALID_SIGNAL` | `signal` not in canonical list | queue item constructor |
| `INVALID_OWNER` | `primary_owner` not in role_descriptions.md | queue item constructor |
| `INVALID_STATUS_FOR_SCHEMA` | Attempting to construct `status: open` with incomplete fields; should be `status: draft` | queue item constructor |

---

## 6. Schema Enforcement Points

This schema must be enforced at:

### 6.1 At Write Time

When a queue item is persisted to `work_queue.md`:
- If `status: open` is set, all fields in §1 are validated.
- If any required field is missing, construction fails with typed failure.
- Draft items (`status: draft`) skip this validation.

### 6.2 At Selection Time

When `queue_rules.md` §2 selects the first `status: open` item:
- Item structure is guaranteed to match §1 (because it passed construction).
- No downstream validation is required.
- Item is guaranteed to have source grounding and admissibility basis.

### 6.3 At Promotion Time

When a draft item is promoted to `status: open`:
- All required fields are present.
- A new constructor call is made.
- Fields are re-validated against §1.
- Promotion succeeds or fails with typed failure — no in-place mutation.

---

## 7. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `formation_admissibility_contract.md` (WQ-116 §3.3) | This document implements the work_queue_item requirements from §3.3. All required fields are drawn from that section. Construction-time enforcement is required by §3.3. |
| `queue_admissibility_contract.md` (WQ-114) | This document encodes the five admission checks (§2) into schema structure. Items satisfying this schema automatically pass WQ-114 checks. |
| `admissibility_invariant_extended.md` (WQ-111 §3.3) | This document prevents queue contamination by making inadmissible items unconstructable at open state. |
| `queue_rules.md` | This document does not modify §2 (selection) or §3 (status values). It adds the requirement that items reaching `status: open` must satisfy this schema. |

---

## 8. Implementation Requirements

Engineering must:

1. Implement the schema structure in code or language-specific serialization.
2. Add a constructor for `open` status items that validates all required fields in §1.
3. Return typed failures (§5) on missing fields — not exceptions or silent defaults.
4. Ensure `draft` status items skip open-state validation.
5. Ensure promotion from draft to open re-validates all required fields.
6. Prevent `status: open` items from being stored without satisfying this schema.
7. Prevent speculative items in `work_queue.md` by enforcing `source` and `admissibility_basis`.

---

## 9. Testability Requirements

QA must validate:

1. Constructing an `open` item without each required field (in §1) fails with `UNCONSTRUCTABLE_OPEN_ITEM`.
2. Constructing an `open` item with speculative `source` fails with `MISSING_SOURCE_GROUNDING`.
3. Constructing a `draft` item with missing required fields succeeds.
4. Promoting a `draft` item to `open` without filling required fields fails.
5. Promoting a `draft` item with all required fields filled succeeds.
6. Items in `work_queue.md` with `status: open` all carry source grounding and admissibility basis.
7. No speculative items appear in `work_queue.md` as `status: open`.
8. Speculative items in `speculative_ideas.md` carry `authority_class: "non-authoritative"`.

---

## Constraints

- Do not allow `status: open` items without all required fields in §1.
- Do not allow speculative items to be representable as `status: open`.
- Do not treat missing grounding as a soft warning — make it a construction failure.
- Do not collapse draft and open schemas — they must be structurally distinct.
- Do not auto-fill missing required fields.
- Do not defer admissibility checks to selection time — enforce at construction.
- Do not store speculative work in `work_queue.md`.
- Must extend WQ-116 §3.3 — do not contradict it.
- If violated → ungrounded or speculative items can reach `open` state and influence queue selection.

---

## Authority

This document is the canonical definition for WQ-119.
It specifies the constructable schema for work_queue items with `status: open`.
Engineering must implement construction gates enforcing §1, §4, and §5.
QA must validate against §9.
Product Steward owns queue state transitions and must apply this schema before assigning any item to `status: open`.
Runtime Truth Keeper must confirm alignment with WQ-116 §3.3, WQ-114, and WQ-111 §3.3 before execution.
