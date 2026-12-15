# Authority Legitimacy Contract

**Work queue authority:** WQ-165
**Upstream authority:** `canonical/governance/admissibility_schema.md` (WQ-146), `canonical/governance/denial_as_artifact.md` (WQ-147)
**Downstream dependents:** admissibility evaluation layer — no admissibility check may begin without a valid `AuthorityLegitimacyResult`
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines a pre-adjudication authority legitimacy layer that determines whether an actor holds legitimate authority over a given state before admissibility evaluation can begin. Authority legitimacy is a required precondition to adjudication — not a component of it.

This document defines: the legitimacy evaluation contract, the input packet, the outcome enum, continuity and degradation rules, context-validity constraints, revocation and supersession semantics, the replayable evaluation function, the binding requirement into the adjudication packet, and the denial record emitted when legitimacy fails.

This document does not implement evaluation logic. It defines the structural constraints that implementation must respect.

**Frozen invariant:** No admissibility evaluation begins without a valid `AuthorityLegitimacyResult`. Authority that is revoked, superseded, degraded, or context-invalid is structurally prevented from reaching adjudication. If this invariant is violated, the system can deterministically admit structurally valid but illegitimate outcomes.

---

## Section 1 — AuthorityLegitimacyContract Definition

The `AuthorityLegitimacyContract` is a required precondition to adjudication. It defines the minimum evaluation that must complete before any admissibility check is reachable.

### 1.1 Evaluation Questions

The legitimacy evaluation answers exactly five questions. All five must be answered. Unanswered questions fail closed to `illegitimate`.

| # | Question | Failure mode |
|---|---|---|
| 1 | Does this actor hold legitimate authority over this state? | No authority basis → `illegitimate` |
| 2 | Is the authority continuous? | Gap in continuity → `degraded` or `illegitimate` |
| 3 | Is the authority non-degraded? | Partial, stale, or broken authority → `degraded` |
| 4 | Is the authority context-valid? | Authority used outside granted domain → `illegitimate` |
| 5 | Can the authority be revoked, superseded, or invalidated? | Revoked → `revoked`; superseded → `superseded`; invalidated → `illegitimate` |

### 1.2 Ordering Constraint

Authority legitimacy evaluation must complete before admissibility evaluation begins. The two are never concurrent. The legitimacy result is an input to the admissibility check — not a side-effect of it, and not inferred during or after it.

```
AuthorityLegitimacyPacket → legitimacy_evaluate() → AuthorityLegitimacyResult
    → if legitimate: proceed to admissibility evaluation
    → if not legitimate: emit AuthorityDenialRecord, halt — admissibility is never reached
```

### 1.3 No Ambient State

Legitimacy evaluation must not read ambient runtime state. All inputs are provided via the `AuthorityLegitimacyPacket` (Section 2). If a required input is absent from the packet, the evaluation fails closed to `unresolved`. No field may be populated by reading AppState, session context, or any mutable runtime structure at evaluation time.

---

## Section 2 — AuthorityLegitimacyPacket

The `AuthorityLegitimacyPacket` is the complete, frozen input to the legitimacy evaluation function. All fields are required. A packet with any absent field is incomplete and must produce `unresolved`.

### 2.1 Fields

| Field | Type | Description |
|---|---|---|
| `actor_id` | `str` | Unique identifier of the actor requesting authority. Not identity — a structural identifier bound to a permission set. |
| `state_id` | `str` | Unique identifier of the state over which authority is claimed. Identifies the specific state node or transition target. |
| `authority_basis` | `str` | Named basis for the authority claim. One of: `granted`, `delegated`, `inherited`, `assumed`. `assumed` always fails closed to `illegitimate`. |
| `provenance_chain` | `list[str]` | Ordered list of authority transfers from root to current actor. Must be non-empty. Each entry is a verifiable authority transfer record identifier. |
| `context_scope` | `str` | The domain within which this authority is valid. Authority cannot travel outside its context_scope. Format: dot-separated domain path (e.g., `runtime.routing.dispatch`). |
| `issued_at` | `str` | ISO8601 timestamp with timezone (UTC). The moment authority was granted or last renewed. |
| `expires_at` | `str \| None` | ISO8601 timestamp with timezone (UTC). If `None`, the `continuity_rule` field governs persistence. If set, authority expires at this time regardless of continuity rule. |
| `continuity_rule` | `Literal["perpetual", "session_bound", "turn_bound", "transition_bound"]` | Governs how authority persists across time and state transitions. See Section 4. |
| `revocation_status` | `Literal["active", "revoked", "pending_revocation"]` | Current revocation state. `revoked` and `pending_revocation` both fail closed. |
| `supersession_status` | `Literal["current", "superseded", "pending_supersession"]` | Whether this authority has been replaced by a newer grant. `superseded` and `pending_supersession` both fail closed. |

### 2.2 Immutability Rule

Once constructed, the `AuthorityLegitimacyPacket` is frozen. No field may be mutated after construction. The evaluation function receives the packet as read-only input. Any mutation attempt is a structural violation.

### 2.3 Provenance Chain Constraint

The `provenance_chain` must satisfy:

1. Non-empty — an empty chain has no root and is `illegitimate`.
2. Ordered — entries are in transfer order from root to current actor.
3. Each entry is a verifiable record identifier — opaque strings are not acceptable.
4. The chain must terminate at `actor_id` — if the final entry does not resolve to the claiming actor, the chain is broken and authority is `illegitimate`.
5. No entry in the chain may itself be revoked or superseded — a broken link anywhere in the chain invalidates the entire chain.

---

## Section 3 — Authority Outcome Enum

The legitimacy evaluation produces exactly one of six outcomes. There are no compound or partial outcomes.

| Outcome | Condition | Effect |
|---|---|---|
| `legitimate` | All five evaluation questions pass. Authority is continuous, non-degraded, context-valid, not revoked, not superseded. | Proceed to admissibility evaluation. |
| `illegitimate` | Actor has no valid authority basis, or authority_basis is `assumed`, or provenance chain is broken, or context is invalid. | Halt. Emit `AuthorityDenialRecord`. Admissibility is never reached. |
| `degraded` | Authority exists but is partial, stale, or has a non-fatal continuity gap. | Halt. Emit `AuthorityDenialRecord`. Admissibility is never reached. |
| `revoked` | `revocation_status` is `revoked` or `pending_revocation`. | Halt. Emit `AuthorityDenialRecord`. Admissibility is never reached. |
| `superseded` | `supersession_status` is `superseded` or `pending_supersession`. | Halt. Emit `AuthorityDenialRecord`. Admissibility is never reached. |
| `unresolved` | Required field absent, evaluation raises exception, or evaluation cannot determine status. | Fails closed → treated as `illegitimate`. Halt. Emit `AuthorityDenialRecord`. |

### 3.1 No Pass-Through for Non-Legitimate Outcomes

Only `legitimate` permits progression to admissibility. All other outcomes — including `degraded` — halt the pipeline. There is no "degraded but proceed" path. Degraded authority is a named failure, not a reduced permission.

### 3.2 Unresolved Fails Closed

`unresolved` is not a neutral state. It is a failure to determine legitimacy, which is treated as `illegitimate` for execution purposes. The distinction is preserved in the outcome enum for audit and diagnostic purposes — the execution effect is identical.

---

## Section 4 — Continuity Rules

Continuity governs how authority persists across time, state transitions, and handoffs. The `continuity_rule` field in the packet determines which rule applies.

### 4.1 Continuity Rule Definitions

| Rule | Persistence behavior | Expiry condition |
|---|---|---|
| `perpetual` | Authority persists indefinitely until explicitly revoked or superseded. | Revocation or supersession only. |
| `session_bound` | Authority persists for the duration of the session in which it was granted. | Session end, revocation, or supersession. |
| `turn_bound` | Authority persists for a single turn. Must be re-evaluated on each new turn. | Turn boundary crossing, revocation, or supersession. |
| `transition_bound` | Authority persists until the state it governs undergoes a transition. | State transition on `state_id`, revocation, or supersession. |

### 4.2 Continuity Verification

Continuity is verified by checking:

1. **Time validity:** If `expires_at` is set, current evaluation time must be before `expires_at`. Expired authority is `degraded` if the gap is within a grace window defined by the continuity rule, or `illegitimate` if no grace window exists.
2. **Scope persistence:** The `context_scope` at evaluation time must match the `context_scope` in the packet. Scope drift — where the evaluation context has changed but the authority packet has not been reissued — is `degraded`.
3. **Chain integrity:** Every entry in `provenance_chain` must still be valid (not revoked, not superseded) at evaluation time. A broken upstream link degrades or invalidates downstream authority.

### 4.3 Handoff Continuity

When authority transfers from one actor to another (handoff), the following must hold:

1. The transferring actor must hold `legitimate` authority at the moment of transfer.
2. The transfer must produce a new `AuthorityLegitimacyPacket` for the receiving actor with the transfer appended to `provenance_chain`.
3. The receiving actor's authority is not valid until the new packet passes legitimacy evaluation independently.
4. The transferring actor's authority is either revoked or superseded by the transfer — dual-authority (two actors holding simultaneous legitimate authority over the same state) is not permitted unless the `context_scope` is non-overlapping.

---

## Section 5 — Degradation Rules

Degradation identifies authority that exists but is structurally compromised. Degraded authority is a named failure state — not a reduced permission level.

### 5.1 Degradation Conditions

| Condition | Description |
|---|---|
| **Partial authority** | Actor holds authority over a subset of `state_id` but claims authority over the full state. |
| **Stale authority** | `issued_at` predates a state transition on `state_id` and `continuity_rule` is `transition_bound`. Authority was not reissued after the transition. |
| **Expired with grace** | `expires_at` has passed but is within a continuity-rule-specific grace window. Authority is not yet `illegitimate` but is not `legitimate` either. |
| **Broken upstream link** | An entry in `provenance_chain` has been revoked or superseded, but the current actor's grant has not yet been formally invalidated. |
| **Scope drift** | The `context_scope` in the packet no longer matches the evaluation context due to a domain restructuring that occurred after `issued_at`. |

### 5.2 Degradation Is Not Recoverable In-Flight

A degraded authority cannot be promoted to `legitimate` during the same evaluation. The actor must obtain a new `AuthorityLegitimacyPacket` — either through re-grant, renewal, or re-delegation — and submit it for fresh evaluation.

---

## Section 6 — Context-Validity Rules

Authority is bound to a context and cannot travel across domains by assumption.

### 6.1 Context Binding

The `context_scope` field defines the domain within which authority is valid. Context-validity evaluation checks:

1. **Scope containment:** The operation being authorized must fall within `context_scope`. An authority granted for `runtime.routing` is not valid for `runtime.persistence`. Scope is matched by prefix — `runtime.routing` covers `runtime.routing.dispatch` but not `runtime.persistence`.
2. **No implicit broadening:** An authority packet with `context_scope = runtime.routing` cannot be used to authorize operations at `runtime` (the parent scope). Authority flows downward (to sub-scopes) but never upward.
3. **No cross-domain transfer:** Authority in one context_scope cannot be cited as basis for authority in a disjoint scope. Cross-domain authority requires a separate grant with its own provenance chain.

### 6.2 Context Mismatch Outcome

If the operation's required scope is not contained within `context_scope`, the outcome is `illegitimate` — not `degraded`. Context mismatch is a hard boundary, not a soft degradation.

---

## Section 7 — Revocation, Invalidation, and Supersession Semantics

### 7.1 Revocation

Revocation is the explicit withdrawal of authority by a revoking actor.

- `revocation_status = "revoked"` → outcome is `revoked`. No further evaluation needed.
- `revocation_status = "pending_revocation"` → outcome is `revoked`. Pending revocation fails closed — authority under pending revocation is not usable.
- Revocation is immediate upon recording. There is no grace period.
- Revocation of any entry in the `provenance_chain` invalidates all downstream authority. If actor A's authority is revoked, any authority delegated by A to B, and by B to C, is also invalidated.

### 7.2 Invalidation

Invalidation is the structural loss of authority due to conditions outside the actor's control.

- Provenance chain breakage (upstream revocation or supersession) invalidates downstream authority.
- Context scope elimination (the domain no longer exists) invalidates authority in that domain.
- State deletion (the `state_id` no longer exists) invalidates authority over that state.
- Invalidation produces `illegitimate` — it is not a named outcome because invalidation is always the result of another named condition (revocation, supersession, or structural change).

### 7.3 Supersession

Supersession occurs when a newer authority grant replaces an existing one for the same `(actor_id, state_id, context_scope)` tuple.

- `supersession_status = "superseded"` → outcome is `superseded`. The older grant is no longer valid.
- `supersession_status = "pending_supersession"` → outcome is `superseded`. Pending supersession fails closed.
- Supersession does not retroactively invalidate actions taken under the prior authority. It prevents future use of the prior authority.
- Only the most recent non-revoked, non-superseded grant for a given `(actor_id, state_id, context_scope)` tuple is valid.

### 7.4 Fail-Closed Rule

Revocation and supersession both fail closed:

- `pending_revocation` is treated as `revoked`.
- `pending_supersession` is treated as `superseded`.
- If revocation or supersession status cannot be determined (e.g., the revocation registry is unreachable), the outcome is `unresolved`, which fails closed to `illegitimate`.

There is no path from uncertain revocation or supersession status to `legitimate`.

---

## Section 8 — Replayable Evaluation Function

The legitimacy evaluation function operates on frozen inputs only and produces deterministic outputs.

### 8.1 Function Signature

```
legitimacy_evaluate(packet: AuthorityLegitimacyPacket) → AuthorityLegitimacyResult
```

### 8.2 Determinism Rule

Given an identical `AuthorityLegitimacyPacket`, the function must return the same `AuthorityLegitimacyResult` across hosts, versions, and time. There are no probabilistic, session-dependent, or host-specific code paths. The function is pure — it reads only the packet and produces only the result.

### 8.3 Replayability

Any `AuthorityLegitimacyPacket` that was evaluated in production can be re-evaluated offline with the same function and will produce the same result. This enables:

1. Post-hoc audit of legitimacy decisions.
2. Cross-host verification of legitimacy outcomes.
3. Regression testing against historical authority packets.

### 8.4 Evaluation Order

The function evaluates the five questions (Section 1.1) in the following order. Evaluation short-circuits on the first non-`legitimate` determination:

1. **Revocation check:** If `revocation_status != "active"` → `revoked`.
2. **Supersession check:** If `supersession_status != "current"` → `superseded`.
3. **Authority basis check:** If `authority_basis == "assumed"` or `provenance_chain` is invalid → `illegitimate`.
4. **Context-validity check:** If operation scope is not within `context_scope` → `illegitimate`.
5. **Continuity check:** If authority has expired, drifted, or has a broken upstream link → `degraded` or `illegitimate` per Section 5 rules.

If all five checks pass → `legitimate`.

---

## Section 9 — AuthorityLegitimacyResult

The `AuthorityLegitimacyResult` is the output of the legitimacy evaluation function. It is bound into the adjudication packet as a required precondition to admissibility evaluation.

### 9.1 Fields

| Field | Type | Description |
|---|---|---|
| `legitimacy_id` | `str` | Unique identifier for this evaluation. Format: `legit_{hex_token}`. Never reused. |
| `evaluated_at` | `str` | ISO8601 timestamp with timezone (UTC). The moment evaluation completed. |
| `actor_id` | `str` | Copied from the input packet. Identifies the actor whose authority was evaluated. |
| `state_id` | `str` | Copied from the input packet. Identifies the state over which authority was claimed. |
| `context_scope` | `str` | Copied from the input packet. The domain within which authority was evaluated. |
| `outcome` | `Literal["legitimate", "illegitimate", "degraded", "revoked", "superseded", "unresolved"]` | The evaluation result. See Section 3. |
| `outcome_reason` | `str` | Human-readable explanation of the outcome. Must be non-empty. Names the specific condition that determined the outcome. |
| `evaluation_inputs_hash` | `str` | Deterministic hash of the full `AuthorityLegitimacyPacket`. Enables replay verification — re-hashing the same packet must produce the same hash. |
| `short_circuit_stage` | `int \| None` | The evaluation stage (1–5) at which short-circuit occurred. `None` if all five stages were evaluated (i.e., outcome is `legitimate`). |

### 9.2 Binding Requirement

The `AuthorityLegitimacyResult` must be present in the adjudication packet before admissibility evaluation begins. An adjudication packet without a bound `AuthorityLegitimacyResult` is structurally incomplete and must not proceed to admissibility.

- If `outcome == "legitimate"`: the adjudication packet may proceed to admissibility evaluation.
- If `outcome != "legitimate"`: the adjudication packet is halted. An `AuthorityDenialRecord` is emitted (Section 10). Admissibility evaluation is never reached.

### 9.3 Immutability Rule

Once produced, the `AuthorityLegitimacyResult` is frozen. It cannot be modified, overridden, or reissued for the same evaluation. A new evaluation requires a new `AuthorityLegitimacyPacket` and produces a new `AuthorityLegitimacyResult` with a new `legitimacy_id`.

---

## Section 10 — AuthorityDenialRecord

When legitimacy evaluation produces a non-`legitimate` outcome, an `AuthorityDenialRecord` is emitted. This is a pre-adjudication denial — it occurs before admissibility evaluation and is structurally distinct from the `DenialRecord` defined in WQ-147.

### 10.1 Fields

| Field | Type | Description |
|---|---|---|
| `authority_denial_id` | `str` | Unique identifier. Format: `auth_denial_{hex_token}`. Never reused. |
| `denied_at` | `str` | ISO8601 timestamp with timezone (UTC). The moment denial was recorded. |
| `legitimacy_id` | `str` | References the `AuthorityLegitimacyResult` that produced this denial. |
| `actor_id` | `str` | The actor whose authority was denied. |
| `state_id` | `str` | The state over which authority was denied. |
| `context_scope` | `str` | The domain within which authority was evaluated. |
| `outcome` | `Literal["illegitimate", "degraded", "revoked", "superseded", "unresolved"]` | The non-legitimate outcome. |
| `outcome_reason` | `str` | The specific condition that produced the denial. Copied from `AuthorityLegitimacyResult.outcome_reason`. |
| `adjudication_reached` | `Literal[False]` | Structural invariant. Always `False`. Adjudication was never reached. |
| `admissibility_evaluated` | `Literal[False]` | Structural invariant. Always `False`. Admissibility was never evaluated. |

### 10.2 Emission Requirement

The `AuthorityDenialRecord` must be emitted to the runtime event log before the evaluation path returns. Late emission is not permitted. The event type is `authority_legitimacy_denial`, distinct from `admissibility_denial` (WQ-147).

### 10.3 Event Log Entry Shape

```
{
  "event_type": "authority_legitimacy_denial",
  "authority_denial_id": "<auth_denial_{hex_token}>",
  "denied_at": "<ISO8601>",
  "legitimacy_id": "<legit_{hex_token}>",
  "actor_id": "<actor_id>",
  "state_id": "<state_id>",
  "context_scope": "<context_scope>",
  "outcome": "<illegitimate | degraded | revoked | superseded | unresolved>",
  "outcome_reason": "<reason string>",
  "adjudication_reached": false,
  "admissibility_evaluated": false
}
```

### 10.4 Observable Denial Guarantee

Pre-adjudication denial is observable as a named artifact — not an implicit failure. An external verifier with access to the event log can confirm:

1. Authority was denied for actor A over state S in context C.
2. The specific outcome and reason.
3. That adjudication was never reached.
4. That admissibility was never evaluated.
5. Correlation with the `AuthorityLegitimacyResult` via `legitimacy_id`.

No AppState access is required.

### 10.5 Absence Constraint

If a non-`legitimate` outcome was produced but no `authority_legitimacy_denial` event exists in the event log, the denial was silent. Silent pre-adjudication denials violate the observable-denial invariant and constitute a governance violation.

---

## Section 11 — Pipeline Integration

The authority legitimacy layer inserts into the existing adjudication pipeline as follows:

```
Input → AuthorityLegitimacyPacket construction
     → legitimacy_evaluate()
     → AuthorityLegitimacyResult
         ├── legitimate → bind result into adjudication packet
         │                → proceed to admissibility evaluation (WQ-146)
         │                    → admissible → dispatch_cleared = True → execution
         │                    → inadmissible → DenialRecord (WQ-147) → non-event
         │                    → unresolved → DenialRecord (WQ-147) → non-event
         └── not legitimate → AuthorityDenialRecord emitted
                             → halt — admissibility is never reached
```

### 11.1 No Bypass Path

There is no code path from input to admissibility evaluation that does not pass through legitimacy evaluation. Bypassing legitimacy evaluation is a structural violation — it enables admission of structurally valid but illegitimate outcomes.

### 11.2 No Retroactive Evaluation

Authority legitimacy is never evaluated after admissibility. If admissibility has already begun, it is too late to question authority. The ordering constraint (Section 1.2) is absolute.

---

## Section 12 — Verification Step

Three test cases covering the primary evaluation paths. All cases are constructible from frozen `AuthorityLegitimacyPacket` inputs without ambient runtime state.

### Case 1 — Legitimate authority proceeds to admissibility

- **Packet:** `actor_id` valid, `state_id` valid, `authority_basis = "granted"`, `provenance_chain` intact and terminating at actor, `context_scope` matches operation, `revocation_status = "active"`, `supersession_status = "current"`, `continuity_rule = "session_bound"`, `expires_at` in the future.
- **Expected output:** `AuthorityLegitimacyResult.outcome = "legitimate"`.
- **Expected effect:** Result bound into adjudication packet. Admissibility evaluation proceeds.

### Case 2 — Revoked authority halts before admissibility

- **Packet:** All fields valid except `revocation_status = "revoked"`.
- **Expected output:** `AuthorityLegitimacyResult.outcome = "revoked"`, `short_circuit_stage = 1`.
- **Expected effect:** `AuthorityDenialRecord` emitted with `outcome = "revoked"`. Admissibility evaluation never reached. `adjudication_reached = False`. `admissibility_evaluated = False`.

### Case 3 — Context-invalid authority halts before admissibility

- **Packet:** All fields valid, `revocation_status = "active"`, `supersession_status = "current"`, but `context_scope = "runtime.routing"` while the operation requires `runtime.persistence`.
- **Expected output:** `AuthorityLegitimacyResult.outcome = "illegitimate"`, `short_circuit_stage = 4`, `outcome_reason` containing `"context_scope_mismatch"`.
- **Expected effect:** `AuthorityDenialRecord` emitted with `outcome = "illegitimate"`. Admissibility evaluation never reached.

### Case 4 — Replay produces identical result

- **Packet:** Same frozen packet as Case 1.
- **Expected output:** Same `AuthorityLegitimacyResult` with identical `outcome`, `outcome_reason`, and `evaluation_inputs_hash`. Only `legitimacy_id` and `evaluated_at` may differ (they are per-evaluation).

This verification step satisfies the WQ-165 success criteria: no admissibility evaluation begins without a valid `AuthorityLegitimacyResult`; same frozen packet yields the same result across hosts; revoked and context-invalid authority cannot reach adjudication; pre-adjudication denial is observable as a named artifact.
