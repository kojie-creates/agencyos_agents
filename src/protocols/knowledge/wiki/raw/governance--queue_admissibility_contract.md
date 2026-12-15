# Queue Admissibility Contract
# WQ-114 — Enforce admissibility on work queue inputs

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/governance/admissibility_invariant_extended.md (WQ-111 — foundational)
  canonical/governance/queue_rules.md

---

## Purpose

Define admissibility criteria and validation requirements that govern work queue items before they may hold `status: open` and become eligible for execution. Work queue items are influence-bearing state — they determine which work executes and therefore which direction system evolution takes. Inadmissible queue items must not reach `open` state.

This document extends `queue_rules.md`. It does not replace it.

---

## Governing Rule

> **A work item may only hold `status: open` if it satisfies all admissibility criteria defined in this document.**

Selection from the queue (per `queue_rules.md` §2) already operates on `status: open` items only. This document adds the upstream constraint: `status: open` itself is gated.

---

## 1. Admissibility Criteria for Work Queue Items

A work item must satisfy all of the following before it may be set to `status: open`:

### 1.1 Source Grounding
- The item must originate from an identifiable, non-speculative source.
- Valid sources: observed runtime friction, validated architectural gap, explicit governance finding, confirmed implementation dependency, or explicit user/system directive.
- Invalid sources: inferred trends, speculative extrapolation, derived-only reasoning without a grounded trigger event.
- Required field: `source` — a human-readable description of the originating event or finding.
- Failure mode: `ungrounded_item` — item present in queue with no identifiable source.

### 1.2 Completeness
- The item must contain all required fields before reaching `open` state:
  - `date` — when the item was created
  - `status` — must be `open`, `in_progress`, `closed`, or `blocked` (per `queue_rules.md` §3)
  - `priority` — explicit priority classification
  - `signal` — one of the canonical signal types
  - `primary_owner` — single named role
  - `goal` — a bounded objective statement
  - `success_criteria` — observable, verifiable completion conditions
  - `constraints` — actionable rules the owner must respect
  - `source` — originating event or finding (see §1.1)
- An item missing any required field must not be set to `status: open`.
- Failure mode: `incomplete_item` — item reaches `open` state with missing required fields.

### 1.3 Authority
- The item must not assert authority it does not have.
- An item derived entirely from summaries, wiki entries, or handoff packets — without grounding in canonical source artifacts — does not carry authority to direct system evolution.
- Required: if the item references canonical artifacts, those artifacts must exist and be resolvable.
- An item whose `goal` or `constraints` are contradicted by canonical source artifacts is inadmissible.
- Failure mode: `false_authority` — item reaches `open` state with claims contradicted by or unsupported by canonical sources.

---

## 2. Validation Requirements Before Open State

Before a work item transitions to `status: open`, the following checks must pass:

```
queue_admissibility_checks:
  1. source_present
     condition: item.source field is absent or empty
     result:    reject — item must not reach open state
     failure_mode: ungrounded_item

  2. required_fields_complete
     condition: any required field (see §1.2) is absent
     result:    reject — item must not reach open state
     failure_mode: incomplete_item

  3. canonical_references_resolvable
     condition: item references a canonical artifact that does not exist on disk
     result:    reject — item must not reach open state
     failure_mode: false_authority

  4. no_speculative_authority
     condition: item's goal or constraints are derived entirely from
                summaries, wiki entries, or handoff packets with no
                canonical grounding
     result:    reject — item must not reach open state
     failure_mode: false_authority

  5. signal_valid
     condition: item.signal is not one of the canonical signal types
     result:    reject — item must not reach open state
     failure_mode: incomplete_item
```

All five checks must pass. No partial admission. Any failure blocks `open` state.

---

## 3. Rules Preventing Speculative Queue Entries

The following item types must not appear in the queue as `status: open`:

| Prohibited Type | Rule |
|---|---|
| Speculative feature ideas without grounded trigger | No source event, no friction signal, no governance gap finding → not admissible |
| Derived-only items (from summaries or wiki only) | Derivation without canonical grounding → not admissible |
| Items whose goal contradicts a canonical artifact | Canonical artifacts take precedence → item must be corrected or removed |
| Duplicates of already-closed items | Re-opening a closed concern requires new grounded source, not re-assertion |
| Items with invented signal types | Only canonical signal types permitted (per queue_rules.md and role_handoff_schema) |

---

## 4. Handling Invalid or Blocked Items

Items that fail admissibility checks must be handled as follows:

- **Status: `blocked`** — item exists but cannot proceed until a specific dependency is resolved. The `blocked` status is set explicitly and the blocking reason must be stated in the item. A `blocked` item does not influence system evolution (it is not selectable per `queue_rules.md` §3).
- **Removal** — items that are ungrounded, speculative, or contradicted by canonical sources may be removed from the queue entirely. Removal is preferable to leaving an inadmissible item in place with `blocked` status, since a blocked item still occupies queue position.
- **No silent presence** — an inadmissible item must not remain in the queue with `status: open`. It must be moved to `blocked` or removed.

---

## 5. Failure Modes (Enumerated)

| Failure Mode | Description |
|---|---|
| `queue_contamination` | One or more inadmissible items hold `status: open` and influence queue selection |
| `speculative_drift` | The queue accumulates speculative items that redirect system evolution without grounded authority |
| `ungrounded_item` | Item reaches `open` state with no identifiable source event |
| `incomplete_item` | Item reaches `open` state with missing required fields |
| `false_authority` | Item asserts authority over system direction not supported by canonical artifacts |

---

## 6. Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `admissibility_invariant_extended.md` | Foundational invariant. §3.3 defines queue state as influence-bearing. This document specifies the enforcement mechanism for that state class. |
| `queue_rules.md` | Governs item selection. This document governs item admission to `open` state. Both required. `queue_rules.md` is not modified. |

---

## Constraints

- Do not allow queue entries without source grounding.
- Do not allow inferred or speculative work to appear as authoritative.
- All five admission checks must pass before `open` state is set.
- Invalid items must be `blocked` or removed — not silently retained.
- If violated → system evolution is driven by inadmissible inputs.

---

## Authority

This document is the canonical definition for WQ-114.
It extends `queue_rules.md` upstream by gating `open` state admission.
Product Steward owns queue state transitions and must apply these criteria before setting any item to `status: open`.
QA must validate: speculative items cannot reach `open` state, all five admission checks are enforced, inadmissible items are blocked or removed.
