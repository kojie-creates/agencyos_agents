---
authority: derived
source: raw/canonical--governance--admissibility_schema.md, raw/governance--admissibility_schema.md
last_updated: 2026-04-07
---

# Admissibility Schema (WQ-146)

## Overview

Defines admissibility as a formal, computable, deterministic property. The schema has three input components — authority, state, consequence bounds — and maps them to one of three output states: `admissible`, `inadmissible`, or `unresolved`.

The schema is domain-independent: field definitions reference runtime types for mapping purposes only. It is evaluable across heterogeneous components and each input can be evaluated independently.

**Canonical source:** `canonical/governance/admissibility_schema.md`

## Three Input Schemas

### Authority Schema

Answers: **who can act, under what conditions.**

Authority is valid if and only if:
- `permission_decision == "allow"`
- `command_mode_active == False`
- `caller_module in _BOUNDARY_WRITERS`

Authority is binary at evaluation time — no partial or degraded states.

### State Schema

Answers: **what is being evaluated at bind.**

State is the read-only snapshot of `AppState` at the moment `evaluate_commit_boundary()` is called. State must not be mutated during evaluation.

**Unevaluated state rule:** `last_admissibility_result = None` is inadmissible by definition. Absence of a prior evaluation result is a missing proof — treated as `unresolved`, fails closed.

### Consequence Bounds Schema

Answers: **what outcomes are allowed.**

A consequence is within bounds if and only if:
- `dispatch_sequence > last_consumed_attestation_sequence`
- `resolved_provider` matches `AttestationPayload.resolved_provider`
- `outcome_bound == "state_mutation_allowed"`
- `attestation_consumed == True`

Out-of-bounds consequence = execution blocked. The turn is a non-event.

## Admissibility Function

```
admissibility(authority, state, consequence_bounds) →
    admissible | inadmissible | unresolved
```

| Output state | Condition | Execution effect |
|---|---|---|
| `admissible` | All inputs valid | `dispatch_cleared = True`; execution proceeds |
| `inadmissible` | Any input fails | Non-event; no state mutation |
| `unresolved` | Required field absent or evaluation raises exception | Fails closed → treated as `inadmissible` |

**Determinism rule:** Given identical inputs, the function always returns the same output — no probabilistic, contextual, or session-dependent paths.

**No implicit admissibility:** Missing inputs produce `unresolved`, which fails closed. There is no default-pass path.

## Verification

Three constructible test cases:
1. **Admissible:** valid authority + evaluated state + in-bounds consequence → `dispatch_cleared=True`
2. **Inadmissible:** `permission_decision="deny"` → non-event, no state mutation
3. **Unresolved:** `last_admissibility_result=None` → fails closed → `ClosureViolation(property="state_transition")`

Satisfies WQ-146 success criterion: "construct test cases where admissible → execution allowed, inadmissible → execution blocked, unresolved → execution fails closed."
