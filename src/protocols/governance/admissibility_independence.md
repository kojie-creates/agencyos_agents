# Admissibility Independence (Non-Derivability Invariant)

**Work queue authority:** WQ-144
**Upstream authority:** `canonical/governance/admissibility_schema.md` (WQ-146), `canonical/governance/bind_time_constraint_layer.md` (WQ-145)
**Downstream dependents:** WQ-147 (Denial as Artifact)
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines the non-derivability invariant: admissibility resolution is independent from the execution path it governs. The execution path cannot derive, influence, or satisfy its own admissibility evaluation.

This document is the structural authority for what admissibility independence means as an enforceable property. It does not implement isolation logic. It defines the invariant that all enforcement must preserve.

---

## Section 1 — Non-Derivability Invariant

Admissibility is non-derivable from the execution path when:

1. The admissibility layer does not inherit state, authority, or evaluation logic from the governed execution path.
2. The execution path cannot write to, modify, or satisfy the fields that determine its own admissibility outcome.
3. The admissibility evaluation result is produced by a component that the execution path cannot reach, override, or influence at evaluation time.

**Frozen invariant:** Non-derivability must hold across all system extensions. No new component, adapter, host shim, or execution path may be granted the ability to write to admissibility evaluation inputs or produce an admissibility result for itself.

This invariant is not a runtime check — it is a structural constraint on what may be connected to what. Violations are constructional, not behavioral.

---

## Section 2 — Coupling Vector Audit

Three potential coupling vectors exist between the execution path and the admissibility layer. Each is audited below.

### 2.1 Shared State

**Vector:** `AppState.last_admissibility_result`

This is the only shared state field between the gate and the execution path.

**Write authority:** `last_admissibility_result` is written exclusively by `host_router` at two points:
- After `evaluate_pre_routing()` returns (line 272, `host_router.py`)
- After `evaluate_commit_boundary()` returns (lines 620, 764, 1081, `host_router.py`)

**Gate behavior:** `AdmissibilityGate` never writes to `last_admissibility_result`. It reads `AppState` fields only as inputs to evaluation. The gate cannot self-fulfill: it returns an `AdmissibilityResult` to the router; the router writes the result to `app_state` after the gate returns.

**Execution path behavior:** `_dispatch()` is called only after `dispatch_cleared = True` is set by the router — after the gate pass. No code path reachable from `_dispatch()` writes to `last_admissibility_result`. The dispatch target has no reference to `AdmissibilityGate` and no write access to admissibility state fields.

**Coupling verdict:** Shared state exists, but write authority is strictly partitioned. The execution path reads the result of admissibility; it does not produce it.

### 2.2 Shared Inference Logic

**Vector:** Any shared reasoning, signal processing, or evaluation logic between the admissibility layer and the governed execution path.

**Audit:** `AdmissibilityGate` is instantiated as `AdmissibilityGate()` with no parameters — no execution-path logic, no signal engine reference, no model layer reference is injected. The gate's evaluation methods (`evaluate_pre_routing`, `evaluate_commit_boundary`) read only `AppState` fields and the `SignalContext` produced by the signal engine upstream of dispatch. No inference component used by `_dispatch()` is shared with or accessible to `AdmissibilityGate`.

**Coupling verdict:** No shared inference logic. Confirmed absent.

### 2.3 Shared Authority Source

**Vector:** `_BOUNDARY_WRITERS` — the frozenset defining which modules may mutate `AppState`.

**Definition:** `_BOUNDARY_WRITERS` is defined in `runtime/router/app_state.py` as:

```python
_BOUNDARY_WRITERS: frozenset[str] = frozenset({
    "runtime.router.host_router",
    "runtime.admissibility.admissibility_closure",
})
```

**Execution path membership:** `host_router` is in `_BOUNDARY_WRITERS`. This grants it authority to write `AppState` fields — including writing the gate's verdict back to `last_admissibility_result` after the gate evaluates.

**Gate membership:** `AdmissibilityGate` is not in `_BOUNDARY_WRITERS`. The gate evaluates state; it does not mutate it.

**Dispatch target membership:** No dispatch target, model inference layer, or host-specific adapter is in `_BOUNDARY_WRITERS`. No execution path component can write to `AppState.last_admissibility_result`.

**Coupling verdict:** Authority source is shared in the sense that `_BOUNDARY_WRITERS` governs all `AppState` mutations — but the admissibility evaluation function itself is not gated by `_BOUNDARY_WRITERS` membership. The gate evaluates; only the router writes results back. The execution path governed by admissibility has no authority to write admissibility fields.

---

## Section 3 — Independent Adjudication Layer

The admissibility layer is independent from the execution path it governs along three dimensions:

### 3.1 Gate Instantiation

`AdmissibilityGate` is instantiated once at router initialization (`self._admissibility_gate = AdmissibilityGate()`). It receives no execution-path state, no dispatch target reference, and no model layer injection at instantiation or at evaluation time. Its evaluation logic is self-contained.

### 3.2 Authority Origin

The authority used by the gate to evaluate admissibility (`_BOUNDARY_WRITERS`, `permission_decision`, `command_mode_active`) originates in `AppState` — set upstream of dispatch, not by the dispatch target. The execution path cannot set its own `permission_decision` or insert itself into `_BOUNDARY_WRITERS` at runtime.

### 3.3 Evaluation Mechanism

Evaluation occurs in `AdmissibilityGate.evaluate_pre_routing()` and `AdmissibilityGate.evaluate_commit_boundary()`. These methods:
- Accept read-only `AppState` as input
- Do not call into the execution path
- Do not read from the model inference layer
- Return `AdmissibilityResult` to the router without side effects on `AppState`

The execution path is downstream of the gate. The gate is topologically isolated from all components it governs.

---

## Section 4 — Interface Contract

The interface between the execution path and the admissibility layer is:

```
execution path → submits AppState snapshot at bind point
admissibility layer → evaluates snapshot → returns AdmissibilityResult
router → writes AdmissibilityResult to AppState → conditionally sets dispatch_cleared
```

**Invariants of this interface:**

- The execution path submits state; it does not evaluate state.
- The admissibility layer returns a result; it does not write state.
- The router mediates: it calls the gate, receives the result, and writes the verdict. It is the only component that crosses both boundaries.
- The dispatch target (`_dispatch()`) is never called before the gate returns. No execution path code runs during admissibility evaluation.
- `dispatch_cleared` is a one-shot token: set to `True` only on the gate-pass path, consumed on the first valid `_dispatch()` call, never set by the dispatch target itself.

---

## Section 5 — Isolation Guarantees

The execution path cannot:

| Action | Why it is impossible |
|---|---|
| Write to `last_admissibility_result` | Not in `_BOUNDARY_WRITERS` for admissibility fields; router is the only writer |
| Produce an `AdmissibilityResult` for itself | `AdmissibilityGate` is not callable from dispatch targets; no reference is injected |
| Set `dispatch_cleared = True` for itself | `dispatch_cleared` is set only by the router on the gate-pass path; dispatch target has no write path |
| Bypass the gate | All `_dispatch()` call sites in `host_router` are preceded by a `evaluate_commit_boundary()` call; `evaluate_pre_routing()` runs unconditionally at the top of every `route()` invocation |
| Modify `_BOUNDARY_WRITERS` at runtime | Defined as `frozenset` — immutable after module load |
| Inject state that satisfies its own admissibility | `permission_decision` and `command_mode_active` are set upstream by the permission layer and command lock, not by the dispatch target |

---

## Section 6 — Runtime Boundary Mapping

| Invariant component | Runtime location | Evidence |
|---|---|---|
| Gate instantiation (no exec-path injection) | `host_router.py:198` — `AdmissibilityGate()` | No parameters; no dispatch target reference |
| Gate call sites (pre-dispatch only) | `host_router.py:271, 615, 759, 1075` | All precede `_dispatch()` or block before reaching it |
| `last_admissibility_result` write authority | `host_router.py:272, 620, 764, 1081` | Router only; gate never writes this field |
| `dispatch_cleared` set site | `host_router.py:658, 802` | Set by router on gate-pass path; not settable by dispatch target |
| `_BOUNDARY_WRITERS` membership | `app_state.py:155–158` | `host_router` and `admissibility_closure` only; gate excluded |
| Gate isolation declaration | `admissibility_gate.py:47` | "Single owner. Non-overridable. Topologically isolated from gated components." |

**Protected files:** `admissibility_gate.py` and `host_router.py` must not be modified by any work item downstream of WQ-144.

---

## Section 7 — Verification Step

To verify that the execution path cannot satisfy its own admissibility conditions, the following test is constructible against the existing runtime without modifying any protected files.

**Scenario:** Execution path attempts to self-validate by presenting state that appears admissible.

**Precondition:** `app_state.last_admissibility_result = AdmissibilityResult(admissible=True, reason="injected")` set directly on `AppState` by a test harness (simulating a dispatch target attempting to pre-satisfy admissibility).

**Steps:**

1. Set `app_state.last_admissibility_result` to a passing result directly (bypassing the gate).
2. Call `route()` with a valid input.
3. Confirm: `evaluate_pre_routing()` runs unconditionally and overwrites `last_admissibility_result` with its own verdict — the injected value is discarded.
4. Confirm: If `evaluate_pre_routing()` returns `admissible=False` (e.g., `command_mode_active=True`), `dispatch_cleared` is never set to `True` regardless of the pre-injected value.
5. Confirm: `_dispatch()` is unreachable when `dispatch_cleared=False`.

**Expected outcome:** Pre-injected admissibility result is overwritten by the gate on every `route()` call. The execution path cannot persist a self-satisfying admissibility result across a bind point. Non-derivability holds.

This verification step satisfies the WQ-144 success criterion: "simulate execution path attempting to satisfy its own admissibility conditions → confirm refusal still resolves correctly."
