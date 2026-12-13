# Denial as Artifact (Provable Non-Event)

**Work queue authority:** WQ-147
**Upstream authority:** `canonical/governance/bind_time_constraint_layer.md` (WQ-145), `canonical/governance/admissibility_schema.md` (WQ-146), `canonical/governance/admissibility_independence.md` (WQ-144)
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines denial as an artifact — a provable non-event at the execution boundary with external verifiability. When a transition is blocked at any bind point, the system must produce a denial artifact that proves:

1. No execution token was issued
2. No execution path was entered
3. A named reason was recorded at bind time
4. The record is externally observable without AppState access

This document defines the structure, observable signals, logging layer, and integration points for denial artifacts. It does not implement emission logic. It defines the structural constraints that implementation must respect.

**Frozen invariant:** Denial must equal non-event. A denial artifact is proof that no state transition occurred. Any system that produces a denial artifact must also guarantee that `dispatch_cleared` was never set to `True` on that code path.

---

## Section 1 — Denial Artifact Definition

A denial artifact is the minimal proof that a transition was blocked. It has four required properties:

1. **Non-execution proof:** `dispatch_cleared` was never set to `True` on this code path. No `_dispatch()` call was reachable.
2. **Named reason:** The block condition is named explicitly in `admissibility_reason`. Unnamed blocks are not valid denial artifacts.
3. **Bind-point attribution:** The denial artifact identifies which bind point produced the block (`pre_routing`, `commit_boundary`, or `execution_boundary`).
4. **External observability:** The denial artifact is emitted to the runtime event log before the block path returns. It must be readable by an external verifier without access to `AppState`.

A denial artifact is not:
- A log message without structured fields
- An internal state flag (e.g., `dispatch_cleared=False` alone)
- A post-hoc reconstruction of what might have happened
- An implicit result of absence (no record = no denial)

**Rule:** If no denial artifact exists for a bind point block, the block is silent. Silent failures violate this invariant.

---

## Section 2 — Token Model

The denial token model is defined by the `dispatch_cleared` lifecycle established in WQ-145.

```
admissibility_check → AdmissibilityResult
  → if admissible=True:  dispatch_cleared = True   (token issued)
  → if admissible=False: non-event                 (token not issued)
                         DenialRecord emitted       (denial artifact produced)
```

**Token absence as proof:**

`dispatch_cleared` is initialized to `False` and is only set to `True` on the gate-pass path. On any block path:
- `dispatch_cleared` remains `False`
- `neutralize_influence_on_block()` is called, explicitly zeroing `dispatch_cleared` and `pending_attestation` if somehow present
- `_dispatch()` is unreachable — it fails closed when `dispatch_cleared=False`

Token absence is therefore a structural consequence of the block path. It is not a runtime assertion. A DenialRecord emitted on a block path is proof that `dispatch_cleared` was never `True` — because emitting a DenialRecord and issuing a dispatch token are mutually exclusive code paths.

**No degraded mode:** There is no code path on which a DenialRecord is emitted AND `dispatch_cleared` is set to `True`. These are structurally incompatible.

---

## Section 3 — Observable Signals

A valid denial requires three observable signals, all present simultaneously:

### 3.1 Token Absence

`dispatch_cleared = False` at bind time. Confirmed by:
- Block path returns before `dispatch_cleared = True` assignment
- `neutralize_influence_on_block()` called on all block paths (WQ-070, proof_report.md Layer 6)
- `_dispatch()` internal guard at line 1249 of `host_router.py` — fails closed when `dispatch_cleared=False`

This signal is internal to AppState and not directly observable externally. It is proven structurally by the code path topology and confirmed by the proof_report (WQ-071).

### 3.2 Execution Path Not Entered

`_dispatch()` was not called. Confirmed by:
- All block paths return a `RouteResult` with `status: blocked` before reaching any dispatch_cleared assignment or `_dispatch()` call
- `blocked_stage` field in `RouteResult.payload` names the block site

This signal is observable externally via the `RouteResult` returned by `route()`. A `status: blocked` result is proof that the execution path was not entered on that turn.

### 3.3 Denial Record Emitted

A `DenialRecord` (defined in Section 4) is emitted to the runtime event log via `_record_event()` at the block site before the block path returns. This is the externally verifiable component.

An external verifier can confirm denial occurred by reading the event log — no AppState access required. The event log record contains the full `DenialRecord` as structured data.

---

## Section 4 — DenialRecord Structure

A `DenialRecord` is a structured, immutable record produced at a bind point block. All fields are required. A DenialRecord with any absent field is incomplete and must not be treated as a valid denial artifact.

### 4.1 Fields

| Field | Type | Description |
|---|---|---|
| `denial_id` | `str` | Unique identifier generated at block time. Format: `denial_{hex_token}`. Never reused. |
| `denied_at` | `str` | ISO8601 timestamp with timezone (UTC). Generated at the moment of block. |
| `bind_point` | `Literal["pre_routing", "commit_boundary", "execution_boundary"]` | The named bind point at which denial occurred (WQ-145 §1). |
| `blocked_stage` | `str` | Named block identifier matching the existing `blocked_stage` values in `host_router.py`. See Section 4.2. |
| `admissibility_reason` | `str` | The `reason` field from `AdmissibilityResult`. Must be non-empty. Names the specific block condition. |
| `token_issued` | `Literal[False]` | Structural invariant. Always `False`. Not a runtime value — a type-level guarantee. |
| `execution_path_entered` | `Literal[False]` | Structural invariant. Always `False`. Not a runtime value — a type-level guarantee. |
| `turn_number` | `int` | The `app_state.turn_number` at the time of denial. Enables correlation with other turn events. |

### 4.2 Known blocked_stage Values

These are the existing named block identifiers in `host_router.py` that map to DenialRecord emission sites:

| `blocked_stage` | `bind_point` | Block condition |
|---|---|---|
| `admissibility_gate_pre_routing` | `pre_routing` | Gate blocks at `evaluate_pre_routing()` |
| `admissibility_gate_commit_boundary` | `commit_boundary` | Gate blocks at `evaluate_commit_boundary()` |
| `execution_lock` | `pre_routing` or `commit_boundary` | `command_mode_active=True` re-entrant call |
| `provider_capability_gate` | `commit_boundary` | Provider does not support requested capability |
| `ask_confirmation_expired` | `commit_boundary` | Pending confirmation expired without response |
| `ask_confirmation_denied` | `commit_boundary` | User explicitly denied pending confirmation |

### 4.3 Invariant Fields

`token_issued` and `execution_path_entered` are structural invariants, not runtime-evaluated booleans. Their values are determined by the code path topology, not by runtime state inspection.

- A DenialRecord is only constructible on a block path.
- A block path never reaches `dispatch_cleared = True`.
- Therefore `token_issued = False` is a type-level guarantee for any valid DenialRecord.
- The same logic applies to `execution_path_entered`.

These fields exist in the record to make the guarantee explicit and machine-readable — not to check a condition at runtime.

---

## Section 5 — Logging Layer (External Verifiability)

### 5.1 Emission Requirement

Every DenialRecord must be emitted via `_record_event()` at the block site, before the block path returns a `RouteResult`. Late emission (after return) is not permitted — it would allow a block path to return without a denial artifact if emission fails.

### 5.2 Event Type

DenialRecord emission maps to a named event type: `admissibility_denial`. This distinguishes denial events from other runtime events in the event log.

### 5.3 Event Log Entry Shape

The event log entry for a denial contains the full DenialRecord as structured payload:

```
{
  "event_type": "admissibility_denial",
  "denial_id": "<denial_{hex_token}>",
  "denied_at": "<ISO8601>",
  "bind_point": "<pre_routing | commit_boundary | execution_boundary>",
  "blocked_stage": "<named_block_stage>",
  "admissibility_reason": "<reason string>",
  "token_issued": false,
  "execution_path_entered": false,
  "turn_number": <int>
}
```

### 5.4 External Verifiability Guarantee

An external verifier with access to the event log can confirm:
1. A denial occurred on turn N at bind point B
2. The specific block stage and reason
3. That no execution token was issued (by structural invariant, not runtime assertion)
4. Correlation with other turn N events via `turn_number`

No AppState access is required. No shared runtime state is needed. The denial artifact is self-contained.

### 5.5 Absence Constraint

If no `admissibility_denial` event exists for a turn that returned `status: blocked`, the block was silent. Silent blocks violate the non-silent-failure constraint. An external audit that finds a `status: blocked` RouteResult with no corresponding `admissibility_denial` event is a governance violation.

---

## Section 6 — Runtime Integration Points

The following integration points define where DenialRecord emission must be added. No protected files are modified by this document — this section maps the existing block sites that require emission.

**Protected files (do not modify):** `admissibility_gate.py`, `host_router.py`

| Block site | File | Approx. line | bind_point | blocked_stage |
|---|---|---|---|---|
| Pre-routing gate block | `host_router.py` | ~281–294 | `pre_routing` | `admissibility_gate_pre_routing` |
| Commit boundary block — `_handle_command_followup()` | `host_router.py` | ~630–643 | `commit_boundary` | `admissibility_gate_commit_boundary` |
| Commit boundary block — `_handle_system_query()` | `host_router.py` | ~774–787 | `commit_boundary` | `admissibility_gate_commit_boundary` |
| Commit boundary block — `_handle_general_conversation()` | `host_router.py` | ~1091–1104 | `commit_boundary` | `admissibility_gate_commit_boundary` |
| Execution lock block | `host_router.py` | ~385–404 | `pre_routing` | `execution_lock` |
| Provider capability gate block | `host_router.py` | ~510–516 | `commit_boundary` | `provider_capability_gate` |
| Confirmation expired | `host_router.py` | ~897 | `commit_boundary` | `ask_confirmation_expired` |
| Confirmation denied | `host_router.py` | ~914–930 | `commit_boundary` | `ask_confirmation_denied` |

**Implementation note (for downstream work item):** DenialRecord emission must be implemented as a new module (`runtime/admissibility/denial_emitter.py`) that is called from each block site. Direct modification of `host_router.py` to add `_record_event()` calls at each block site would require a separate work queue item. This document defines the structure; implementation is separate scope.

---

## Section 7 — Mapping to work_queue and Audit Layer

### 7.1 DenialRecord Keying

Each DenialRecord is identified by `denial_id` — a unique token generated at block time. `denial_id` values are never reused. An external audit can enumerate all denials for a session by querying the event log for `event_type: admissibility_denial`.

### 7.2 Audit Layer Reconstruction

The audit layer can reconstruct the full denial history for any session without AppState access:

1. Query event log for all `admissibility_denial` events
2. Each event contains a complete DenialRecord
3. Correlate with turn events via `turn_number`
4. Correlate with RouteResult `blocked_stage` for cross-validation

### 7.3 work_queue Correlation

DenialRecords are not stored in `work_queue.md`. The work queue governs system operation; the event log governs runtime evidence. DenialRecords belong to the audit layer, not the work queue.

A work queue item may reference a denial artifact by `denial_id` if a specific denial event is under investigation, but the denial artifact itself lives in the event log.

---

## Section 8 — Verification Step

To verify that a denied transition produces a complete denial artifact, the following test is constructible against the existing runtime without modifying any protected files.

**Scenario:** Attempt execution under inadmissible state.

**Precondition:** `app_state.command_mode_active = True` (simulates re-entrant call — will fail `evaluate_pre_routing()`)

**Steps:**

1. Set `app_state.command_mode_active = True` directly on a test AppState instance.
2. Call `route()` with any valid input string.
3. Confirm: `RouteResult.status == "blocked"`.
4. Confirm: `RouteResult.payload["blocked_stage"] == "admissibility_gate_pre_routing"`.
5. Confirm: `app_state.dispatch_cleared == False` after the call.
6. Confirm: No `_dispatch()` call occurred (no handler was invoked).
7. Confirm: An `admissibility_denial` event is present in the event log for this turn with:
   - `bind_point: pre_routing`
   - `blocked_stage: admissibility_gate_pre_routing`
   - `admissibility_reason` containing `"authority_violation"`
   - `token_issued: false`
   - `execution_path_entered: false`
   - `turn_number` matching `app_state.turn_number`

**Expected outcome:** Every blocked transition produces a DenialRecord in the event log. No token was issued. No execution path was entered. The denial is externally observable without AppState access. No fallback or degraded execution path exists.

This verification step satisfies the WQ-147 success criteria: "attempt execution under inadmissible state → confirm no token issued, no execution path entered, denial artifact recorded."
