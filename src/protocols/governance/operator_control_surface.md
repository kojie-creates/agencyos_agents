# Operator Control Surface
# WQ-161 — Operator Control Surface

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/canonical_state_mutation_governance.md (WQ-152)
  canonical/governance/admissibility_schema.md (WQ-146)
  canonical/governance/denial_as_artifact.md (WQ-147)
Status: canonical design record — do not modify without a new WQ item

---

## Purpose

Define the control surface through which human operators interact with the
governance system. Operators may observe system state, classify observations,
and propose changes. Operators may never mutate state directly. All operator
actions pass through the normal admissibility pipeline — no bypass, no
privilege escalation, no direct writes.

This document defines what operators can see, what operators can do, and
the boundary between operator influence and system authority.

**Frozen invariant:** Operators inform; the system decides. No operator action
may produce a state mutation without passing through the full admissibility
pipeline. Any path that allows an operator to write state directly is a
governance violation: `HUMAN_BYPASS`.

---

## Governing Rule

> **Operators interact with the governance system through three verbs only:
> observe, classify, propose. No operator action results in direct state
> mutation. All proposals enter the system as candidates subject to normal
> admissibility. Every operator action is logged.**

---

## 1. Operator Verbs

### 1.1 Permitted Verbs

Operators are restricted to exactly three verbs. No other verb is permitted.

| Verb | Description | Produces |
|---|---|---|
| `observe` | Read system state through defined views (§2). No side effects. | Observation record (§5) |
| `classify` | Attach a classification label to an observed artifact. Does not modify the artifact. | Classification record (§5) |
| `propose` | Submit a candidate for system consideration through the admissibility pipeline (§3). | Proposal record (§5) + Candidate (§3) |

### 1.2 Prohibited Actions

The following actions are never available to operators:

- Direct write to any file in `canonical/`
- Direct modification of runtime state (`AppState`, `dispatch_cleared`, etc.)
- Override or bypass of any admissibility check
- Suppression or deletion of denial artifacts
- Modification of audit trail records
- Escalation of proposal priority outside the admissibility pipeline
- Retraction of a submitted proposal (once submitted, it is a candidate)

Violation of any prohibition: `HUMAN_BYPASS`.

### 1.3 No Elevated Privilege

Operators have no privilege level above any other candidate source. An operator
proposal receives the same admissibility evaluation as a system-generated
candidate. There is no fast-track, no priority flag, no operator-override
gate. The admissibility pipeline does not inspect the source identity of a
candidate to grant preferential treatment.

---

## 2. Operator Views (Observe Verb)

Operators observe the system through three defined views. Each view is
read-only. Views are projections of system state — they do not expose raw
internal state or mutable references.

### 2.1 Decision Replay View

**Purpose:** Allow operators to replay the sequence of decisions that led to
the current system state.

**Contents:**

| Field | Type | Description |
|---|---|---|
| `decision_id` | `str` | Unique identifier of the decision |
| `decided_at` | `str (ISO8601)` | Timestamp of the decision |
| `decision_type` | `str` | Category of decision (formation, governance check, state transition) |
| `inputs` | `list[str]` | Snapshot references used as inputs to the decision |
| `outcome` | `str` | The result of the decision (approved, denied, deferred) |
| `governing_document` | `str` | Path to the canonical document that authorized the decision |
| `snapshot_id` | `str` | Snapshot reference at time of decision (per WQ-152 §2.5) |

**Constraints:**
- Read-only. No field is editable by the operator.
- Decisions are displayed in chronological order.
- The view does not expose internal state fields (`dispatch_cleared`, etc.).
- Filtering and search are permitted; results remain read-only.

### 2.2 Denial Aggregation View

**Purpose:** Allow operators to see patterns in denied transitions, enabling
informed classification and proposals.

**Contents:**

| Field | Type | Description |
|---|---|---|
| `denial_id` | `str` | From DenialRecord (WQ-147 §4.1) |
| `denied_at` | `str (ISO8601)` | Timestamp of denial |
| `bind_point` | `str` | Bind point where denial occurred |
| `blocked_stage` | `str` | Named block stage |
| `admissibility_reason` | `str` | Reason for denial |
| `turn_number` | `int` | Turn at which denial occurred |

**Aggregation dimensions:**
- By `bind_point`: count and frequency of denials per bind point
- By `admissibility_reason`: count and frequency per reason
- By time window: denial rate over configurable intervals
- By `blocked_stage`: distribution of block stages

**Constraints:**
- Read-only. Aggregation is computed on demand; it does not modify the
  underlying DenialRecords.
- The view sources data exclusively from the event log
  (`event_type: admissibility_denial`).
- No DenialRecord may be hidden, filtered out by default, or suppressed.
  All denials are visible. Operators may apply filters; the default is
  unfiltered.

### 2.3 Criteria Diff View

**Purpose:** Allow operators to see how governance criteria have changed
over time by comparing canonical document snapshots.

**Contents:**

| Field | Type | Description |
|---|---|---|
| `file_path` | `str` | Path of the canonical document |
| `snapshot_before` | `str` | Snapshot ID of the earlier version |
| `snapshot_after` | `str` | Snapshot ID of the later version |
| `diff` | `str` | Structured diff of content between snapshots |
| `changed_sections` | `list[str]` | Section headers that changed |
| `supersession_chain` | `list[str]` | If applicable, the chain of supersession (per WQ-152 §5.4) |

**Constraints:**
- Read-only. The diff is a projection — it does not modify either snapshot.
- Snapshots are immutable (per WQ-152 §2.3). The view reads them; it cannot
  alter them.
- The view only compares snapshots that exist. It does not generate
  speculative or hypothetical diffs.

---

## 3. Proposal Pipeline (Propose Verb)

### 3.1 Proposal as Candidate

When an operator proposes a change, the proposal enters the system as a
candidate — not as a directive. The proposal is subject to the full
admissibility pipeline defined in `admissibility_schema.md` (WQ-146).

There is no separate "operator proposal pipeline." The operator's proposal
is wrapped in a standard candidate structure and evaluated identically to
any other candidate.

### 3.2 Proposal Structure

An operator proposal must contain:

| Field | Type | Description |
|---|---|---|
| `proposal_id` | `str` | Unique identifier. Format: `op_proposal_{hex_token}` |
| `proposed_at` | `str (ISO8601)` | Timestamp of submission |
| `operator_id` | `str` | Identifier of the submitting operator |
| `source_type` | `Literal["operator"]` | Fixed value. Identifies the candidate as operator-originated. |
| `proposal_body` | `str` | The proposed change, expressed declaratively |
| `justification` | `str` | Operator's stated reason for the proposal |
| `referenced_observations` | `list[str]` | List of observation record IDs that informed this proposal |
| `referenced_classifications` | `list[str]` | List of classification record IDs that informed this proposal |

### 3.3 Candidate Wrapping

The proposal is wrapped into a candidate envelope before entering the
admissibility pipeline:

```
candidate:
  candidate_id:    <generated>
  source:          "operator_proposal"
  source_ref:      <proposal_id>
  payload:         <proposal_body>
  submitted_at:    <proposed_at>
  admissibility:   <pending — evaluated by the pipeline>
```

The `source` field is `"operator_proposal"`. This field is informational —
it is logged for audit purposes. It does not grant the candidate any
special treatment during admissibility evaluation.

### 3.4 Admissibility Evaluation

The candidate undergoes standard admissibility evaluation:

1. Pre-routing admissibility check (per WQ-145 bind points).
2. If admissible: proceeds through normal formation and governance flow.
3. If inadmissible: denied. A DenialRecord is emitted (per WQ-147).
   The denial is visible to the operator through the Denial Aggregation
   View (§2.2).

The operator is not notified of the outcome through a privileged channel.
The operator observes the outcome through the same views available for all
system activity.

### 3.5 No Resubmission Override

If an operator proposal is denied, the operator may submit a new proposal
with a different `proposal_id`. The operator may not:

- Resubmit the same proposal with a flag to bypass the denial reason.
- Escalate the proposal to a priority queue.
- Mark the proposal as "operator-override" or "force-accept."
- Appeal the denial outside the admissibility pipeline.

Each new proposal is a new candidate. The system evaluates it on its own
merits, with no memory of prior denials influencing the evaluation in
the proposal's favor.

---

## 4. Classify Verb

### 4.1 Classification Definition

Classification is the act of attaching a semantic label to an observed
artifact. Classification does not modify the artifact. It produces a
classification record that exists alongside the artifact in the audit trail.

### 4.2 Classifiable Artifacts

Operators may classify:

- DenialRecords (from the Denial Aggregation View)
- Decisions (from the Decision Replay View)
- Criteria diffs (from the Criteria Diff View)

Operators may not classify:

- Canonical documents directly
- Runtime state
- Other operators' classification records

### 4.3 Classification Labels

Classification labels are drawn from a fixed vocabulary. Operators may not
introduce new labels. The initial label set:

| Label | Meaning |
|---|---|
| `expected` | The observed outcome is consistent with intended system behavior |
| `unexpected` | The observed outcome is inconsistent with the operator's understanding of intended behavior |
| `pattern` | The observation is part of a recurring pattern the operator has identified |
| `investigation_needed` | The operator believes further analysis is warranted |

### 4.4 Classification Record Structure

| Field | Type | Description |
|---|---|---|
| `classification_id` | `str` | Unique identifier. Format: `op_class_{hex_token}` |
| `classified_at` | `str (ISO8601)` | Timestamp of classification |
| `operator_id` | `str` | Identifier of the classifying operator |
| `target_artifact_id` | `str` | ID of the artifact being classified (denial_id, decision_id, etc.) |
| `target_artifact_type` | `str` | Type of the artifact (`denial`, `decision`, `criteria_diff`) |
| `label` | `str` | One of the permitted classification labels (§4.3) |
| `note` | `str` | Optional free-text note from the operator. Informational only. |

### 4.5 Classification Does Not Influence Admissibility

A classification record is an audit artifact. It does not:

- Change the admissibility status of any candidate.
- Trigger re-evaluation of a denied transition.
- Modify the classified artifact.
- Serve as input to any governance check.

Classifications exist to support operator understanding and to inform
future proposals. They are visible in the audit trail. They carry no
authority.

---

## 5. Audit Trail

### 5.1 Logging Requirement

Every operator action — observe, classify, propose — produces an audit
record. There are no unlogged operator actions.

### 5.2 Audit Record Types

| Record Type | Produced By | Event Type |
|---|---|---|
| Observation record | `observe` verb | `operator_observation` |
| Classification record | `classify` verb | `operator_classification` |
| Proposal record | `propose` verb | `operator_proposal` |

### 5.3 Observation Record Structure

| Field | Type | Description |
|---|---|---|
| `observation_id` | `str` | Unique identifier. Format: `op_obs_{hex_token}` |
| `observed_at` | `str (ISO8601)` | Timestamp of observation |
| `operator_id` | `str` | Identifier of the observing operator |
| `view_accessed` | `str` | Which view was accessed (`decision_replay`, `denial_aggregation`, `criteria_diff`) |
| `query_parameters` | `dict` | Any filters or parameters applied to the view |

### 5.4 Audit Immutability

Audit records are append-only. Once written:

- No audit record may be modified.
- No audit record may be deleted.
- No audit record may be suppressed from query results.

Violation: `AUDIT_TRAIL_TAMPERING`.

### 5.5 Audit Trail as Evidence

The audit trail for operator actions serves two purposes:

1. **Provenance:** Any proposal can be traced back through the
   classifications and observations that informed it.
2. **Boundary enforcement:** If an operator action results in state
   mutation without passing through the admissibility pipeline, the
   audit trail provides evidence of the violation.

---

## 6. Boundary: Operator Influence vs. System Authority

### 6.1 Boundary Definition

The boundary between operator influence and system authority is the
admissibility pipeline. Everything on the operator side of the boundary
is informational. Everything on the system side of the boundary is
authoritative.

```
OPERATOR SIDE                    |  SYSTEM SIDE
                                 |
  observe  ───→ views            |
  classify ───→ classification   |
  propose  ───→ candidate ──────→│──→ admissibility pipeline ──→ decision
                                 |
  (informational)                |  (authoritative)
```

### 6.2 What Operators Influence

- **What the system considers:** Operators submit proposals that become
  candidates. The system may or may not admit them.
- **What patterns are visible:** Operator classifications highlight
  patterns. The system does not act on classifications directly, but
  future operator proposals may be informed by them.

### 6.3 What Operators Do Not Control

- **Whether a candidate is admitted:** The admissibility pipeline decides.
- **Whether a formation proceeds:** Governance checks decide.
- **Whether state is mutated:** Write authority paths decide (per WQ-152).
- **Whether a denial is reversed:** The system does not reverse denials.
  A new candidate may be admitted where a previous one was denied, but
  the denial itself is permanent and immutable.

### 6.4 No Implicit Authority

Operator actions carry no implicit authority. Specifically:

- An operator observation does not create an obligation for the system
  to act.
- An operator classification does not alter the status of the classified
  artifact.
- An operator proposal does not create an expectation of admission.
- Repeated proposals on the same topic do not accumulate weight or
  priority.

The system is not obligated to explain its decisions to operators. Operators
observe outcomes through the defined views. The views are the explanation.

---

## Failure Modes

| Failure Mode | Description |
|---|---|
| `HUMAN_BYPASS` | Operator action produced a state mutation without passing through the admissibility pipeline |
| `OPERATOR_DIRECT_WRITE` | Operator wrote directly to `canonical/` or runtime state |
| `ADMISSIBILITY_OVERRIDE` | Operator proposal bypassed admissibility evaluation |
| `AUDIT_TRAIL_TAMPERING` | Operator audit record was modified, deleted, or suppressed |
| `UNPERMITTED_VERB` | Operator attempted an action outside the three permitted verbs |
| `CLASSIFICATION_AUTHORITY_LEAK` | Classification record used as input to a governance check or admissibility evaluation |
| `PROPOSAL_PRIVILEGE_ESCALATION` | Operator proposal received preferential treatment based on source identity |

---

## Constraints

- Operators interact through three verbs only: observe, classify, propose.
- No operator action produces direct state mutation.
- All proposals enter as candidates through normal admissibility.
- Every operator action is logged; audit records are immutable.
- Classifications are informational; they carry no authority.
- The admissibility pipeline does not grant preferential treatment to
  operator-originated candidates.
- If violated → `HUMAN_BYPASS`. The system's authority boundary has been
  breached. Operator influence has become operator control.

---

## Authority

This document is the canonical definition for WQ-161.
It extends `canonical_state_mutation_governance.md` (WQ-152),
`admissibility_schema.md` (WQ-146), and `denial_as_artifact.md` (WQ-147)
without modifying them.
Engineering must implement the three operator views, the proposal-to-candidate
wrapping, and the audit trail emission per §2–§5.
QA must validate: no operator action produces direct state mutation; all
proposals pass through admissibility; all operator actions produce audit
records; classifications do not influence admissibility outcomes.
