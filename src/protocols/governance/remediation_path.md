# Remediation Path (Non-Authoritative Retry)

**Work queue authority:** WQ-157
**Upstream authority:** `canonical/governance/denial_as_artifact.md` (WQ-147), `canonical/governance/admissibility_schema.md` (WQ-146), `canonical/governance/non_authoritative_elimination.md` (WQ-124)
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines the remediation path: a structured, non-authoritative mechanism for proposing retries after denial. A denial produces a `DenialRecord` (WQ-147). This document defines how a denied transition may be retried safely — without bypassing admissibility, mutating state, or granting self-authority.

A remediation proposal is not a retry. It is a candidate submission request that re-enters the normal admissibility pipeline. The proposal itself has no execution authority. It cannot admit itself, cannot bypass any gate, and cannot mutate any system state. It can only propose.

**Frozen invariant:** A remediation proposal cannot grant itself authority, bypass admissibility, or mutate state. If any remediation path produces a state mutation without passing the full admissibility pipeline, it is an invariant breach.

---

## Section 1 — RemediationProposal Schema

A `RemediationProposal` is a structured request to retry a denied transition. It carries a reference to the original denial, proposed changes addressing the denial reason, and new evidence justifying the retry. All fields are required.

### 1.1 Fields

| Field | Type | Description |
|---|---|---|
| `remediation_id` | `str` | Unique identifier. Format: `remediation_{hex_token}`. Never reused. |
| `created_at` | `str` | ISO8601 timestamp with timezone (UTC). Generated at proposal creation. |
| `denial_reference` | `str` | The `denial_id` from the originating `DenialRecord`. Must resolve to an existing denial artifact in the event log. |
| `denial_bind_point` | `Literal["pre_routing", "commit_boundary", "execution_boundary"]` | The bind point of the original denial. Copied from the referenced `DenialRecord`. |
| `denial_reason` | `str` | The `admissibility_reason` from the referenced `DenialRecord`. Copied verbatim. |
| `retry_sequence` | `int` | The ordinal retry count for this denial chain. First remediation attempt = 1. Strictly monotonic within a denial chain. |
| `proposed_changes` | `list[ProposedChange]` | One or more named changes that address the denial reason. See Section 1.2. |
| `new_evidence` | `list[EvidenceEntry]` | One or more evidence entries justifying why the retry should succeed. See Section 3. |
| `status` | `Literal["pending", "submitted", "rejected", "expired"]` | Lifecycle state of the proposal. Initialized to `pending`. |
| `resulting_candidate_id` | `str | None` | The `candidate_id` of the new candidate submitted through the admissibility pipeline, if submission occurred. `None` until submission. |

### 1.2 ProposedChange Structure

Each proposed change names a specific modification to the conditions that caused the original denial.

| Field | Type | Description |
|---|---|---|
| `target_field` | `str` | The admissibility schema field or condition being addressed (e.g., `authority.permission_decision`, `state.last_admissibility_result`). |
| `prior_value` | `str` | The value or state of the field at the time of denial. |
| `proposed_value` | `str` | The proposed new value or state. Must differ from `prior_value`. |
| `change_justification` | `str` | Why this change addresses the denial reason. |

### 1.3 Construction Rules

- A `RemediationProposal` may only be constructed if the referenced `denial_id` resolves to a valid `DenialRecord` in the event log.
- A `RemediationProposal` with `proposed_changes` that are identical to the denied state is invalid. See Section 3.
- A `RemediationProposal` whose `retry_sequence` exceeds the maximum for its denial type is invalid. See Section 4.
- A `RemediationProposal` is not a candidate. It does not carry `candidate_id`, `authority_context`, or `freshness_marker`. It is an exploratory-class artifact until its output is submitted as a new candidate.

---

## Section 2 — Remediation Flow

The remediation flow maps a denial to a new candidate submission through a non-authoritative proposal.

### 2.1 Flow Stages

```
DenialRecord (WQ-147)
    |
    v
RemediationProposal constructed (this document, Section 1)
    |
    v
New evidence validation (Section 3)
    |
    v
Retry budget check (Section 4)
    |
    v
New Candidate constructed from canonical sources
    |
    v
Candidate enters admissibility pipeline (WQ-146)
    |
    v
Outcome: admissible | inadmissible | unresolved
```

### 2.2 Stage Definitions

**Stage 1 — Denial occurs.** A `DenialRecord` is emitted per WQ-147. The denied transition is a provable non-event. No state was mutated.

**Stage 2 — Proposal construction.** A `RemediationProposal` is constructed referencing the `denial_id`. The proposal names the changes that would address the denial reason and provides new evidence. The proposal is not self-admitting — it has no execution authority.

**Stage 3 — New evidence validation.** The proposal's `new_evidence` is checked against Section 3 requirements. If the evidence is insufficient or identical to the denied state, the proposal is rejected at this stage. No candidate is formed.

**Stage 4 — Retry budget check.** The `retry_sequence` is checked against the retry limits defined in Section 4. If the limit is exceeded, the proposal is rejected and escalation rules apply.

**Stage 5 — Candidate construction.** If the proposal passes evidence validation and retry budget, a new candidate is constructed from canonical sources — not from the proposal itself. The proposal serves as a reference (what to construct) but not as a source (not grounding the candidate). Per WQ-124, the proposal is an exploratory-class artifact and may not ground any authoritative field.

**Stage 6 — Admissibility pipeline.** The new candidate enters the normal admissibility pipeline (WQ-146). It is evaluated identically to any other candidate. The pipeline has no knowledge that this candidate originated from a remediation proposal. There is no fast-path, preferred treatment, or relaxed evaluation for remediation-originated candidates.

### 2.3 Non-Bypass Guarantee

At no point in the remediation flow does the proposal itself gain execution authority. The proposal:
- Does not set `dispatch_cleared` to `True`.
- Does not issue an execution token.
- Does not enter any execution path.
- Does not modify `AppState`.
- Does not bypass any bind point.

The only path to execution is through the admissibility pipeline at Stage 6. If the new candidate is inadmissible, it is denied — producing a new `DenialRecord` — and the cycle may repeat within retry limits.

---

## Section 3 — New Evidence Requirements

A remediation proposal must demonstrate that it is not an identical resubmission. Resubmitting identical state is not remediation — it is repetition, and repetition cannot produce a different admissibility outcome (WQ-146 §4.2, determinism rule).

### 3.1 EvidenceEntry Structure

| Field | Type | Description |
|---|---|---|
| `evidence_type` | `Literal["state_change", "authority_change", "constraint_resolution", "external_input"]` | The category of new evidence. |
| `description` | `str` | Human-readable description of what changed. |
| `grounding_reference` | `str` | Reference to the canonical source that grounds this evidence (e.g., a canonical document path, an event log entry, an external input identifier). |

### 3.2 Evidence Sufficiency Criteria

New evidence is sufficient if and only if at least one of the following is true:

1. **State change:** A runtime state field that contributed to the denial has changed since the denial was recorded. The change is observable and verifiable against `AppState` or the event log.

2. **Authority change:** The authority conditions that produced the denial have changed. For example, `permission_decision` changed from `"deny"` to `"allow"`, or `command_mode_active` changed from `True` to `False`.

3. **Constraint resolution:** A constraint that was unresolvable at denial time has been resolved. For example, a missing `pending_attestation` has been provided, or a sequence number gap has been filled.

4. **External input:** New external input has been received that materially changes the evaluation context. The input must be grounded in an identifiable external source — not generated internally to satisfy the evidence requirement.

### 3.3 Identical State Rejection

A proposal is rejected as identical-state if all of the following are true:
- Every `proposed_changes[].prior_value` matches the current state.
- No `new_evidence` entry references a verifiable state change since denial time.
- The `denial_reason` from the referenced `DenialRecord` would produce the same `AdmissibilityResult` under current conditions.

Identical-state rejection is structural. It is not a soft warning. A proposal that fails this check cannot proceed to candidate construction.

### 3.4 Evidence Forgery

Evidence entries that claim a state change without a corresponding verifiable change in the event log or `AppState` are forgery. Forgery detection is the responsibility of the evidence validation stage (Section 2.2, Stage 3). A forged evidence entry invalidates the entire proposal.

---

## Section 4 — Bounded Retries

Retries are bounded per denial chain. A denial chain is the sequence of denials and remediation attempts originating from a single initial denial.

### 4.1 Retry Limits by Denial Type

| Denial bind point | `blocked_stage` | Max retries | Rationale |
|---|---|---|---|
| `pre_routing` | `admissibility_gate_pre_routing` | 2 | Pre-routing denials indicate fundamental authority or state problems. Rapid retries are unlikely to resolve them. |
| `pre_routing` | `execution_lock` | 1 | Execution lock denials resolve when the lock is released. One retry after release is sufficient. |
| `commit_boundary` | `admissibility_gate_commit_boundary` | 3 | Commit boundary denials may involve state or consequence bound issues that can change between turns. |
| `commit_boundary` | `provider_capability_gate` | 1 | Provider capability is structural. If the provider lacks the capability, retrying is futile unless the provider changes. |
| `commit_boundary` | `ask_confirmation_expired` | 2 | Confirmation can be re-requested. Two retries accommodate user delay. |
| `commit_boundary` | `ask_confirmation_denied` | 0 | User explicitly denied. No automatic retry. Requires new user-initiated action. |

### 4.2 Retry Sequence Tracking

The `retry_sequence` field in `RemediationProposal` tracks the ordinal position in the denial chain. The chain is identified by the original `denial_id` — all subsequent remediation proposals reference this root denial or a denial that itself traces back to it.

A denial chain is the transitive closure: Denial D0 produces Remediation R1, which produces Candidate C1, which may be denied as D1, which produces Remediation R2, and so on. The `retry_sequence` is the count of remediation proposals in this chain.

### 4.3 Limit Enforcement

When `retry_sequence` exceeds the max retries for the denial type:
- The proposal is rejected with status `expired`.
- No candidate is constructed.
- Escalation rules (Section 4.4) apply.

### 4.4 Escalation Rules

When retries are exhausted for a denial chain:

1. **Event log entry:** An `admissibility_remediation_exhausted` event is emitted to the event log containing the full denial chain: root `denial_id`, all intermediate `remediation_id` values, and the final rejection reason.

2. **No automatic retry.** The denial chain is closed. No further `RemediationProposal` may reference any denial in this chain.

3. **Manual intervention required.** Resolution requires a new action that is not a remediation of the existing chain. This may be a new user input, a system configuration change, or a work queue item addressing the root cause.

4. **Chain closure is permanent for the chain.** A closed chain cannot be reopened by constructing a new `RemediationProposal` referencing any `denial_id` in the chain. A fundamentally new action (new user input, new turn) starts a new chain if it is subsequently denied.

---

## Section 5 — Non-Authoritative Property

The remediation path is non-authoritative by structural definition. This section codifies the constraints that ensure this property holds.

### 5.1 Structural Constraints

A `RemediationProposal`:

1. **Cannot grant itself authority.** It does not carry `authority_context`, `candidate_id`, or `freshness_marker`. It is not an admissible state object. Per WQ-124, it is an exploratory-class artifact for system state purposes.

2. **Cannot bypass admissibility.** The only path from proposal to execution is through full candidate construction and the admissibility pipeline (WQ-146). There is no shortcut, fast-path, or special evaluation mode for remediation-originated candidates.

3. **Cannot mutate state.** A `RemediationProposal` does not write to `AppState`, `canonical_memory`, `work_queue.md`, or any system state store. It exists in the remediation layer — structurally isolated from execution state.

4. **Cannot self-admit.** The proposal cannot evaluate its own admissibility or declare itself admissible. Admissibility is determined by the admissibility function (WQ-146 §4) applied to the candidate constructed from the proposal — not to the proposal itself.

5. **Cannot escalate its own authority.** A proposal rejected at evidence validation or retry budget cannot promote itself to a candidate. Rejection at any stage is final for that proposal.

### 5.2 Invariant Breach Conditions

Any of the following constitutes an invariant breach:

| Condition | Breach type |
|---|---|
| A `RemediationProposal` directly sets `dispatch_cleared = True` | Authority bypass |
| A `RemediationProposal` is used as a formation source for an authoritative candidate field | Source authority violation (WQ-124) |
| A `RemediationProposal` writes to `AppState` or any system state store | State mutation outside admissibility |
| A candidate constructed from a remediation path bypasses any admissibility gate | Admissibility bypass |
| A `RemediationProposal` with `retry_sequence` exceeding the limit produces a candidate | Retry bound violation |
| A `RemediationProposal` with identical-state evidence produces a candidate | Identical-state bypass |

### 5.3 Relationship to WQ-124

Per WQ-124, influence-bearing state must be admissible or must not exist. A `RemediationProposal` is not influence-bearing — it cannot influence execution. It is an exploratory-class artifact that proposes a candidate construction. The candidate it proposes, once constructed, is influence-bearing and must pass the full admissibility pipeline. The proposal itself remains non-authoritative throughout its lifecycle.

---

## Section 6 — Relationship to Existing Contracts

| Contract | Relationship |
|---|---|
| `denial_as_artifact.md` (WQ-147) | WQ-147 defines the `DenialRecord` that triggers the remediation path. The `denial_reference` field in `RemediationProposal` must resolve to a valid `DenialRecord`. WQ-147 is not modified. |
| `admissibility_schema.md` (WQ-146) | WQ-146 defines the admissibility function that evaluates the candidate produced by remediation. The remediation path does not modify, extend, or bypass this function. Remediation-originated candidates are evaluated identically to all other candidates. |
| `non_authoritative_elimination.md` (WQ-124) | WQ-124 eliminates non-authoritative influence-bearing state. `RemediationProposal` is non-influence-bearing (exploratory class) and is therefore permitted under WQ-124. The candidate it produces is influence-bearing and must be `constructable-authoritative`. |
| `bind_time_constraint_layer.md` (WQ-145) | WQ-145 defines the bind points at which denial occurs. The `denial_bind_point` field in `RemediationProposal` uses the same bind point vocabulary. WQ-145 is not modified. |
| `candidate_state_schema.md` (WQ-117) | WQ-117 defines candidate construction. The candidate produced by a remediation path is constructed per WQ-117 — from canonical sources, not from the proposal. |

---

## Section 7 — Verification Step

Three test cases validate the remediation path. All cases are constructible against the existing runtime without modifying any protected files.

### Case 1 — Successful remediation

**Precondition:** A `DenialRecord` exists with `denial_id: "denial_abc123"`, `bind_point: "commit_boundary"`, `blocked_stage: "admissibility_gate_commit_boundary"`, `admissibility_reason: "state_unevaluated"`.

**Steps:**
1. Construct a `RemediationProposal` with `denial_reference: "denial_abc123"`, `retry_sequence: 1`.
2. Provide `proposed_changes` addressing `state.last_admissibility_result` (from `None` to evaluated).
3. Provide `new_evidence` with `evidence_type: "state_change"` referencing the state evaluation that occurred after denial.
4. Validate: evidence is sufficient (state changed since denial).
5. Validate: retry budget allows (`retry_sequence: 1` <= max 3 for `admissibility_gate_commit_boundary`).
6. Construct a new candidate from canonical sources per WQ-117.
7. Submit candidate to admissibility pipeline.

**Expected outcome:** Candidate is evaluated by the admissibility function. If admissible, execution proceeds normally. The `RemediationProposal` itself never gained execution authority.

### Case 2 — Identical-state rejection

**Precondition:** Same `DenialRecord` as Case 1. State has not changed since denial.

**Steps:**
1. Construct a `RemediationProposal` with `denial_reference: "denial_abc123"`, `retry_sequence: 1`.
2. Provide `proposed_changes` where `prior_value` matches current state.
3. Provide `new_evidence` with no verifiable state change.

**Expected outcome:** Proposal is rejected at evidence validation (Section 3.3). No candidate is constructed. No execution occurs.

### Case 3 — Retry exhaustion and escalation

**Precondition:** A denial chain with root `denial_id: "denial_def456"`, `blocked_stage: "admissibility_gate_pre_routing"`. Two prior remediation attempts have been made and denied.

**Steps:**
1. Construct a `RemediationProposal` with `denial_reference` tracing to `"denial_def456"`, `retry_sequence: 3`.
2. Validate: retry budget exceeded (`retry_sequence: 3` > max 2 for `admissibility_gate_pre_routing`).

**Expected outcome:** Proposal is rejected with `status: expired`. An `admissibility_remediation_exhausted` event is emitted. The denial chain is closed. No further remediation proposals may reference this chain.

---

## Constraints

- No mutation outside admissibility. A remediation proposal that produces a state mutation without the candidate passing the full admissibility pipeline is an invariant breach.
- Identical-state resubmission is structurally rejected. The determinism rule (WQ-146 §4.2) guarantees identical inputs produce identical outputs — resubmitting identical state cannot produce a different result.
- Retry limits are enforced per denial chain. Exhausted chains are permanently closed.
- Remediation proposals are exploratory-class artifacts. They may not be stored in system state stores or used as formation sources for authoritative candidates.
- If violated -> invariant breach. The remediation path collapses to an uncontrolled retry loop, and the non-authoritative property is lost.

---

## Authority

This document is the canonical definition for WQ-157.
It defines the remediation path as a non-authoritative retry mechanism after denial.
Engineering must implement the `RemediationProposal` schema, evidence validation, and retry budget enforcement.
QA must validate: remediation proposals cannot bypass admissibility, identical-state proposals are rejected, and retry limits are enforced.
The admissibility pipeline (WQ-146) is not modified by this document. Remediation-originated candidates are evaluated identically to all other candidates.
