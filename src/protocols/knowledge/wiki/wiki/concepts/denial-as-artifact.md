---
authority: derived
source: raw/canonical--governance--denial_as_artifact.md, raw/governance--denial_as_artifact.md
last_updated: 2026-04-07
---

# Denial as Artifact — Provable Non-Event (WQ-147)

## Overview

Defines denial as an artifact: a provable non-event at the execution boundary with external verifiability. When a transition is blocked at any bind point, the system must produce a denial artifact that proves no execution token was issued, no execution path was entered, a named reason was recorded at bind time, and the record is externally observable without AppState access.

**Frozen invariant:** Denial must equal non-event. A denial artifact is proof that no state transition occurred. Any system that produces a denial artifact must also guarantee that `dispatch_cleared` was never `True` on that code path.

**Canonical source:** `canonical/governance/denial_as_artifact.md`

## Denial Artifact Definition

A valid denial artifact has four required properties:

1. **Non-execution proof:** `dispatch_cleared` was never `True` on this code path.
2. **Named reason:** The block condition is named in `admissibility_reason`. Unnamed blocks are not valid denial artifacts.
3. **Bind-point attribution:** Identifies which bind point produced the block (`pre_routing`, `commit_boundary`, or `execution_boundary`).
4. **External observability:** Emitted to the runtime event log before the block path returns — readable by an external verifier without AppState access.

**Silence constraint:** If no denial artifact exists for a bind point block, the block is silent. Silent failures violate this invariant. A `status: blocked` RouteResult with no corresponding `admissibility_denial` event in the log is a governance violation.

## Token Model

```
admissibility_check → AdmissibilityResult
  → if admissible=True:  dispatch_cleared = True   (token issued)
  → if admissible=False: non-event                 (token not issued)
                         DenialRecord emitted       (denial artifact produced)
```

Emitting a DenialRecord and issuing a dispatch token are mutually exclusive code paths. There is no degraded mode in which both occur.

## DenialRecord Structure

Required fields (all fields required — incomplete records are invalid):

| Field | Type | Description |
|---|---|---|
| `denial_id` | `str` | Unique identifier, format `denial_{hex_token}`. Never reused. |
| `denied_at` | `str` | ISO8601 UTC timestamp at moment of block. |
| `bind_point` | `Literal["pre_routing", "commit_boundary", "execution_boundary"]` | Named bind point. |
| `blocked_stage` | `str` | Named block identifier from `host_router.py`. |
| `admissibility_reason` | `str` | Non-empty reason string from `AdmissibilityResult`. |
| `token_issued` | `Literal[False]` | Type-level structural invariant — always `False`. |
| `execution_path_entered` | `Literal[False]` | Type-level structural invariant — always `False`. |
| `turn_number` | `int` | `app_state.turn_number` at denial time. |

`token_issued` and `execution_path_entered` are type-level guarantees, not runtime-evaluated values. A DenialRecord is only constructible on a block path, which never reaches `dispatch_cleared = True`.

## External Verifiability

Event type `admissibility_denial` is emitted to the event log. An external verifier can confirm: denial occurred on turn N at bind point B, the specific block stage and reason, that no execution token was issued (by structural invariant), and correlate with other turn N events via `turn_number`. No AppState access required.

## Implementation Note

DenialRecord emission must be implemented as a new module (`runtime/admissibility/denial_emitter.py`) called from each block site. Direct modification of `host_router.py` is separate scope. **Protected files:** `admissibility_gate.py`, `host_router.py` — do not modify.

## Verification

Scenario: set `app_state.command_mode_active = True`, call `route()`. Confirm: `RouteResult.status == "blocked"`, `dispatch_cleared == False`, no `_dispatch()` called, and an `admissibility_denial` event exists in the log for this turn with all required fields.

Satisfies WQ-147 success criteria: "attempt execution under inadmissible state → confirm no token issued, no execution path entered, denial artifact recorded."
