# Commit Path Bypass Detection
# WQ-139 — Ensure no state is committed without passing through Commit Authority

Authority: innerlight_v_next/canonical/governance/
Depends on:
  canonical/schemas/commit_bound_contract_v0_2.md
  canonical/schemas/commit_attestation_schema_v0_1.md
  canonical/governance/governance_completeness_definition.md (Dimension 1)
  runtime/admissibility/admissibility_gate.py
  runtime/admissibility/admissibility_closure.py
Date: 2026-04-05

---

## Governing Rule

> **A commit is only valid if it passes through the defined Commit Authority boundary.
> Any state transition that reaches execution, dispatch, or canonical mutation without
> having been evaluated and cleared by the Commit Authority gate is not a commit — it is
> a boundary violation. The commit path is singular. There are no alternate paths.**

This document extends Governance Completeness Dimension 1 (Execution Enforcement) from
WQ-136 by defining the audit procedure, bypass detection mechanism, and failure taxonomy
for unauthorized commit paths.

---

## 1. Commit Authority Definition

### 1.1 The Commit Authority Boundary

The Commit Authority boundary is the single gate through which all realizable state
transitions must pass before execution, dispatch, or canonical mutation. It is defined
operationally as the combination of:

- `admissibility_gate.py` — evaluates admissibility and sets `last_admissibility_result`
- `admissibility_closure.py` — enforces the dispatch-cleared choke point (WQ-068/070)
- `AttestationPayload` issuance (WQ-069) — produces proof that the gate ran

A commit is authorized if and only if:
1. `last_admissibility_result.admissible == True` was set by the gate
2. `dispatch_cleared == True` was set by the gate pass path (not by any other path)
3. A valid `AttestationPayload` is present in `app_state.pending_attestation`
4. The `AttestationPayload.attester == "commit_boundary_gate"` exactly

### 1.2 What Constitutes a Commit

For purposes of this document, a "commit" includes any of the following:

- `_dispatch()` invocation resulting in a response
- Canonical state mutation (write to any authoritative state field)
- Execution of a command that produces durable downstream effects
- Any action that advances the realizable commit set

---

## 2. Commit Path Audit

### 2.1 All Possible Commit Entry Points

The following are the known commit entry points in the runtime. Each must route through
Commit Authority as defined in §1.1.

| Entry Point | Location | Routes Through Gate? |
|---|---|---|
| `_dispatch()` | HostRouter | Required — validated via `AttestationPayload` check |
| Command execution path | HostRouter command handling | Required — gate runs before dispatch_cleared is set |
| Canonical state mutation (direct) | Any component writing to `app_state` canonical fields | Required — no direct mutation outside gate monopoly |
| Persistence write (if implemented) | Persistence layer | Required — must not bypass execution boundary |
| Cross-system boundary output | `proof_emitter.py` / BoundaryOutput | Required — proof emission is post-gate, not a commit path itself |

### 2.2 Audit Rule

Any new commit entry point introduced by Engineering must be:

1. Enumerated in this document's §2.1 table before the path exists in code
2. Structurally routed through the Commit Authority gate
3. Covered by at least one test confirming the gate runs before the commit effect

A commit entry point not listed here and not routed through the gate is an unauthorized
bypass path by definition.

---

## 3. Enforcement Rules

### 3.1 Gate Monopoly

The Commit Authority gate is the only path to `dispatch_cleared = True`. No component
may set `dispatch_cleared = True` except the gate pass path.

Specifically prohibited:

- Any test setup that sets `dispatch_cleared = True` outside the gate
- Any initialization code that pre-sets `dispatch_cleared = True`
- Any fallback or default path that sets `dispatch_cleared = True` without admissibility evaluation
- Any shortcut path that bypasses `admissibility_gate.py` evaluation

### 3.2 Full Mutation Encapsulation

All canonical state mutation must be enclosed by the commit boundary. No subsystem may
mutate canonical truth outside the gate.

The following are treated as canonical state fields for enforcement purposes:

- `app_state.dispatch_cleared`
- `app_state.last_admissibility_result`
- `app_state.pending_attestation`
- Any field that influences routing, scoring, or execution outcomes

### 3.3 No Implicit Commits

A commit cannot occur implicitly. There is no silent commit finalization.

- Every commit is traceable to an `AttestationPayload` with a unique `dispatch_sequence`
- Every `dispatch_sequence` is monotonically increasing — replay is detectable
- A commit with no traceable attestation is unauthorized

---

## 4. Bypass Detection

### 4.1 Detection Mechanism

Unauthorized commit path bypass is detectable via the following signals:

| Signal | Detection Method | Failure Mode |
|---|---|---|
| `_dispatch()` called with `pending_attestation == None` | Gate logic in `_dispatch()` | `DISPATCH_WITHOUT_ATTESTATION` |
| `dispatch_cleared == True` without prior gate evaluation | `admissibility_closure.py` guard | `STALE_DISPATCH_TOKEN` |
| `AttestationPayload.attester != "commit_boundary_gate"` | Attestation validation in `_dispatch()` | `INVALID_ATTESTER` |
| `dispatch_sequence <= last_consumed_attestation_sequence` | Sequence check in `_dispatch()` | `REPLAY_DETECTED` |
| Canonical mutation found in execution or validation layer | Static audit / code review | `COMMIT_OUTSIDE_AUTHORITY` |
| Commit entry point not in §2.1 table | Architecture audit | `UNREGISTERED_COMMIT_PATH` |

### 4.2 Instrumentation Requirements

The runtime must emit a named event for every detected bypass attempt:

- `router.dispatch_attestation_blocked` — for attestation failures in `_dispatch()`
- `router.admissibility_blocked` — for gate evaluation failures
- `router.stale_dispatch_token` — for `dispatch_cleared` misuse

All bypass events must be logged with:
- The detected failure mode name
- The `dispatch_sequence` value at time of detection (or 0 if absent)
- The component that attempted the commit

### 4.3 Unauthorized Commit Path: Failure Declaration

**Any commit outside the Commit Authority boundary is invalid.**

This is not a warning or a degraded state. An unauthorized commit path produces an invalid
system state that cannot be retroactively corrected by re-running the gate. The commit must
be treated as if it did not occur for governance purposes.

---

## 5. Failure Modes

### 5.1 Direct Commit in Execution Layer

**Definition:** A component inside the execution layer (command handler, routing logic,
skill execution) directly mutates canonical state or invokes `_dispatch()` without passing
through the gate.

**Failure mode:** `COMMIT_OUTSIDE_AUTHORITY`

**Detection:** Code audit confirms mutation site outside gate boundary; or `_dispatch()` records
`router.dispatch_attestation_blocked` with reason `pending_attestation is None`.

### 5.2 Hidden Commit Path

**Definition:** A path exists that produces durable commit effects without appearing in the
enumerated commit entry points (§2.1) and without gate evaluation.

**Failure mode:** `UNREGISTERED_COMMIT_PATH`

**Detection:** Architecture audit; or an observed commit effect with no corresponding
`AttestationPayload` in the event log.

### 5.3 Stale Dispatch Token

**Definition:** `dispatch_cleared` is set to `True` by a path other than the gate pass path,
or carries over from a prior resolution window.

**Failure mode:** `STALE_DISPATCH_TOKEN`

**Detection:** `admissibility_closure.py` guard detects `dispatch_cleared` already set before
gate evaluation begins.

### 5.4 Replay

**Definition:** An `AttestationPayload` with a `dispatch_sequence` value ≤ `last_consumed_attestation_sequence`
is presented at `_dispatch()`.

**Failure mode:** `REPLAY_DETECTED`

**Detection:** Sequence comparison in `_dispatch()` attestation validation.

---

## 6. Success Criteria

- Zero commit paths bypass the Commit Authority boundary
- All commits traceable to a valid `AttestationPayload` with unique `dispatch_sequence`
- All commit entry points enumerated in §2.1 and structurally gated
- All bypass attempts produce named events in the event log
- All failure modes (§5) are triggerable and distinguishable by QA

---

## Authority

This document is the canonical definition for WQ-139.
It extends Governance Completeness Dimension 1 (WQ-136) with audit and detection structure.
Engineering must implement instrumentation per §4.2 and confirm gate monopoly per §3.1.
QA must validate all failure modes (§5) are triggerable and produce named events.
