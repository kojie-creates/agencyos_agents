# Causal Trace Schema

**Work queue authority:** WQ-197
**Upstream authority:** `canonical/governance/denial_as_artifact.md` (WQ-147), `canonical/governance/bind_time_constraint_layer.md` (WQ-145), `canonical/governance/outcome_boundary.md` (WQ-077)
**Status:** canonical design record -- do not modify without a new WQ item

---

## Purpose

Defines the structured causal trace layer for agent-layer transitions. This layer sits alongside the existing DenialRecord and admissibility structures -- it does not replace or modify them. Its purpose is to make every agent-layer transition attributable, every failure mappable to a first causal break, and every run replayable from its ordered event sequence.

The trace layer covers the gap between gate-level observability (which exists via DenialRecord and AdmissibilityResult) and end-to-end agent-layer observability (which does not yet exist). Gate events prove that a single bind point passed or blocked. Trace events prove how a turn moved through the full agent layer: ingress, routing, ownership, handoff, execution, verification, and outcome.

This document defines structure only. It does not implement emission logic or modify any runtime file.

---

## Section 1 -- Causal Trace Event Schema

A causal trace is an ordered sequence of trace events for a single turn. Each event records one agent-layer transition with enough state to reconstruct the transition independently.

### 1.1 Event Record Fields

Every trace event contains these fields. All fields are required. An event with any absent field is incomplete and must not be included in a valid trace.

| Field | Type | Description |
|---|---|---|
| `trace_id` | `str` | Session-scoped unique identifier. Format: `trace_{turn_number}_{sequence}`. |
| `turn_number` | `int` | The `app_state.turn_number` at event time. Correlates with DenialRecord and route_log. |
| `sequence` | `int` | Monotonic counter within the turn. First event = 1. Establishes total order. |
| `timestamp` | `str` | ISO8601 with timezone (UTC). Captured once per event, not re-derived. |
| `event_type` | `str` | One of the enumerated event types (Section 1.2). |
| `actor` | `str` | The component that produced this transition. Values: `entrypoint`, `router`, `gate`, `dispatcher`, `verifier`, `outcome_boundary`. |
| `input_state` | `dict` | Relevant state fields at transition entry. Schema varies by event_type (Section 1.3). |
| `output_state` | `dict` | Relevant state fields at transition exit. Same schema as input_state for that event_type. |
| `verdict` | `str` | Transition outcome: `pass`, `block`, `error`, `degrade`. |
| `cause` | `str or null` | If verdict is not `pass`: the failure cause label (Section 2). Null when verdict is `pass`. |
| `rule_version_id` | `string or null` | Optional. References the versioned rule registry (WQ-257). Null when the event occurs outside rule evaluation context or for legacy traces where the version is unknown. |

### 1.2 Event Types

These are the enumerated event types that constitute a complete trace. A turn need not produce all event types -- blocked turns terminate early. The trace records only events that actually occurred.

| Event Type | Actor | When Emitted |
|---|---|---|
| `ingress_event` | `entrypoint` | Turn enters `handle_user_turn` or `handle_user_turn_structured`. Records ingress surface, raw input length, batch mode. |
| `routing_decision` | `router` | After `route()` resolves the turn class (command vs. conversation) and before dispatch path selection. Records resolved turn class, command token (if any), boundary mode. |
| `gate_evaluation` | `gate` | After each admissibility gate evaluation (pre_routing, commit_boundary). Records gate name, AdmissibilityResult fields, bind point. One event per gate evaluation -- a turn that evaluates two gates produces two events. |
| `ownership_state` | `router` | After command_mode_active is set or cleared. Records active owner (command lock holder), skill context, prior owner. |
| `handoff_packet_mutation` | `router` | When `last_handoff_packet` or `pending_state_packet` is written. Records changed fields and their before/after values. |
| `execution_attempt` | `dispatcher` | When `_dispatch()` is entered. Records dispatch_cleared state, attestation presence, resolved provider. |
| `verifier_result` | `verifier` | After integrity check or continuation validation completes. Records IntegrityResult fields or ContinuationVerdict fields. |
| `outcome_boundary_verdict` | `outcome_boundary` | After outcome validation runs. Records last_outcome_validation_verdict, last_outcome_validation_reason. |

### 1.3 State Capture by Event Type

Each event type captures a defined subset of state. Capturing full AppState is prohibited -- traces must contain only the fields relevant to the transition being recorded.

| Event Type | input_state fields | output_state fields |
|---|---|---|
| `ingress_event` | `{ingress_surface, raw_input_length, batch_mode}` | `{resolved_host, deployment_default}` |
| `routing_decision` | `{raw_input_length, first_token, command_mode_active}` | `{turn_class, command_token, boundary_mode, route_path}` |
| `gate_evaluation` | `{gate_name, bind_point, turn_number}` | `{admissible, reason}` |
| `ownership_state` | `{prior_owner, prior_skill}` | `{active_owner, active_skill, command_mode_active}` |
| `handoff_packet_mutation` | `{packet_name, prior_fields}` | `{packet_name, changed_fields, new_values}` |
| `execution_attempt` | `{dispatch_cleared, attestation_present, attestation_sequence}` | `{dispatch_result, provider_used, handler_resolved}` |
| `verifier_result` | `{verifier_name, turn_number}` | `{status, mismatch_fields}` |
| `outcome_boundary_verdict` | `{turn_number, execution_status}` | `{verdict, reason}` |

---

## Section 2 -- Failure Cause Labels

When a trace event has a non-pass verdict, the `cause` field must contain exactly one label from this taxonomy. These labels are enumerated and closed -- new labels require a governance amendment.

| Label | Definition | Typical Event Type |
|---|---|---|
| `routing_miss` | Router could not resolve a valid turn class or command token for the input. | `routing_decision` |
| `gate_rejection` | An admissibility gate returned `admissible=False`. | `gate_evaluation` |
| `missing_owner` | No `command_mode_active` holder or active skill context at a point where one is required. | `ownership_state` |
| `invalid_handoff_packet` | A handoff packet is structurally incomplete, contains unexpected fields, or was mutated without a corresponding trace event. | `handoff_packet_mutation` |
| `dispatch_choke` | `_dispatch()` was reached without `dispatch_cleared=True`. Maps to existing `router.dispatch_choke_blocked` event. | `execution_attempt` |
| `attestation_failure` | Attestation is absent, structurally invalid, or semantically rejected. Maps to existing `router.dispatch_attestation_blocked` events. | `execution_attempt` |
| `verifier_failure` | Integrity check or continuation validator returned a non-pass status after execution. | `verifier_result` |
| `tool_execution_failure` | A dispatched tool or command handler raised an exception or returned an error sentinel. | `execution_attempt` |
| `outcome_boundary_failure` | Outcome validation blocked release of an otherwise-executed result. | `outcome_boundary_verdict` |

### 2.1 Cause Label Rules

- Every non-pass trace event must carry exactly one cause label. Unlabeled failures are governance violations.
- Cause labels do not replace DenialRecord reasons. A `gate_rejection` trace event references the same admissibility reason that appears in the corresponding DenialRecord. The trace label classifies; the DenialRecord reason explains.
- A cause label is assigned at the event site, not reconstructed post-hoc.

---

## Section 3 -- Packet-Level Invariants

These invariants must hold across any complete trace for a turn. A trace that violates any of these invariants is structurally invalid and indicates a governance gap in emission.

### 3.1 No Execution Without Attributable Owner

If a trace contains an `execution_attempt` event with `verdict: pass`, it must also contain either:
- An `ownership_state` event where `active_owner` is non-null, OR
- An explicit `owner:none` classification in the `routing_decision` event's `output_state` (for turn classes that do not require ownership, such as system queries)

A trace with a successful execution attempt and no ownership attribution is invalid.

### 3.2 No Success Without Verifier or Explicit Unverifiable Classification

If a trace contains an `execution_attempt` event with `verdict: pass`, it must also contain either:
- A `verifier_result` event (regardless of that event's verdict), OR
- An `outcome_boundary_verdict` event with an explicit `unverifiable` classification in its output_state

A trace with a successful execution and no verifier event and no unverifiable classification is incomplete. Incomplete traces must not be treated as evidence of successful execution.

### 3.3 No Handoff Transition Without Changed-Fields Record

If `last_handoff_packet` differs between the start and end of a turn, at least one `handoff_packet_mutation` event must exist in the trace with a non-empty `changed_fields` value.

A handoff packet that changes without a corresponding trace event is a silent mutation -- a governance violation equivalent to a silent failure.

### 3.4 No Gap in Sequence Ordering

For any turn with N trace events, the `sequence` values must be exactly `{1, 2, ..., N}` with no gaps and no duplicates. A gap indicates a dropped event. A duplicate indicates a double-emission.

---

## Section 4 -- Observability Surfaces

The trace layer must make four surfaces available for replay and audit. These surfaces are read-only projections of the trace data -- they do not add state or modify traces.

### 4.1 Ordered Event Log

The complete sequence of trace events for a turn, ordered by `sequence`. This is the primary replay surface. An external consumer reading this log can reconstruct the full agent-layer path for any turn.

Storage: appended to `route_log` (existing infrastructure) under a dedicated event namespace (`trace.*`), or stored in a parallel trace log. The storage mechanism is an implementation decision -- this document requires only that the ordered sequence is recoverable per-turn.

### 4.2 State Delta at Each Transition

For each trace event, the pair `(input_state, output_state)` constitutes the state delta. An auditor can diff these to see exactly what changed at each transition.

No additional computation is required -- the delta is implicit in the event record structure defined in Section 1.1.

### 4.3 First Failure Point

For any turn that did not reach a successful outcome, the first trace event with a non-pass verdict identifies the causal break. Because events are totally ordered by `sequence`, the first non-pass event is unambiguous.

Derivation: filter trace events for the turn where `verdict != "pass"`, take `min(sequence)`. This event's `cause` label names the failure class. Its `input_state` and `output_state` show what went wrong.

### 4.4 Recovery Action Selected

If the orchestrator applies a recovery action (defined in `orchestrator_recovery_contract.md`), the recovery decision is recorded as a trace event of type `recovery_action` with:
- `actor`: `orchestrator`
- `input_state`: the failure event's `trace_id` and `cause`
- `output_state`: the selected recovery path and its justification
- `verdict`: `pass` (recovery selected) or `block` (no recovery available, stopped)

This event type is not listed in Section 1.2 because it belongs to the recovery contract, not the base trace schema. It is referenced here to ensure the trace layer can accommodate recovery events without schema extension.

---

## Section 5 -- Relationship to Existing Structures

### 5.1 DenialRecord

DenialRecords are gate-level artifacts. Trace events are turn-level artifacts. They coexist:
- A `gate_evaluation` trace event with `verdict: block` will correspond to a DenialRecord emitted at the same bind point.
- The trace event references the DenialRecord's `admissibility_reason` in its `output_state` but does not duplicate the full DenialRecord.
- DenialRecords remain the authoritative proof of non-execution at a bind point. Trace events provide the surrounding causal context.

### 5.2 AdmissibilityResult

AdmissibilityResult is consumed by the trace layer as input to `gate_evaluation` events. The trace does not modify or extend AdmissibilityResult.

### 5.3 route_log

The existing `route_log` records router-level events (`router.input_received`, `router.command_completed`, etc.). Trace events operate at a higher abstraction -- they span the full agent layer, not just the router. Trace events may reference route_log entries by correlation (same `turn_number`) but do not depend on route_log structure.

### 5.4 AttestationPayload

AttestationPayload is consumed by the trace layer as input to `execution_attempt` events. The trace records attestation presence and sequence but does not duplicate the full payload.

---

## Section 6 -- Constraints

1. The trace layer does not modify DenialRecord, AdmissibilityResult, AttestationPayload, or any existing dataclass in `app_state.py`.
2. The trace layer does not modify any file in `runtime/`.
3. Trace events are append-only within a turn. No trace event may be retroactively modified after emission.
4. Trace emission must not block the execution path. If trace emission fails, the turn must proceed -- trace availability is observability, not enforcement.
5. The failure cause taxonomy (Section 2) is closed. New labels require a WQ item and governance amendment.
6. State capture (Section 1.3) must be minimal. Capturing fields beyond those listed for each event type is a governance violation -- traces must not become ambient state dumps.
