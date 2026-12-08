# Feature Lock Declaration
# WQ-UNI-237 — OBEXGATE Feature Lock (Effective 2026-04-15)

Authority: context/governance/
Relates to:
  context/governance/system_design_invariants.md (Invariant 1, 3)
  context/work_queue_item_schema.md (WQ-119)
  team/handoffs/WQ-UNI-237_architect_design.md (canonical design record)

Effective Date: 2026-04-15

---

## Governing Rule

> **Effective 2026-04-15, OBEXGATE enters feature lock: no new feature tickets
> may be opened. Exceptions are explicitly enumerated. Any ticket claiming a
> post-lock feature must receive written approval from both the Product Steward
> and the Architect, with documented rationale, before it may enter the work
> queue. This lock remains in effect until explicitly lifted by a new WQ item.**

---

## 1. What Is Locked

The feature lock prohibits the creation of new work queue items with
`category=feature` where the feature has not been implemented as of 2026-04-15.

Specifically prohibited after 2026-04-15:
- New feature tickets for functionality not shipped by that date.
- New tickets expanding the scope of existing features beyond their
  WQ-UNI-217-specified tier boundaries.
- New tickets adding new external surface integrations not already in scope.
- New tickets introducing new EU AI Act article coverage beyond what is
  closed at launch.

The lock applies to the work queue only. Implementation of already-approved
features continues without restriction.

---

## 2. Exempt Items

The following categories are exempt from the feature lock and may be created
without the post-lock approval protocol:

| Exemption Category | Definition | Examples |
|---|---|---|
| P0 Integrity Requirements | Work required to maintain the security, safety, or legal compliance of the system at a Tier-1 (non-exceptionable) level | Fixes to T1 enforcement logic, emergency security patches, EU AI Act Tier-1 violation remediation |
| Bug Fixes | Corrections to existing shipped functionality that produces incorrect behavior | Runtime errors, incorrect enforcement decisions, data corruption, broken integrations |
| UX Improvements for Lisa Session | Targeted improvements to the user experience for the Lisa evaluation session (2026-04-20) | UI copy corrections, flow improvements, accessibility fixes for WCAG compliance |
| Infrastructure Necessities | Work required to keep the system operational at its current functional level | Dependency updates, deployment infrastructure, CI/CD pipeline corrections |
| Pre-Launch Gate Completion | Work to close remaining pre-launch gates (WQ-UNI-190, 191, 192, 184, 189) | Implementation work on already-approved designs |

---

## 3. Post-Lock Feature Proposal Protocol

Any team member who identifies a need for a new feature after the lock date
must follow this protocol:

### 3.1 Step 1 - Proposal Document

The proposer writes a brief proposal (1-2 pages) covering:
- **What:** The feature being proposed, with enough specificity to evaluate scope.
- **Why:** The business, compliance, or user-experience rationale.
- **Why now:** Why this feature could not have been proposed before the lock.
- **Scope estimate:** Rough effort estimate (S/M/L/XL).
- **Risk of not doing it:** What happens if this is deferred past launch.

### 3.2 Step 2 - Dual Approval Gate

The proposal is submitted to BOTH:
- **Product Steward:** For business and prioritization approval.
- **Architect:** For structural and architectural approval.

Both approvals are required. A single approver's approval is insufficient.
The proposal must be approved in writing (email, Slack thread, or document
comment - not verbal).

### 3.3 Step 3 - Rationale Documented

The approved proposal and its approvals are attached to the resulting WQ item
as a justification record. The WQ item must include:
```
approval_record:
  product_steward_approved: true
  architect_approved: true
  approval_date: "[ISO8601 date]"
  rationale_summary: "[2-3 sentence summary of why this exception was granted]"
```

Without this record, the WQ item is not eligible for Engineering assignment.

### 3.4 Step 4 - Ticket Creation

Once dual approval is documented, the WQ item is created with the
`category=feature` and the `approval_record` fields populated. The ticket
enters the normal work queue lifecycle.

### 3.5 What Does NOT Trigger This Protocol

The following do NOT require the dual approval gate:
- Tier upgrades (existing feature, higher tier): treated as a bug fix or
  UX improvement depending on context.
- New content pages (docs, marketing): not a software feature.
- Infrastructure scaling (new deployment region): infrastructure necessity.
- Third-party dependency updates: infrastructure necessity.

---

## 4. Feature Lock Enforcement

### 4.1 Work Queue Gate

The Supabase work queue schema enforces:
- New tickets with `category=feature` submitted after 2026-04-15 must have
  a non-null `approval_record` field.
- Tickets missing this field are flagged via `feature_lock_flag` in metadata
  for Product Steward review before entering active queue.

### 4.2 Role Responsibilities

| Role | Responsibility |
|---|---|
| Product Steward | May approve post-lock feature proposals (one of two required approvers). Must not create feature tickets without Architect approval. |
| Architect | Must approve post-lock feature proposals (one of two required approvers). Must not route feature tickets without Product Steward approval. |
| Engineering | Must not begin implementation on a feature ticket created after 2026-04-15 that lacks the `approval_record`. Must return to Product Steward for correction. |
| QA Tester | Must validate that the `approval_record` is present on any feature ticket created after 2026-04-15. |

---

## 5. Schema Fields

The following fields support feature lock enforcement in the tickets table:

| Field | Type | Description |
|---|---|---|
| category | text | Ticket category: feature, bug_fix, p0_integrity, ux_improvement, infrastructure, prelaunch_gate |
| approval_record | jsonb | Required for category=feature after 2026-04-15. Must contain product_steward_approved, architect_approved, approval_date, rationale_summary |

---

## 6. Relationship to System Design Invariants

| Invariant | Applied Here |
|---|---|
| Invariant 1: Null Is a Construction Failure | Missing `approval_record` on post-lock feature tickets is a construction failure - ticket is not valid |
| Invariant 3: Detection Failure Is Fail-Closed | Tickets lacking required approval are blocked from the queue, not passed through |

---

## 7. Cross-References

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-246 | Commercial infrastructure spec; references feature lock as precondition |
| WQ-UNI-217 | Tier routing; feature lock does not modify tier boundaries |
| WQ-UNI-189 | Capability narrative reconciliation (pre-launch gate) - already closed |

---

## 8. Authority

This document is the canonical feature lock declaration for OBEXGATE.
It defines what is locked, what is exempt, and how exceptions are approved.

- **Architect** owns this document and the approval protocol defined herein.
- **Product Steward** is a required approver for all post-lock feature exceptions.
- **Engineering** must not implement tickets that bypass the approval gate.
- **QA Tester** must verify the gate is enforced.

No changes to this document may be made without a new WQ item.

---

## 9. Feature Lock Lift — WQ-UNI-3121 (2026-04-30 → 2026-05-06)

**Lift effective:** 2026-04-30 to 2026-05-06 (inclusive).
**Authorizing ticket:** WQ-UNI-3121 (Product Steward + Architect, Kojie).

### 9.1 Rationale

Analysis revealed v1 launch items claimed but not wired. Sub-tickets 3020-A,
3022-A, 3112, 3116 and sibling corrections complete stated v1 scope — they are
not new feature surface. Lift is time-bounded to avoid indefinite scope creep.

### 9.2 Permitted Work

During the lift window, the following categories may enter the work queue:

- All 14 tickets open as of 2026-04-30
- PRISM C-suite v2 decomposition + implementation (from 3020-A)
- PRISM Regulatory v2 decomposition + implementation (from 3022-A)
- Framework article update mechanism (WQ-UNI-3122)
- Add regulatory framework via UI (WQ-UNI-3123)
- Deployment strategy work (WQ-UNI-461, 462, 463)
- Sub-tickets created from the above

### 9.3 Still Locked

- New product lines beyond OBEXGATE/InnerLight/PRISM/EVF/Witness tetrad
- New regulatory frameworks beyond current mapped set
- Post-v1 architectural layers (federated deployment, multi-tenancy deployment)
- New archetypes or governance dimensions beyond locked sets
- Anything unrelated to v1 launch readiness

### 9.4 Auto-Reactivation

On **2026-05-07**, §9 is struck and feature lock returns to full force under
§1-§8. Any incomplete items require a fresh exception under §3 protocol.