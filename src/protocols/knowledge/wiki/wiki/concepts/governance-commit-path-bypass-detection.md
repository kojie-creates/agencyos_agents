---
authority: derived
source: raw/governance--commit_path_bypass_detection.md
last_updated: 2026-04-05
---

# Commit Path Bypass Detection (WQ-139)

A commit is only valid if it passes through the defined Commit Authority boundary. Any state transition reaching execution, dispatch, or canonical mutation without being evaluated and cleared by the Commit Authority gate is a boundary violation. The commit path is singular — there are no alternate paths.

Source: `raw/governance--commit_path_bypass_detection.md`

This document extends Governance Completeness Dimension 1 (WQ-136) with the audit procedure, bypass detection mechanism, and failure taxonomy for unauthorized commit paths.

---

## Commit Authority Definition

The Commit Authority boundary is the single gate through which all realizable state transitions must pass. Defined as the combination of:

- `admissibility_gate.py` — evaluates admissibility, sets `last_admissibility_result`
- `admissibility_closure.py` — enforces the dispatch-cleared choke point (WQ-068/070)
- `AttestationPayload` issuance (WQ-069) — proof that the gate ran

A commit is authorized if and only if: `last_admissibility_result.admissible == True` was set by the gate, `dispatch_cleared == True` was set by the gate pass path only, a valid `AttestationPayload` is present in `app_state.pending_attestation`, and `AttestationPayload.attester == "commit_boundary_gate"` exactly.

A "commit" includes: `_dispatch()` invocation, canonical state mutation, execution of a command with durable downstream effects, any action advancing the realizable commit set.

---

## Commit Entry Points

| Entry Point | Routes Through Gate? |
|---|---|
| `_dispatch()` in HostRouter | Required |
| Command execution path in HostRouter | Required |
| Canonical state mutation (direct write to `app_state`) | Required |
| Persistence write (if implemented) | Required |
| Cross-system boundary output (`proof_emitter.py`) | Required |

Any new commit entry point must be enumerated in this table before the path exists in code, structurally routed through the gate, and covered by at least one test.

---

## Gate Monopoly

The Commit Authority gate is the only path to `dispatch_cleared = True`. Specifically prohibited: test setup that sets `dispatch_cleared = True` outside the gate; initialization code that pre-sets it; fallback paths; shortcut paths bypassing `admissibility_gate.py`.

All canonical state fields are enforced: `app_state.dispatch_cleared`, `app_state.last_admissibility_result`, `app_state.pending_attestation`, any field influencing routing, scoring, or execution outcomes.

Every commit is traceable to an `AttestationPayload` with a unique `dispatch_sequence`. Monotonically increasing — replay is detectable.

---

## Bypass Detection Signals

| Signal | Failure Mode |
|---|---|
| `_dispatch()` with `pending_attestation == None` | `DISPATCH_WITHOUT_ATTESTATION` |
| `dispatch_cleared == True` without prior gate evaluation | `STALE_DISPATCH_TOKEN` |
| `AttestationPayload.attester != "commit_boundary_gate"` | `INVALID_ATTESTER` |
| `dispatch_sequence <= last_consumed_attestation_sequence` | `REPLAY_DETECTED` |
| Canonical mutation in execution or validation layer | `COMMIT_OUTSIDE_AUTHORITY` |
| Commit entry point not in the enumerated table | `UNREGISTERED_COMMIT_PATH` |

Required runtime events on bypass detection: `router.dispatch_attestation_blocked`, `router.admissibility_blocked`, `router.stale_dispatch_token`.

---

## Failure Modes

- `COMMIT_OUTSIDE_AUTHORITY` — component mutates canonical state or invokes `_dispatch()` outside the gate
- `UNREGISTERED_COMMIT_PATH` — path produces durable commit effects without appearing in the entry point table
- `STALE_DISPATCH_TOKEN` — `dispatch_cleared` set by a path other than the gate
- `REPLAY_DETECTED` — `AttestationPayload` with `dispatch_sequence` ≤ `last_consumed_attestation_sequence`

An unauthorized commit path produces invalid system state that cannot be retroactively corrected by re-running the gate. The commit must be treated as if it did not occur for governance purposes.

---

## Ownership

Engineering implements instrumentation per §4.2 and confirms gate monopoly per §3.1. QA validates all failure modes are triggerable and produce named events.
