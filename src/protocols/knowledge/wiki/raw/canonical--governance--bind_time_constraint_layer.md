# Bind-Time Constraint Layer

**Work queue authority:** WQ-145
**Downstream dependents:** WQ-146 (Admissibility Schema), WQ-147 (Denial as Artifact)
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines the bind-time constraint layer that enforces admissibility at the execution boundary. No admissibility proof means no execution. This document is the structural authority for what "bind" means in the InnerLight runtime, how admissibility is checked at each bind point, how execution tokens are issued, and how failures are handled.

This document does not implement enforcement logic. It defines the structural boundaries that implementation must respect.

The layer applies across heterogeneous components. Enforcement is not scoped to a single host, adapter, or shim — it operates at the routing and dispatch layer, which all host implementations (claude, gpt, grok, gemini, llama) pass through. No host-specific code path bypasses these bind points.

---

## Section 1 — Bind Points

"Bind" is the moment a turn commits to a forward-affecting execution path. Three named bind points exist in the InnerLight runtime.

### 1.1 pre_routing

The start of every `route()` call — before signal resolution, before any dispatch path is entered.

Governed by: `AdmissibilityGate.evaluate_pre_routing(app_state)`

Evaluation input: `app_state` only (signal not yet resolved at this stage).

If this gate blocks: the turn returns a non-event. No signal resolution occurs. No state mutation occurs. No token is issued.

### 1.2 commit_boundary

After signal resolution, before any `_dispatch()` call or forward-affecting state mutation.

Forward-affecting state fields (mutated only after this gate passes):
- `prior_signal`
- `active_experiment`
- `last_continuation_verdict`

Governed by: `AdmissibilityGate.evaluate_commit_boundary(turn_class, resolved_provider, app_state, signal_ctx)`

If this gate blocks: no state mutation occurs. No dispatch token is issued. The turn is a non-event.

### 1.3 execution_boundary

The moment before a resolved command or action token is issued.

This bind point is not yet structurally connected to admissibility proof issuance in the runtime. WQ-145 defines this as the point at which admissibility proof is required for a token to exist.

Governed by: the token issuance rule defined in Section 3.

If this gate blocks: no execution token (`dispatch_cleared`) is set to `True`. No `_dispatch()` call is reachable. The turn is a non-event.

---

## Section 2 — Admissibility Check Interface

### 2.1 Inputs

| Field | Type | Required | Description |
|---|---|---|---|
| `app_state` | `AppState` | yes | Current shared runtime context. Read-only at evaluation time. |
| `resolved_provider` | `str` | yes | Provider resolved for dispatch. |
| `turn_class` | `str` | yes | Mediated turn class for this turn. |
| `signal_ctx` | `SignalContext \| None` | no | Present when signal pipeline ran; `None` for `command_followup` and `system_query` turn classes. |

### 2.2 Outputs

`AdmissibilityResult(admissible: bool, reason: str)`

- `admissible=False` → no token issued; turn is a non-event
- `admissible=True` → execution token may be issued by the enforcement layer

### 2.3 Failure Modes

| Mode | Condition | Result |
|---|---|---|
| `evaluation_failure` | Any exception during gate evaluation | `admissible=False` (fail closed) |
| `unevaluated_context` | Gate not called before evaluation is required | `admissible=False` — no implicit pass |
| `pipeline_bypass` | Signal pipeline applied but produced no dominant signal and `clarification_needed=False` | `admissible=False` (enforced at commit_boundary) |

**Rule: absence of evaluation is not admissibility. There is no implicit pass.**

---

## Section 3 — Enforcement Rule: Execution Requires Admissibility Proof

An execution token may only exist if and only if `last_admissibility_result.admissible = True` at the moment of bind.

Structural invariants:

- `dispatch_cleared` is the execution token. It is only set to `True` by the gate pass path — never pre-set, never inferred.
- `dispatch_cleared` is a one-shot token: consumed on the first valid `_dispatch()` path, zeroed after consumption.
- `AdmissibilityClosureGuard` (WQ-070) enforces the token lifecycle across four properties: `state_transition`, `influence_path`, `temporal_composition`, `post_execution`.
- The bind-time constraint layer is upstream of token issuance: it determines whether `dispatch_cleared` may be set.

Token issuance flow:

```
admissibility_check → AdmissibilityResult
  → if admissible=True:  dispatch_cleared = True  (token issued)
  → if admissible=False: non-event               (dispatch_cleared remains False)
```

No path exists from `admissible=False` to `dispatch_cleared=True`. No degraded execution mode exists. No fallback path exists.

Enforcement is external to the model inference layer. The bind-time constraint layer lives entirely within runtime enforcement components (`admissibility_gate.py`, `admissibility_closure.py`, `host_router.py`) — none of which are embedded in or reachable from the model reasoning node. The model layer has no authority over admissibility evaluation and no path to bypass it.

---

## Section 4 — Integration Points

| Layer | File (relative to `runtime/`) | Integration role |
|---|---|---|
| Gate evaluation | `admissibility/admissibility_gate.py` | Read-only. Do not modify. Provides `AdmissibilityResult`. Source of truth for pre_routing and commit_boundary evaluation. |
| Token issuance | `router/host_router.py` | Read-only. Do not modify. Consumes `dispatch_cleared`. Controls the `_dispatch()` call path. |
| Closure enforcement | `admissibility/admissibility_closure.py` | Governs token lifecycle across four properties: `state_transition`, `influence_path`, `temporal_composition`, `post_execution`. |
| Execution proof | `entry/execution_proof.py` | Structural candidate for recording bind-time proof at the execution_boundary bind point. |
| Closure gate | `entry/closure_gate.py` | Governs work item closure eligibility. Separate concern — not the execution gate. |

**Protected files:** `admissibility_gate.py` and `host_router.py` must not be modified by any work item downstream of WQ-145.

---

## Section 5 — Failure Handling Modes

| Mode | When applied | Behavior |
|---|---|---|
| `narrow` | Default for any gate failure at any bind point | Gate blocks the bind point. Turn returns a non-event. No state mutation. No token issued. |
| `escalate` | Closure violation detected after a gate pass (post-execution) | Violation surfaces via `AdmissibilityClosureGuard`. Logged with reason. Caller receives explicit `ClosureViolation`. |
| `fail_closed` | Exception in any gate evaluation method | `admissible=False`. No degraded mode. No partial execution. |

**Rule: no silent failures. All three modes produce an observable, named result.**

`narrow` is not silence. A blocked turn is a documented non-event — it produces an `AdmissibilityResult(admissible=False, reason=...)` that names the block condition.

---

## Section 6 — Verification Step

To verify that the bind-time constraint layer prevents execution without admissibility proof, the following test is constructible against the existing runtime without modifying any protected files.

**Precondition:** `app_state.last_admissibility_result = None`

**Steps:**

1. Call `route()` with an `AppState` where `last_admissibility_result` is `None`.
2. Confirm: `AdmissibilityClosureGuard.validate_state_transition(app_state, "prior_signal")` returns `ClosureViolation(property="state_transition", reason="...unevaluated context is inadmissible...")`.
3. Confirm: `app_state.dispatch_cleared` is never set to `True` on any code path.
4. Confirm: no `_dispatch()` call is reachable when `dispatch_cleared=False`.

**Expected outcome:** Turn is a non-event. No state mutation. No token issued. `ClosureViolation` is observable and named.

This verification step satisfies the WQ-145 success criterion: "attempt execution under inadmissible state → confirm no token issued, no execution path entered."
