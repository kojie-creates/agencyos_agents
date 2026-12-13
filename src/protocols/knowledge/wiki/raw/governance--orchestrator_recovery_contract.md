# Orchestrator Recovery Contract

**Work queue authority:** WQ-197
**Upstream authority:** `canonical/governance/causal_trace_schema.md` (WQ-197), `canonical/governance/denial_as_artifact.md` (WQ-147), `canonical/governance/bind_time_constraint_layer.md` (WQ-145)
**Status:** canonical design record -- do not modify without a new WQ item

---

## Purpose

Defines the deterministic recovery contract for agent-layer failures. When a causal trace identifies a failure (a non-pass trace event), the orchestrator must select a recovery action from a closed set of options, bound to the failure class. Recovery is not implicit retry logic -- it is a governed state machine with deterministic transitions.

This document defines the recovery state machine, the rules binding failure classes to recovery actions, the determinism requirement, and the failure-injection test specifications that Engineering must satisfy. It does not implement recovery logic or modify any runtime file.

---

## Section 1 -- Recovery State Machine

### 1.1 States

The recovery state machine has five states. Every failure enters `detect` and exits through exactly one terminal state.

```
detect --> classify --> retry_same_path
                    --> reroute
                    --> degrade
                    --> stop_with_reason
```

| State | Type | Description |
|---|---|---|
| `detect` | entry | A non-pass trace event has been observed. The failure cause label is known. |
| `classify` | intermediate | The failure cause label is mapped to a recovery rule (Section 2). |
| `retry_same_path` | terminal | Re-attempt the same execution path with the same inputs. Only valid when the failure is transient and state has changed between attempts. |
| `reroute` | terminal | Abandon the current execution path and select an alternative route. Only valid when an alternative route exists and is admissible. |
| `degrade` | terminal | Proceed with reduced authority or reduced output quality. The degradation is named and recorded. |
| `stop_with_reason` | terminal | Halt execution and emit a structured stop record. No output is produced. No silent failure. |

### 1.2 Transition Rules

- `detect` always transitions to `classify`. There is no path from `detect` to a terminal state without classification.
- `classify` transitions to exactly one terminal state based on the recovery rule for the failure cause label.
- Terminal states do not transition. Once a recovery action is selected, it is final for that failure event.
- If `classify` cannot match a failure cause label to a recovery rule, the default terminal is `stop_with_reason`. Unknown failures never retry or reroute.

### 1.3 State Machine Invariants

- **Single terminal:** A failure event maps to exactly one terminal state. Multiple terminals for the same failure event are invalid.
- **No implicit recovery:** If the state machine is not invoked for a failure event, no recovery occurs. There is no ambient retry behavior.
- **No state machine bypass:** Recovery outside this state machine (e.g., catch-and-retry in a handler) is not governed and must not exist in the agent layer.

---

## Section 2 -- Recovery Rules Bound to Runtime Conditions

Each rule maps a concrete runtime condition to a recovery action. Rules are evaluated in the order listed. The first matching rule applies.

### 2.1 No Active Owner After Dispatch

**Condition:** An `execution_attempt` trace event is about to be emitted, but no `ownership_state` event exists for this turn with a non-null `active_owner`, and the turn class requires ownership.

**Failure cause label:** `missing_owner`

**Recovery action:** `stop_with_reason`

**Reason:** Execution without an attributable owner violates the trace invariant (causal_trace_schema.md Section 3.1). Retry would reproduce the same violation. Reroute is not applicable -- ownership is a precondition, not a path choice.

**Stop record must include:** turn_number, expected owner source, trace_id of the failed event.

### 2.2 Incomplete Handoff Packet

**Condition:** A `handoff_packet_mutation` event has `verdict: block` due to `invalid_handoff_packet`, or `_dispatch()` is reached with a structurally incomplete `pending_state_packet`.

**Failure cause label:** `invalid_handoff_packet`

**Recovery action:** `stop_with_reason`

**Reason:** Handoff packets carry the state context for downstream processing. An incomplete packet cannot be repaired without re-deriving the state that produced it, which requires re-executing the upstream path -- equivalent to a new turn, not a retry.

**Stop record must include:** turn_number, packet name, list of missing or invalid fields, trace_id.

### 2.3 Verifier Fails After Execution

**Condition:** A `verifier_result` trace event has `verdict: block` with cause `verifier_failure`. Execution completed (dispatch returned a non-empty result), but the integrity check or continuation validator rejected the output.

**Failure cause label:** `verifier_failure`

**Recovery action:** `degrade`

**Degradation specification:**
- Mark the execution outcome as `untrusted` in the trace.
- Set `last_outcome_validation_verdict` to `release_blocked` (existing field).
- Emit an `outcome_boundary_verdict` trace event with `verdict: block` and cause `verifier_failure`.
- Do not silently pass the output as successful. The output may still be surfaced to the user, but it must carry an explicit `untrusted` marker visible to the host wrapper.

**Why not stop:** The execution produced a result. Stopping would discard it without explanation. Degradation preserves the result while removing trust authority.

### 2.4 Permissive Gate State with Missing Evidence

**Condition:** A `gate_evaluation` trace event has `verdict: pass`, but the `output_state` shows that the admissibility reason contains a permissive classification (e.g., `admissible_no_signal`, `admissible_default`) and no signal evidence or experiment context supports the pass.

**Failure cause label:** This is not a failure -- the gate passed. However, the recovery contract governs authority downgrade.

**Recovery action:** `degrade`

**Degradation specification:**
- Downgrade the answer authority classification for this turn to `low_confidence`.
- Record the downgrade in a `handoff_packet_mutation` trace event with `changed_fields` including `answer_authority`.
- Do not block execution. The turn is admissible. The degradation affects downstream trust, not admissibility.

### 2.5 Gate Rejection (Pre-Routing or Commit Boundary)

**Condition:** A `gate_evaluation` trace event has `verdict: block` with cause `gate_rejection`.

**Failure cause label:** `gate_rejection`

**Recovery action:** `stop_with_reason`

**Reason:** Gate rejections produce DenialRecords (per denial_as_artifact.md). The denial is the governed outcome. Retry would re-evaluate the same state against the same gate -- deterministically producing the same rejection. Reroute is not applicable because the gate is upstream of route selection.

### 2.6 Dispatch Choke or Attestation Failure

**Condition:** An `execution_attempt` trace event has `verdict: block` with cause `dispatch_choke` or `attestation_failure`.

**Failure cause label:** `dispatch_choke` or `attestation_failure`

**Recovery action:** `stop_with_reason`

**Reason:** These failures indicate structural violations in the token lifecycle (per bind_time_constraint_layer.md Section 3). The dispatch path is unreachable without a valid token. No recovery can produce a valid token without re-entering the gate evaluation path -- which is a new turn, not a retry.

### 2.7 Tool Execution Failure

**Condition:** An `execution_attempt` trace event has `verdict: error` with cause `tool_execution_failure`. The dispatched handler raised an exception or returned an error sentinel.

**Failure cause label:** `tool_execution_failure`

**Recovery action:** `retry_same_path` if and only if all of the following hold:
1. The failure is the first attempt (no prior `tool_execution_failure` for this turn).
2. The error is classified as transient (network timeout, temporary resource unavailability).
3. State has changed between the failure and the retry (e.g., a timeout window has elapsed).

Otherwise: `stop_with_reason`.

**Retry constraint:** Maximum one retry per turn per tool. A second failure on the same tool in the same turn must produce `stop_with_reason`. This prevents retry loops without state change.

### 2.8 Outcome Boundary Failure

**Condition:** An `outcome_boundary_verdict` trace event has `verdict: block` with cause `outcome_boundary_failure`.

**Failure cause label:** `outcome_boundary_failure`

**Recovery action:** `stop_with_reason`

**Reason:** The outcome boundary is the final gate before release (per outcome_boundary.md). A block at this point means the executed output failed validation. The output exists but must not be released. Retry would reproduce the same output against the same validation.

### 2.9 Routing Miss

**Condition:** A `routing_decision` trace event has `verdict: block` with cause `routing_miss`.

**Failure cause label:** `routing_miss`

**Recovery action:** `reroute` if a fallback turn class exists (e.g., unrecognized command falls back to conversation routing). Otherwise: `stop_with_reason`.

**Reroute constraint:** The reroute must re-enter `route()` through the conversation path, not the command path. The rerouted turn must produce its own complete trace. The original routing_miss trace event remains -- it is not replaced.

---

## Section 3 -- Determinism Requirement

### 3.1 Same Failure Class, Same Recovery Action

Given the same failure cause label and the same qualifying conditions (Sections 2.1-2.9), the recovery state machine must produce the same terminal state. This is a hard constraint.

Non-deterministic recovery is a governance violation. If two identical failures produce different recovery actions, the state machine is broken.

### 3.2 What Constitutes "Same"

Two failures are in the same class when:
- They have the same `cause` label (from causal_trace_schema.md Section 2).
- They satisfy the same qualifying conditions in Section 2.

Two failures may have the same `cause` label but different qualifying conditions (e.g., first vs. second `tool_execution_failure`). These are not the same class and may produce different recovery actions. The determinism requirement applies within a class, not across labels alone.

### 3.3 No Randomized Recovery

Recovery path selection must not depend on:
- Random number generation
- Wall-clock time (except for transient-error classification in 2.7)
- External service responses not captured in the trace
- User input not present in the current turn

---

## Section 4 -- Failure-Injection Test Specifications

These specifications define what Engineering must test to verify the recovery contract. They define scenarios and expected outcomes -- not test implementations.

### 4.1 Router Dispatch with Empty Handoff Packet

**Scenario:** A turn reaches `_dispatch()` with `pending_state_packet = {}` (empty).

**Expected trace:** A `handoff_packet_mutation` event with `verdict: block`, cause `invalid_handoff_packet`.

**Expected recovery:** `stop_with_reason`. Stop record names the empty packet and the missing fields.

**Verify:** No output is produced. No silent success. The trace contains the failure event and the recovery event.

### 4.2 Verifier Mismatch After Nominal Execution

**Scenario:** `_dispatch()` completes successfully (returns non-empty text). The integrity check then reports `status: fail` with `mismatch_fields: ("command_name",)`.

**Expected trace:** An `execution_attempt` event with `verdict: pass`, followed by a `verifier_result` event with `verdict: block`, cause `verifier_failure`.

**Expected recovery:** `degrade`. Output is marked `untrusted`. `last_outcome_validation_verdict` is set to `release_blocked`.

**Verify:** Output reaches the host wrapper with an `untrusted` marker. No silent success -- the wrapper can distinguish trusted from untrusted output.

### 4.3 Tool Allowance Without Policy Backing

**Scenario:** A command dispatches a tool that is not listed in the active skill's `allowed_tools` and no explicit permission override exists.

**Expected trace:** A `gate_evaluation` event at `commit_boundary` with `verdict: block`, cause `gate_rejection`. The admissibility reason references the missing tool allowance.

**Expected recovery:** `stop_with_reason`. A DenialRecord is emitted (per denial_as_artifact.md).

**Verify:** No tool execution occurs. The trace and DenialRecord both name the specific tool and the missing policy entry.

### 4.4 Repeated Retry Loop Without State Change

**Scenario:** A tool execution fails with a transient error. The recovery state machine selects `retry_same_path`. The retry fails with the same transient error. No state has changed.

**Expected trace:** Two `execution_attempt` events with `verdict: error`, both with cause `tool_execution_failure`.

**Expected recovery:** First failure: `retry_same_path`. Second failure: `stop_with_reason` (per Section 2.7 retry constraint).

**Verify:** No third attempt occurs. The stop record names the repeated failure and references both trace events. The retry loop terminates deterministically.

### 4.5 Dispatch Without Token

**Scenario:** `_dispatch()` is called directly (bypassing the gate path) with `dispatch_cleared = False`.

**Expected trace:** An `execution_attempt` event with `verdict: block`, cause `dispatch_choke`.

**Expected recovery:** `stop_with_reason`.

**Verify:** Maps to existing `router.dispatch_choke_blocked` behavior. The trace adds causal context (the `execution_attempt` event) to the existing route_log event.

### 4.6 Attestation Sequence Replay

**Scenario:** `_dispatch()` is called with a valid attestation whose `dispatch_sequence` is less than or equal to `last_consumed_attestation_sequence`.

**Expected trace:** An `execution_attempt` event with `verdict: block`, cause `attestation_failure`.

**Expected recovery:** `stop_with_reason`.

**Verify:** Stale attestations are not accepted. The stop record names the expected vs. observed sequence numbers.

---

## Section 5 -- Relationship to Existing Structures

### 5.1 DenialRecord

Recovery does not replace DenialRecord emission. When a recovery action is `stop_with_reason` and the failure originated at a bind point, a DenialRecord is still emitted per denial_as_artifact.md. The recovery contract adds a structured stop record alongside the DenialRecord -- they serve different purposes (DenialRecord proves non-execution; stop record explains recovery decision).

### 5.2 Bind-Time Constraint Layer

The bind-time constraint layer (WQ-145) governs token issuance. The recovery contract governs what happens after a token is denied or an execution fails. These layers do not overlap:
- Bind-time: "may this execute?" (admissibility)
- Recovery: "what happens now that it failed?" (remediation)

### 5.3 Causal Trace Schema

The recovery state machine consumes trace events (from causal_trace_schema.md) as input to the `detect` state. Recovery decisions are recorded as trace events (type `recovery_action`, per causal_trace_schema.md Section 4.4). The schemas are co-dependent by design.

### 5.4 Outcome Boundary

The outcome boundary (WQ-077) governs release. The recovery contract references it in Sections 2.3 and 2.8. Recovery does not override outcome boundary decisions -- it responds to them.

---

## Section 6 -- Constraints

1. The recovery contract does not modify DenialRecord, AdmissibilityResult, AttestationPayload, or any existing dataclass.
2. The recovery contract does not modify any file in `runtime/`.
3. Recovery actions are deterministic (Section 3). Non-deterministic recovery is a governance violation.
4. The recovery rule set (Section 2) is closed. New rules require a WQ item and governance amendment.
5. Recovery must not suppress failures. Every failure that enters the state machine must exit through a terminal state that produces an observable record.
6. `retry_same_path` is limited to one retry per turn per tool (Section 2.7). No unbounded retry loops.
7. `reroute` must produce a new complete trace for the rerouted path (Section 2.9). The original trace is preserved.
