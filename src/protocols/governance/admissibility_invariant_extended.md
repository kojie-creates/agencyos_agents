# Extended Admissibility Invariant
# WQ-111 — Extend admissibility invariant to all influence-bearing state

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/schemas/commit_bound_contract_v0_2.md (Execution Boundary — primary)
  canonical/schemas/memory_separation_contract.md
  canonical/schemas/authority_context_contract.md
  canonical/schemas/boundary_topology.md
  canonical/governance/outcome_boundary.md
  canonical/governance/queue_rules.md

---

## Governing Invariant (Extended)

> **No state that can influence execution may do so unless it is admissible or explicitly marked non-authoritative.**

This extends the commit-bound invariant from `commit_bound_contract_v0_2.md`, which governs the execution boundary, to cover all upstream state that can influence whether a candidate is formed, evaluated, or executed.

The execution boundary is not weakened. This document adds an upstream enforcement layer — not a replacement.

---

## 1. Scope of Influence-Bearing State

The following state classes are **influence-bearing** — they can shape candidate formation, routing, scoring, or execution:

| State Class | Examples | Governed By |
|---|---|---|
| `memory_state` | canonical_memory events, retrieved context | memory_separation_contract.md + this document |
| `knowledge_state` | knowledge layer entries used in reasoning or candidate formation | this document |
| `queue_state` | work_queue.md items with `status: open` | queue_rules.md + this document |
| `derived_artifact_state` | summaries, wiki entries, handoff packets used as inputs | this document |
| `candidate_state` | formed proposals entering the execution boundary | commit_bound_contract_v0_2.md |

The following state classes are **non-influential by definition**:

| State Class | Examples | Rule |
|---|---|---|
| `audit_trace_state` | audit_trace.jsonl entries | non_influential: true — must never drive behavior (memory_separation_contract.md) |
| `signal_state` | scored, observed, or inferred signals | informational only — must not imply commit eligibility (commit_bound_contract_v0_2.md) |
| `debug_state` | /debug output, observability artifacts | read-only observability — must not re-enter execution pipeline |

---

## 2. Admissibility Classification Rule

All influence-bearing state must be in one of exactly two categories before it may participate upstream:

**Category A — Admissible:**
State that satisfies all applicable admissibility conditions (authority validity, causal provenance, causal integrity, mutation legality, revocation clearance, time-of-resolution consistency) as defined in `commit_bound_contract_v0_2.md` Section "Admissibility Conditions."

**Category B — Explicitly Non-Authoritative:**
State that is present in the system but is structurally marked as non-authoritative and therefore cannot influence execution. Non-authoritative marking must be explicit (a field or structural label) — not inferred, assumed, or defaulted.

**Prohibited Category — Unmarked or Implicitly Trusted:**
State that is neither verified as admissible nor explicitly marked non-authoritative. This category must not exist in any upstream pipeline. Any state reaching candidate formation in this category is a violation.

---

## 3. Per-State-Class Rules

### 3.1 Memory State

- `canonical_memory` admits only events from admissible turns (per `memory_separation_contract.md`).
- Retrieval from `canonical_memory` for use in candidate formation is **influence-bearing** — the retrieved context may shape proposals.
- Rule: retrieved memory used in candidate construction must have been written under admissible conditions (i.e., `admissible=true` at time of write).
- `audit_trace` is non-influential by structural invariant. Retrieval paths must not read from `audit_trace`.
- Failure mode: **memory drift** — inadmissible or stale memory content enters candidate construction without detection.

### 3.2 Knowledge State

- Any knowledge layer entry (including project-wiki derived content, external knowledge used in reasoning) used to form or constrain a candidate is influence-bearing.
- Rule: knowledge state used in candidate formation must carry an authority classification: `canonical`, `derived`, or `non-authoritative`.
- `canonical` — may influence execution if source can be directly resolved to canonical artifacts.
- `derived` — may only influence execution if it carries explicit provenance linking to canonical sources, and the chain has not been broken.
- `non-authoritative` — must not influence execution; may be present as context but not as a formation input.
- Failure mode: **derived authority leakage** — derived or wiki-sourced content acts as authoritative input without verification.

### 3.3 Queue State

- Work queue items with `status: open` directly influence system evolution — they determine which work executes.
- Rule: a work item may only hold `status: open` if it satisfies admissibility criteria (defined in WQ-114 per architectural sequencing).
- Rule: speculative, derived-only, or ungrounded items must not reach `status: open`.
- Rule: queue selection operates only on admissible items per `queue_rules.md` Section 2.
- Failure mode: **queue contamination** — inadmissible or speculative work items influence system evolution by appearing authoritative.

### 3.4 Derived Artifact State

- Derived artifacts (summaries, handoff packets, wiki entries, computed outputs) used as inputs to candidate construction are influence-bearing.
- Rule: a derived artifact may only serve as an input to candidate formation if it carries explicit provenance to canonical source artifacts.
- Rule: derived artifacts must not substitute for source resolution — they may surface information but cannot act as the authority for that information.
- Rule: if a derived artifact's provenance chain cannot be verified, it must be marked `non-authoritative` before being used as a formation input.
- Failure mode: **summary shadowing** — a derived summary is treated as authoritative, silently replacing the canonical source it was derived from.

### 3.5 Candidate State

- Governed by `commit_bound_contract_v0_2.md` at the execution boundary.
- This document adds a requirement: candidate formation inputs must themselves be admissible or explicitly non-authoritative (WQ-112 governs the formation rules).
- A candidate constructed from inadmissible upstream inputs is itself inadmissible, regardless of whether it satisfies the execution boundary checks in isolation.

---

## 4. Failure Modes (Enumerated)

These failure modes represent upstream invariant violations — paths by which inadmissible state bypasses the execution boundary through influence rather than direct execution:

| Failure Mode | Description | Violated Rule |
|---|---|---|
| `memory_drift` | Inadmissible or unverified memory content enters candidate construction | §3.1 |
| `derived_authority_leakage` | Derived artifact (summary, wiki, packet) treated as authoritative input without source resolution | §3.4 |
| `unverified_input_trust` | State used as formation input without admissibility verification or non-authoritative marking | §2 |
| `queue_contamination` | Speculative or ungrounded work item reaches `status: open` and influences system evolution | §3.3 |
| `knowledge_authority_collapse` | `derived` or `non-authoritative` knowledge state silently promoted to canonical authority | §3.2 |
| `summary_shadowing` | Derived summary replaces source resolution in candidate formation | §3.4 |
| `audit_trace_reentry` | Audit trace content is read by retrieval path and enters system behavior | §3.1 |

---

## 5. Testability Requirements

The invariant is enforceable if and only if each state class satisfies:

1. **Classification is visible** — authority class (`canonical`, `derived`, `non-authoritative`, `admissible`, `inadmissible`) is an explicit field, not inferred from structure or position.
2. **Classification is checked at influence point** — the check occurs when the state is used as a formation input, not only when it was written.
3. **Violations produce explicit failure** — the failure mode is named, not silently swallowed.

Test scope:
- Memory state: verify `canonical_memory` contains only admissible events; verify `audit_trace` is not read by retrieval paths.
- Knowledge state: verify authority classification is present on all knowledge inputs used in candidate construction; verify `non-authoritative` entries do not reach formation.
- Queue state: verify no item with speculative or ungrounded provenance reaches `status: open`.
- Derived artifacts: verify provenance field is present before artifact is used as formation input; verify missing provenance produces explicit rejection, not silent acceptance.
- Candidate state: verify candidates formed from inadmissible inputs are rejected at the execution boundary.

---

## 6. Relationship to Existing Contracts

| Existing Contract | Relationship |
|---|---|
| `commit_bound_contract_v0_2.md` | Primary execution boundary — not weakened. This document extends governance upstream. |
| `memory_separation_contract.md` | Specifies `canonical_memory` / `audit_trace` separation. This document adds: retrieved memory used in candidate formation is influence-bearing and must trace to admissible writes. |
| `authority_context_contract.md` | Binds authority to execution context. This document extends: authority binding must also apply to upstream state used in formation, not only to the candidate proposal itself. |
| `boundary_topology.md` | Enumerates mutation entry points. This document is additive: influence without mutation is also a violation. |
| `outcome_boundary.md` | Governs post-execution release gate. This document governs pre-execution formation. The two are structurally separate. |
| `queue_rules.md` | Governs item selection. This document adds: items must be admissible before reaching `open` state. |

---

## Constraints

- Do not weaken the execution boundary defined in `commit_bound_contract_v0_2.md`.
- Non-authoritative marking must be explicit — never inferred or defaulted.
- No advisory-only language — all rules in this document are enforceable structural requirements.
- Derived artifacts cannot act as authority without explicit source provenance.
- Failure modes must produce named, explicit failures — not silent swallowing.
- If violated → inadmissible upstream state shapes execution outcomes without detection.

---

## Authority

This document is the canonical definition for WQ-111.
It extends `commit_bound_contract_v0_2.md` upstream without modifying it.
Engineering must implement against this contract and the contracts it references.
QA must validate testability requirements in Section 5.
Runtime Truth Keeper must confirm alignment with canonical governance definitions before WQ-112, WQ-113, WQ-114, and WQ-115 begin execution.
