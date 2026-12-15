# Admissibility Schema

**Work queue authority:** WQ-146
**Downstream dependents:** WQ-147 (Denial as Artifact)
**Upstream authority:** `canonical/governance/bind_time_constraint_layer.md` (WQ-145)
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines the admissibility schema as a formal, enforceable structure. The schema has three input components — authority, state, consequence bounds — and a function that maps them to one of three output states: `admissible`, `inadmissible`, or `unresolved`.

This document is the structural authority for what admissibility means as a computable, deterministic property. It does not implement enforcement logic. It defines the schema that enforcement must respect.

The schema is independent of domain-specific implementations. Field definitions reference runtime types for mapping purposes only — the schema itself carries no host-specific, model-specific, or domain-specific logic. It is evaluable across heterogeneous components and is not single-node: each schema input (authority, state, consequence bounds) can be evaluated independently of the others, and the admissibility function operates at the routing and dispatch layer common to all host implementations.

---

## Section 1 — Authority Schema

Authority answers: **who can act, under what conditions.**

Authority is not identity. It is a structural relationship between a caller and a permission set at a specific bind point.

### 1.1 Fields

| Field | Type | Description |
|---|---|---|
| `caller_module` | `str` | The module making the execution request. Must be in `_BOUNDARY_WRITERS` to mutate state. |
| `turn_class` | `str` | The mediated turn class for this turn. One of: `command`, `conversation`, `command_followup`, `system_query`. |
| `permission_decision` | `Literal["allow","deny","ask"] \| None` | Result of `permission_check()` for this action. `None` = unevaluated. |
| `command_mode_active` | `bool` | Whether an execution lock is already held. `True` = re-entrant call = authority violation. |

### 1.2 Authority Invariant

Authority is valid if and only if:

```
permission_decision == "allow"
AND command_mode_active == False
AND caller_module in _BOUNDARY_WRITERS
```

Authority is binary at evaluation time. There are no partial or degraded authority states. Any field failing its condition produces `inadmissible`.

---

## Section 2 — State Schema

State answers: **what is being evaluated at bind.**

State is the observable runtime context at the moment of the admissibility check. All state fields are read-only during evaluation.

### 2.1 Fields

| Field | Type | Source |
|---|---|---|
| `last_admissibility_result` | `AdmissibilityResult \| None` | `AppState.last_admissibility_result` |
| `dispatch_cleared` | `bool` | `AppState.dispatch_cleared` |
| `pending_attestation` | `AttestationPayload \| None` | `AppState.pending_attestation` |
| `last_continuation_verdict` | `ContinuationVerdict \| None` | `AppState.last_continuation_verdict` |
| `active_experiment` | `ExperimentRecord \| None` | `AppState.active_experiment` |
| `prior_signal` | `str \| None` | `AppState.prior_signal` |

### 2.2 State Invariant

State at bind is the snapshot of `AppState` at the moment `evaluate_commit_boundary()` is called. State must not be mutated during evaluation. Forward-affecting mutations (`prior_signal`, `active_experiment`, `last_continuation_verdict`) occur only after admissibility is confirmed.

### 2.3 Unevaluated State Rule

`last_admissibility_result = None` is inadmissible by definition. It is not a neutral state. Absence of a prior evaluation result is not permission to proceed — it is a missing proof, which is treated as `unresolved` and fails closed.

---

## Section 3 — Consequence Bounds Schema

Consequence bounds answer: **what outcomes are allowed.**

Consequence bounds define the envelope of permitted state changes that may result from execution. They are evaluated before execution, not after.

### 3.1 Fields

| Field | Type | Description |
|---|---|---|
| `dispatch_sequence` | `int` | Strictly monotonic. Must be strictly greater than `last_consumed_attestation_sequence`. |
| `resolved_provider` | `str` | The provider that will execute. Must match the provider in `AttestationPayload`. |
| `outcome_bound` | `Literal["state_mutation_allowed","non_event"]` | Whether forward-affecting state mutation is permitted for this execution. |
| `attestation_consumed` | `bool` | Whether `pending_attestation` will be consumed (set to `None`) by this dispatch. Always `True` on the normal dispatch path. |

### 3.2 Consequence Bounds Invariant

A consequence is within bounds if and only if:

```
dispatch_sequence > last_consumed_attestation_sequence
AND resolved_provider matches AttestationPayload.resolved_provider
AND outcome_bound == "state_mutation_allowed"
AND attestation_consumed == True
```

Out-of-bounds consequence = execution blocked. The turn is a non-event.

---

## Section 4 — Admissibility Function

The admissibility function takes the three schema inputs and produces one of three output states.

```
admissibility(authority, state, consequence_bounds) →
    admissible | inadmissible | unresolved
```

### 4.1 Output States

| Output state | Condition | Execution effect |
|---|---|---|
| `admissible` | All authority fields valid AND state is evaluated and cleared AND consequence bounds are within range | `dispatch_cleared = True`; execution proceeds |
| `inadmissible` | Any authority field invalid OR state unevaluated/blocked OR consequence out of bounds | Non-event; no state mutation; no token issued |
| `unresolved` | Required field absent, `None` where a value is required, or evaluation raises exception | Fails closed → treated as `inadmissible`; no execution |

### 4.2 Determinism Rule

Given identical inputs, the function must always return the same output. There are no probabilistic, contextual, or session-dependent code paths in admissibility evaluation.

### 4.3 Composability Rule

Each of the three input schemas is independently evaluable. Authority can be evaluated without state. State can be evaluated without consequence bounds. Failures in any one input produce `inadmissible` or `unresolved` — they do not cascade into partial evaluations of the remaining inputs.

### 4.4 No Implicit Admissibility

The function has no default-pass path. Missing inputs produce `unresolved`, which fails closed to `inadmissible`. There is no path from absent or unevaluated inputs to `admissible`.

---

## Section 5 — Runtime Representation Mapping

| Schema component | Runtime field(s) | Location |
|---|---|---|
| `authority.caller_module` | `_BOUNDARY_WRITERS` | `runtime/router/app_state.py` |
| `authority.turn_class` | `turn_class` parameter | `admissibility_gate.evaluate_commit_boundary()` |
| `authority.permission_decision` | `AppState.last_permission_decision.decision` | `runtime/router/app_state.py` |
| `authority.command_mode_active` | `AppState.command_mode_active` | `runtime/router/app_state.py` |
| `state.last_admissibility_result` | `AppState.last_admissibility_result` | `runtime/router/app_state.py` |
| `state.dispatch_cleared` | `AppState.dispatch_cleared` | `runtime/router/app_state.py` |
| `state.pending_attestation` | `AppState.pending_attestation` | `runtime/router/app_state.py` |
| `consequence.dispatch_sequence` | `AttestationPayload.dispatch_sequence` | `runtime/router/app_state.py` |
| `consequence.resolved_provider` | `AttestationPayload.resolved_provider` | `runtime/router/app_state.py` |
| Function output: `admissible` | `AdmissibilityResult(admissible=True, ...)` | `runtime/router/app_state.py` |
| Function output: `inadmissible` | `AdmissibilityResult(admissible=False, ...)` | `runtime/router/app_state.py` |
| Function output: `unresolved` | exception → `AdmissibilityResult(admissible=False, reason="evaluation_failure:...")` | `runtime/admissibility/admissibility_gate.py` |

### 5.1 Invariant Stability Rule

The field names and types in the mapping table above are stable invariants. New fields may be added to any schema component (extension) without changing existing field semantics. Removing or retyping any existing field breaks invariants and requires a new work queue item before the change may be made.

---

## Section 6 — Verification Step

Three test cases — one per function output state. All cases are constructible against the existing runtime without modifying any protected files.

### Case 1 — admissible

- **authority:** `caller_module` in `_BOUNDARY_WRITERS`, `permission_decision="allow"`, `command_mode_active=False`
- **state:** `last_admissibility_result.admissible=True`, `dispatch_cleared=False`, `pending_attestation` set with valid sequence
- **consequence:** `dispatch_sequence > last_consumed_attestation_sequence`, `resolved_provider` matches attestation
- **Expected output:** `admissible` → `dispatch_cleared=True`, execution proceeds

### Case 2 — inadmissible

- **authority:** `permission_decision="deny"` (or `command_mode_active=True`)
- **state:** any
- **consequence:** any
- **Expected output:** `inadmissible` → non-event, no state mutation, no token issued

### Case 3 — unresolved

- **state:** `last_admissibility_result=None` (unevaluated context)
- **Expected output:** `unresolved` → fails closed → treated as `inadmissible` → `ClosureViolation(property="state_transition")` surfaced by `AdmissibilityClosureGuard`

This verification step satisfies the WQ-146 success criterion: "construct test cases where admissible → execution allowed, inadmissible → execution blocked, unresolved → execution fails closed."
