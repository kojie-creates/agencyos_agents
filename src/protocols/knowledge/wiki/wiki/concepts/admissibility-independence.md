---
authority: derived
source: raw/canonical--governance--admissibility_independence.md, raw/governance--admissibility_independence.md
last_updated: 2026-04-07
---

# Admissibility Independence — Non-Derivability Invariant (WQ-144)

## Overview

Defines the non-derivability invariant: admissibility resolution is independent from the execution path it governs. The execution path cannot derive, influence, or satisfy its own admissibility evaluation.

**Frozen invariant:** Non-derivability must hold across all system extensions. No new component, adapter, host shim, or execution path may be granted the ability to write to admissibility evaluation inputs or produce an admissibility result for itself.

**Canonical source:** `canonical/governance/admissibility_independence.md`

## Non-Derivability Invariant

Admissibility is non-derivable from the execution path when:

1. The admissibility layer does not inherit state, authority, or evaluation logic from the governed execution path.
2. The execution path cannot write to, modify, or satisfy the fields that determine its own admissibility outcome.
3. The admissibility evaluation result is produced by a component that the execution path cannot reach, override, or influence at evaluation time.

This invariant is a structural constraint on what may be connected to what — not a runtime check. Violations are constructional, not behavioral.

## Coupling Vector Audit

Three potential coupling vectors are audited:

**Shared State (`AppState.last_admissibility_result`):** `last_admissibility_result` is written exclusively by `host_router` after the gate returns. The gate evaluates; it never writes. The dispatch target has no write path to admissibility fields. *Verdict: write authority strictly partitioned.*

**Shared Inference Logic:** `AdmissibilityGate` is instantiated with no parameters — no execution-path logic, no signal engine reference, no model layer injection. *Verdict: no shared inference logic.*

**Shared Authority Source (`_BOUNDARY_WRITERS`):** Defined as a `frozenset` in `app_state.py` — immutable after module load. `AdmissibilityGate` is not a member. No dispatch target or adapter is a member. *Verdict: authority source cannot be modified at runtime.*

## Interface Contract

```
execution path → submits AppState snapshot at bind point
admissibility layer → evaluates snapshot → returns AdmissibilityResult
router → writes AdmissibilityResult to AppState → conditionally sets dispatch_cleared
```

`dispatch_cleared` is a one-shot token: set to `True` only on the gate-pass path, never set by the dispatch target itself.

## Isolation Guarantees

The execution path cannot:
- Write to `last_admissibility_result` (not in `_BOUNDARY_WRITERS` for admissibility fields)
- Produce an `AdmissibilityResult` for itself (gate not callable from dispatch targets)
- Set `dispatch_cleared = True` for itself (only the router sets it on gate-pass path)
- Bypass the gate (all `_dispatch()` call sites are preceded by gate evaluation)
- Modify `_BOUNDARY_WRITERS` at runtime (defined as `frozenset`)

## Protected Files

`admissibility_gate.py` and `host_router.py` must not be modified by any work item downstream of WQ-144.

## Verification

Scenario: set `app_state.last_admissibility_result` to a passing result directly (simulating self-injection), then call `route()`. Confirm: `evaluate_pre_routing()` runs unconditionally and overwrites the injected value. Confirm: if gate returns `admissible=False`, `dispatch_cleared` is never set. Non-derivability holds.

Satisfies WQ-144 success criterion: "simulate execution path attempting to satisfy its own admissibility conditions → confirm refusal still resolves correctly."
