# Governance Decision Binding Contract

**Work queue authority:** WQ-235
**Upstream authority:** `canonical/governance/causal_trace_schema.md` (WQ-197), `canonical/governance/denial_as_artifact.md` (WQ-147)
**Downstream dependents:** `runtime/` (execution trace engine), `team/work_queue.json`
**Status:** canonical design record -- do not modify without a new WQ item

---

## Purpose

Defines the structural contract for binding a governance decision to its execution trace, so that the two are created together, queried together, and audited together. The binding is a co-creation invariant in the ImmutableEventLog -- there is no valid governance decision outside a trace, and no trace that carries governance weight without a decision.

This document does not implement emission logic. It defines the schema, the binding protocol, and the atomic creation modes.

---

## Section 1 -- Governance Decision Record Schema

A governance decision is a first-class record with these fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `decision_id` | `str` | Yes | Unique identifier. Format: `gdec_{turn_number}_{sequence}` using the same counter as the trace. |
| `trace_id` | `str` | Yes | Links to the parent causal trace. Must match a `trace_id` in the event log. |
| `turn_number` | `int` | Yes | Correlates with the causal trace and AppState. |
| `governance_action` | `str` | Yes | The governance action taken: `allow`, `block`, `override`, `exception`, `degrade`, `revoke`. |
| `binding_invariant` | `str` | Yes | The structural guarantee this decision enforces: e.g. `trace_exists`, `no_execution_without_attribution`, `override_authorized`. |
| `authoritative_artifact` | `str` | Yes | URI or reference to the source of authority for this decision (e.g. a rule doc URI, WQ item, or governance contract). |
| `created_at` | `str` | Yes | ISO8601 with timezone (UTC). Captured once at decision creation time. |

### 1.1 Governance Action Values

The `governance_action` field is closed. New values require a WQ item and governance amendment.

| Value | Definition |
|---|---|
| `allow` | Execution was allowed after governance evaluation. |
| `block` | Execution was blocked by governance rule. |
| `override` | A blocked path was explicitly overridden by an authorized actor. |
| `exception` | An exception was granted for a specific artifact or context. |
| `degrade` | Authority or access was degraded due to a legitimacy or continuity failure. |
| `revoke` | Authority was revoked. |

### 1.2 Binding Invariant Values

The `binding_invariant` field names the specific structural guarantee this decision enforces. Common values:

| Value | Source |
|---|---|
| `trace_exists` | Governance decision always co-exists with a causal trace. |
| `no_execution_without_attribution` | From `causal_trace_schema.md` Section 3.1. |
| `override_authorized` | Override request was approved by authorized actor. |
| `exception_authorized` | Exception was granted within scope. |

---

## Section 2 -- Binding to Event Log

### 2.1 Event Type Selection

**Decision: Option (b) -- use `governance_decision` as a new unenumerated event type string.**

Rationale:
- The event log schema is flexible via `payload` (per WQ-236). No amendment to `causal_trace_schema.md` is required.
- `governance_decision` is semantically distinct from `rule_decision` (which would mix rule-level and governance-level concerns in the same event type).
- The trace_id links the governance decision to the causal trace without requiring the governance event to be part of the trace sequence itself.
- Using a dedicated event type makes audit queries clean: one event type for governance decisions, separate from trace events.

### 2.2 Event Log Entry Shape

A governance decision is stored as a single event in the ImmutableEventLog:

```
{
  "event_type": "governance_decision",
  "trace_id": "<trace_id from causal trace>",
  "turn_number": <int>,
  "timestamp": "<ISO8601 UTC>",
  "payload": {
    "decision_id": "gdec_{turn_number}_{sequence}",
    "trace_id": "<trace_id>",
    "turn_number": <int>,
    "governance_action": "<action string>",
    "binding_invariant": "<invariant string>",
    "authoritative_artifact": "<URI>",
    "created_at": "<ISO8601 UTC>"
  }
}
```

### 2.3 Trace Link

The `trace_id` field in the governance decision record must match the `trace_id` of the causal trace it governs. The event log index must support querying all governance decisions by `trace_id`.

The governance decision event is not a trace event -- it does not appear in the trace's `sequence` ordering. It is a separate event log entry that references the trace.

### 2.4 No Schema Amendment Required

The event log schema is flexible via `payload`. The `governance_decision` event type stores the full governance decision record in `payload`. The causal trace schema (which enumerates event types for trace events) is unaffected because governance decision events are not trace events -- they are governance-layer events that reference traces.

---

## Section 3 -- Atomic Creation Invariants

Three atomic creation modes are defined. The co-created mode is the default. Individual deployments may select a different mode via configuration, but the mode must be declared before any governance decision is created.

### 3.1 Co-Created Mode (Default)

Both the causal trace and the governance decision are written in the same `append_event` call. This is the only mode that guarantees both records exist together from the moment of first write.

**Protocol:**
1. Both events (trace events + governance decision event) are collected in memory.
2. A single `append_event` call writes all events atomically.
3. If the write fails, neither record exists -- there is no partial state.

**Invariant:** `trace_id` is assigned before the append call. All events share the same `trace_id`.

### 3.2 Trace-First Mode

The causal trace is written first, then the governance decision is appended after. This mode is used when governance evaluation happens after trace capture.

**Protocol:**
1. Write trace events via `append_event`.
2. Write governance decision event via a second `append_event` call.
3. If step 2 fails: the trace exists without a governance decision. This is an incomplete state that must be detected and repaired.

**Repair protocol:** A reconciliation process must detect trace-without-decision and either backfill the decision or emit a `governance_decision_missing` event as a governance violation.

### 3.3 Decision-First Mode

The governance decision is created first with a stub `trace_id`, then the causal trace is created and the decision's `trace_id` is backfilled. This mode is used when governance authority must be established before execution.

**Protocol:**
1. Write governance decision with `trace_id: null` or `trace_id: "pending"` (stub state).
2. Write causal trace via `append_event`, obtaining the real `trace_id`.
3. Update the governance decision's `trace_id` field via a second append (a correction event).

**Constraint:** The stub-to-confirmed transition must happen in the same session. A governance decision with an unconfirmed `trace_id` after session end is a governance violation.

### 3.4 Mode Selection Constraint

The selected mode must be declared at system initialization and applied consistently. Mixing modes within a single session is prohibited.

---

## Section 4 -- Event Type Resolution

**Resolution: Option (b) selected.**

`governance_decision` is a new unenumerated event type string. It is stored in the event log with the full decision record in `payload`. This is the correct choice because:

1. **Semantics:** `rule_decision` (if it existed) would imply a rule was applied. Governance decisions include overrides, exceptions, and revocations that are not rule applications -- they are authority-bound override actions.

2. **Audit clarity:** An auditor querying the event log for `governance_decision` events gets exactly the governance layer, not a mix of rule applications and governance actions.

3. **No schema pollution:** The event log schema is flexible via `payload`. Adding `governance_decision` as an event type string does not require enumerating it in `causal_trace_schema.md`, because governance decision events are not trace events.

4. **Trace independence:** The governance decision event is not part of the trace sequence. Its `trace_id` is a reference, not a participation. The causal trace schema's enumerated event types remain unchanged.

---

## Section 5 -- Constraints

1. No governance decision may be created without a corresponding causal trace. A decision with no trace is invalid.
2. No causal trace that carries a governance action may exist without a governance decision. A trace with a governance action and no decision is incomplete.
3. The `authoritative_artifact` field must reference a resolvable governance document. Unresolvable references are governance violations.
4. The governance decision event is append-only. Retroactive modification of a decision after emission is prohibited.
5. Creation mode (Section 3) must be declared at initialization and applied consistently within a session.
6. The `trace_id` reference in the governance decision must resolve to an existing trace in the event log at the time of creation, except in decision-first stub state (Section 3.3).
