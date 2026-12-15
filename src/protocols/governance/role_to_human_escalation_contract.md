# Role-to-Human Escalation Contract
# WQ-UNI-197 — Role-to-human escalation contract (org-binding layer with SLA + on-call resolution)

Authority: context/governance/
Depends on:
  context/governance/consequence_ownership_contract.md (WQ-UNI-176 — consequence_owner origin)
  context/governance/role_identity_authority.md (WQ-UNI-179 — role resolution)
  context/governance/product_boundary_contract.md (WQ-UNI-235 — §1.5, §1.8 authoritative boundary)
  context/governance/capability_invariants.md (WQ-UNI-189 — §5 defers definition here)
  context/governance/system_design_invariants.md (WQ-UNI-179 — Invariants 1, 2, 4)
Coordinates with:
  WQ-UNI-201 — escalation transport (placeholder ticket; not yet specified)
  WQ-UNI-214 — DPO-specific routing (placeholder ticket; not yet specified)
Paired wiring ticket: Engineering (this contract's implementation pass).

Date: 2026-04-16

---

## Governing Rule

> **OBEXGATE emits a typed escalation trigger — a violation-bound, severity-tagged,
> consequence-owner-stamped event with complete causal context — and proves
> transport-level send. OBEXGATE does NOT page humans, does NOT define SLAs, does
> NOT run escalation chains, and does NOT rotate on-call. The customer registers
> an operator-role binding per event class; if no binding is resolvable at
> emission time, OBEXGATE raises `UNRESOLVABLE_OPERATOR_ROLE` as a typed
> construction failure. Send-proof and customer-side acknowledgement are two
> distinct signals; both are recorded to the ImmutableEventLog; neither is
> enforced by OBEXGATE.**
>
> **Hard lines — OBEXGATE never crosses these:**
> - OBEXGATE never pages a human directly.
> - OBEXGATE never defines, computes, or enforces an SLA.
> - OBEXGATE never owns the escalation chain or on-call rotation.
> - OBEXGATE never silently drops an escalation trigger — absence of binding is
>   a construction failure, not a log line.
>
> Violation of any hard line is a non-conformant implementation.

---

## Purpose

`product_boundary_contract.md` §1.5 ("Escalation / SLA") and §1.8 ("On-Call Rotation")
declare the OBEXGATE-vs-customer surface for human escalation but defer the
mechanism to WQ-UNI-197. `capability_invariants.md` §5 ("Human Escalation Framing")
asserts the boundary qualitatively but defers the schema, the binding registry,
and the typed failure semantics here.

This contract closes that gap. It defines:

1. The **trigger event schema** OBEXGATE emits.
2. The **operator-role registration contract** the customer owns.
3. The **send-proof vs. acknowledgement** separation.
4. The **typed failure mode** when no binding is resolvable.
5. The **SLA telemetry fields** recorded without enforcement.
6. The **boundary language** that future tickets inherit.

This contract does NOT specify transport (WQ-UNI-201) or DPO-specific routing
(WQ-UNI-214). Those are layered over this contract, not blended into it.

---

## 1. Trigger Event Schema — `EscalationTriggerEvent`

### 1.1 Placement decision

The trigger event schema is defined **inline in this contract**, not in
`context/schemas/`. Rationale:

- `context/schemas/` holds data-object schemas consumed by multiple independent
  surfaces (bridge_packet, memory_event). The escalation trigger is operationally
  coupled to this contract — its field list, its validation, and its failure
  modes are all defined here.
- Existing precedent: `consequence_ownership_contract.md` defines
  `ControlViolationRecord` field contracts inline, not in `context/schemas/`.
- If a future ticket produces a second consumer of this schema outside the
  OBEXGATE emission path, that ticket may lift the schema into
  `context/schemas/escalation_trigger_event.md` as an additive migration.
  This contract then becomes the canonical cross-reference.

### 1.2 Schema definition

```
EscalationTriggerEvent (frozen dataclass; constructed at emission time; immutable)

  event_id                str                    # unique per emission; UUID4 string
  emitted_at              str (ISO8601, UTC)     # monotonic wall-clock at emission
  event_class             str                    # classification key used for binding lookup; §2
  violation_ref           str                    # violation_id from ControlViolationRecord
  control_id              str                    # UCL control being escalated (e.g. "UCL-020")
  severity                str                    # one of: "critical" | "high" | "medium" | "low"
  consequence_owner       str                    # role name from role_descriptions.md (per WQ-UNI-176)
  accountable_role        str                    # role name from role_descriptions.md (per WQ-UNI-176)
  causal_context          dict[str, Any]         # full causal trace payload; see §1.4
  resolved_operator_role  str                    # the customer-side role the binding resolved to; §2
  enforcement_decision_id str                    # decision_id from EnforcementDecision
  trace_id                str                    # runtime trace identifier
  turn_number             int                    # turn number of the violating operation
```

All fields are REQUIRED. No nullable fields. No defaulted fields. No
derived-at-read-time fields. Construction failure discipline matches
`consequence_ownership_contract.md` §1.1–§1.3 (null / empty / unresolvable /
speculative → construction failure).

### 1.3 `event_class` — the binding lookup key

`event_class` is the string customers use to register their operator-role
binding. It is derived deterministically from the violation context at emission
time:

```
event_class := f"{control_id}:{severity}"
```

- Lowercase, colon-separated.
- Example: `"UCL-020:critical"`, `"UCL-013:high"`.
- The derivation is pure and one-way. Customers do not specify `event_class`
  directly in their binding config — they specify the `(control_id, severity)`
  tuple and the runtime derives the key.
- Rationale for coupling severity into the key: a T1 BLOCKED_HARD on UCL-020
  escalates to a different operator role than a T3 BLOCKED_WITH_PATH on the
  same control. The binding map must be able to distinguish.

### 1.4 `causal_context` — full trace payload (no truncation)

`causal_context` MUST include, at minimum:

```
causal_context: {
  trace_id:             str              # mirrors top-level trace_id; included for standalone readability
  turn_number:          int              # mirrors top-level turn_number
  actor_id:             str              # identity that triggered the violation (from ControlViolationRecord)
  submitter:            str | None       # optional — bridge_packet source if known
  violation_payload:    dict             # redacted payload from ControlViolationRecord.redacted_payload
  enforcement_state:    str              # one of EnforcementState values
  resolution_type:      str              # one of ResolutionType values
  unblocking_conditions: list[dict]      # serialized UnblockingCondition list (empty for BLOCKED_HARD)
  preceding_events:     list[dict]       # last N event_log entries for this trace (N defined by transport; OBEXGATE emits full available window)
}
```

- `violation_payload` uses the already-redacted payload from
  `ControlViolationRecord` — no re-exposure of raw PII/SECRET/PHI.
- `preceding_events` carries the full trace window so the customer receives
  context complete enough to act without re-querying OBEXGATE.
- No field in `causal_context` is nullable with the exception of `submitter`,
  which is explicitly `str | None`.

### 1.5 `severity` — closed vocabulary

`severity` is one of exactly four strings:

```
"critical"  — T1 BLOCKED_HARD; immediate human attention required by customer SLA
"high"      — T2 BLOCKED_WITH_PATH or BLOCKED_EXCEPTION; remediation path open
"medium"    — T3 BLOCKED_WITH_PATH; operational; remediation path open
"low"       — informational escalation (future use; not currently emitted)
```

OBEXGATE maps `(tier, enforcement_state)` to severity deterministically. This
mapping lives in the emission module and is covered by replay-determinism tests.
The customer never sees the mapping logic — they see the resolved `severity`.

### 1.6 Frozen-dataclass discipline

`EscalationTriggerEvent` is a frozen dataclass. Construction happens exactly
once per emission. Any downstream consumer (transport, telemetry, event log)
receives the same immutable object — no field mutation, no reconstruction with
modified fields. Matches frozen-dataclass discipline in `EnforcementDecision`
(enforcement_gate.py:146) and `ControlViolationRecord`
(consequence_ownership_contract.md §1).

---

## 2. Operator-Role Registration Contract

### 2.1 Customer-side binding: event_class → operator_role

The customer registers, for each event class they want escalated, the name of
the customer-side operator role that receives the trigger.

```
operator_role_bindings:
  - event_class:    "UCL-020:critical"
    operator_role:  "DataGovernanceLead"
    basis:          "customer governance charter §4.2"
  - event_class:    "UCL-013:high"
    operator_role:  "AuthorityReviewBoard"
    basis:          "customer governance charter §5.1"
  - event_class:    "UCL-011:critical"
    operator_role:  "IncidentResponseLead"
    basis:          "customer SLA framework §2.3"
```

- `event_class` — string matching the `EscalationTriggerEvent.event_class`
  format from §1.3.
- `operator_role` — a **customer-defined** role string. It is NOT validated
  against `role_descriptions.md`. `role_descriptions.md` defines OBEXGATE-side
  roles (Architect, Engineering, Product Steward, etc.); the operator role is
  customer-side and cannot be bounded by an OBEXGATE role registry. Validation
  is limited to: non-empty, non-whitespace, string type.
- `basis` — required non-speculative grounding (customer governance charter
  clause, SLA document section, etc.). Speculative-language pattern rejection
  same as `ownership_basis` in WQ-UNI-176 §1.3.

### 2.2 Registry location (decision)

```
config/customer_bindings/operator_role_bindings.yaml
```

- File-based YAML, customer-owned in the sense that the customer provides the
  content. The file's location inside `runtime_state/` is OBEXGATE-side
  infrastructure; its **content** is customer-side data.
- Loaded once at module import by the emission module. Process restart is
  required to pick up changes. Matches the role_descriptions.md resolver
  discipline (WQ-UNI-179 §3, consequence_ownership_contract.md §5.2).
- Absence of the file → construction failure at module import. The system does
  not start in a state where escalation triggers cannot resolve. This is
  fail-closed per system_design_invariants.md Invariant 3.

### 2.3 Alternatives considered and rejected

| Option | Rejected because |
|---|---|
| In-process dict mutated via API calls | Mutable registry invites ordering-dependent test failures; no audit trail on mutations; violates "Every mutation is audited" (Invariant 4) without adding a mutation-audit layer that's outside this ticket's scope. |
| Customer-provided callable (dependency injection) | Runs customer code inside the OBEXGATE emission hot path. Boundary inversion — customer code inside the governance-plane runtime. A registered callable could raise, loop, or mutate global state. Rejected. |
| Remote lookup (HTTP/gRPC to customer service) | Introduces a network dependency on the governance-critical emission path. Fail-closed on network timeout is correct but the network layer itself is outside this contract's scope and would need its own ticket. |

File-based lookup with module-import load is the only option that is
(a) auditable, (b) deterministic, (c) fail-closed on missing data, and
(d) free of customer-code execution inside the OBEXGATE runtime.

### 2.4 Lookup contract

At emission time, the resolver performs:

```
1. Derive event_class from (control_id, severity) per §1.3.
2. Look up event_class in the binding map.
3. If found: return the operator_role string. Stamp it into
   EscalationTriggerEvent.resolved_operator_role.
4. If not found: raise UnresolvableOperatorRoleError (§4).
```

- No partial match, no glob pattern, no wildcard, no default binding. Exact
  string match only. Matches the "no silent defaults" discipline of Invariant 2.
- Case-sensitive match. Customers who mis-case their event_class get an
  UNRESOLVABLE_OPERATOR_ROLE — a diagnosable failure, not a mysterious miss.

### 2.5 What OBEXGATE stores vs. what the customer stores

| Data | Owner | Location |
|---|---|---|
| `event_class → operator_role` map (the binding itself) | CUSTOMER | `config/customer_bindings/operator_role_bindings.yaml` |
| Operator-role semantics (who `DataGovernanceLead` actually is, email, on-call) | CUSTOMER | Outside OBEXGATE entirely |
| `basis` grounding string | CUSTOMER | Same yaml file |
| The lookup result at emission time | OBEXGATE | Stamped into `EscalationTriggerEvent.resolved_operator_role` |
| Trigger event emission record | OBEXGATE | ImmutableEventLog |

OBEXGATE stores **only the lookup result**, stamped onto the immutable event.
The binding map itself is customer data living in a file OBEXGATE reads. This
preserves the boundary: OBEXGATE does not own the role-to-human mapping; it
owns the lookup and the emission record.

---

## 3. Delivery-Confirmation Semantics

Two signals are distinct. OBEXGATE never collapses them.

### 3.1 Signal 1: SEND-PROOF (OBEXGATE owns)

`SEND-PROOF` is produced when transport (WQ-UNI-201) returns a non-error status
for the escalation trigger. It means: "OBEXGATE handed the event to the
transport layer and the transport reported success."

Recorded to ImmutableEventLog as:

```
event_type:  "escalation_trigger_sent"
payload:
  event_id:              <EscalationTriggerEvent.event_id>
  send_timestamp:        <ISO8601 UTC>
  transport_reference:   <str — opaque; transport-specific>
  violation_ref:         <str>
  event_class:           <str>
  resolved_operator_role: <str>
```

SEND-PROOF is **not** proof that a human saw the event. It is proof that
OBEXGATE fulfilled its emission obligation.

### 3.2 Signal 2: ACKNOWLEDGEMENT (Customer owns)

`ACKNOWLEDGEMENT` is the customer-side signal that a human or a customer
system has received and accepted the event. OBEXGATE does not generate this
signal. OBEXGATE may optionally **record** it to the ImmutableEventLog if the
customer surfaces it through an ingestion hook (out of scope for this
contract — future ticket).

If the customer provides ACK data, the recording shape is:

```
event_type:  "escalation_trigger_acknowledged"
payload:
  event_id:              <EscalationTriggerEvent.event_id>
  ack_timestamp:         <ISO8601 UTC — provided by customer>
  ack_source:            <str — customer-side identity>
  ack_basis:             <str — non-speculative; how the ack was obtained>
```

### 3.3 Why the separation matters

- The customer's SLA is defined over `(send_timestamp, ack_timestamp)` or
  `(send_timestamp, remediation_timestamp)`. OBEXGATE records the two
  timestamps to the ImmutableEventLog and makes no inference about whether
  an SLA was breached.
- If OBEXGATE collapsed SEND-PROOF and ACKNOWLEDGEMENT into a single
  "delivered" flag, the customer would lose the ability to detect the gap
  where transport succeeded but humans never saw the event.
- `product_boundary_contract.md` §1.5 hard-lines "SLA breach response = CUSTOMER."
  The separation here is the structural mechanism that makes §1.5 enforceable.

### 3.4 What OBEXGATE does NOT do

- Does not retry send on transport failure without an explicit policy
  declared in the transport contract (WQ-UNI-201).
- Does not page humans if ACK is absent after some window.
- Does not block enforcement progress waiting for ACK.
- Does not mutate the trigger event after emission.

---

## 4. Typed Failure Mode — `UNRESOLVABLE_OPERATOR_ROLE`

### 4.1 Failure constant

```
UNRESOLVABLE_OPERATOR_ROLE = "UNRESOLVABLE_OPERATOR_ROLE"
```

- String constant at module level in the emission module.
- Naming follows `UNCONSTRUCTABLE_*` precedent from `construction_gates.py:57–74`
  and consequence_ownership_contract.md §4.1, §4.2.

### 4.2 Exception class

```python
class UnresolvableOperatorRoleError(RuntimeError):
    """
    Raised when OBEXGATE cannot resolve an operator-role binding for an
    escalation trigger at emission time. Represents a construction failure
    of the escalation surface — the customer has not registered a binding
    for the event class being escalated.

    Carried data:
      failure_type:     "UNRESOLVABLE_OPERATOR_ROLE"
      event_class:      str   — derived (control_id, severity) key
      control_id:       str   — UCL control being escalated
      severity:         str   — severity tier
      violation_ref:    str   — violation_id
      registered_classes: tuple[str, ...]  — event_classes currently registered; for diagnosis
      detail:           str   — "no binding registered for event_class <X>"
    """
```

- Base class `RuntimeError`, not `ValueError`. Rationale: this is a runtime
  configuration failure (customer has not registered a binding), not a
  caller-argument validation failure.
- Module path: `runtime/compliance/invariant/role_to_human_escalation.py`
  (new additive module — does NOT restructure existing runtime internals).

### 4.3 Raise site

The exception is raised at a **single** location in the OBEXGATE emission
path:

```
runtime/compliance/invariant/role_to_human_escalation.py
  function: emit_escalation_trigger(
              violation_ref: str,
              control_id: str,
              severity: str,
              consequence_owner: str,
              accountable_role: str,
              causal_context: dict,
              enforcement_decision_id: str,
              trace_id: str,
              turn_number: int,
              event_log: ImmutableEventLog,
            ) -> EscalationTriggerEvent

  at the lookup step (§2.4 step 4): if binding is not found, raise
  UnresolvableOperatorRoleError with the payload shape in §4.2.
```

The raise happens **before** `EscalationTriggerEvent` is constructed — the
event cannot be validly constructed without a resolved operator role per §1.2.

### 4.4 Fatality semantics

`UnresolvableOperatorRoleError` is:

- **Fail-closed** — the escalation trigger is NOT emitted; no partial event,
  no placeholder binding, no silent log.
- **NOT swallowed inside OBEXGATE** — the module MUST propagate
  `UnresolvableOperatorRoleError` unconditionally after logging the audit
  event. The catch-log-reraise pattern here satisfies both §9 and §4.4's
  audit-before-raise mandate. "MUST NOT swallow" means MUST NOT extinguish
  propagation; catch-log-reraise is compliant.
- **Logged to ImmutableEventLog** — a separate event_type records the failure
  itself so the audit trail shows "escalation attempted, binding missing":

  ```
  event_type:  "escalation_trigger_unresolvable"
  payload:
    failure_type:       "UNRESOLVABLE_OPERATOR_ROLE"
    event_class:        <str>
    control_id:         <str>
    severity:           <str>
    violation_ref:      <str>
    registered_classes: list[str]
    detail:             <str>
    timestamp:          <ISO8601 UTC>
  ```

- **Does NOT alter the upstream EnforcementDecision.** The enforcement
  decision was correctly produced; only the hand-off to humans failed. The
  upstream caller may choose to treat this as a dispatch failure at the
  operational boundary — that decision is outside this contract and belongs
  to the caller (future ticket).

### 4.5 Why the enforcement decision is NOT rewritten on this failure

If OBEXGATE re-wrote the EnforcementDecision on escalation failure, it would:

- Violate the frozen-dataclass discipline of `EnforcementDecision`.
- Conflate two semantically distinct failures: "enforcement gate evaluated
  correctly" (no change) and "human hand-off failed" (new information).
- Break replay-determinism of the enforcement gate
  (system_design_invariants.md §"Replay determinism").

The audit trail instead carries two events: the correctly-decided
`enforcement_decision` event, and the subsequent `escalation_trigger_unresolvable`
event. The customer reads both.

---

## 5. SLA Telemetry — Recording Without Enforcement

### 5.1 Telemetry fields

OBEXGATE records to the ImmutableEventLog:

| Field | Emitted at | Owner |
|---|---|---|
| `send_timestamp` | `escalation_trigger_sent` event | OBEXGATE |
| `ack_timestamp` | `escalation_trigger_acknowledged` event (if provided) | CUSTOMER (data); OBEXGATE (recording) |
| `event_id` | Both events | OBEXGATE |
| `event_class` | Both events | OBEXGATE |
| `severity` | Both events | OBEXGATE |

### 5.2 What enforcement OBEXGATE does NOT do

- Does NOT compute `(ack_timestamp - send_timestamp)` and compare to any SLA.
- Does NOT emit a "breach" event if `ack_timestamp` is absent after any window.
- Does NOT re-send, re-page, or re-escalate on timeout.
- Does NOT block further enforcement evaluations pending ACK.

The customer queries the ImmutableEventLog to compute SLA conformance. That
computation is customer-side per `product_boundary_contract.md` §1.5
("SLA breach response | CUSTOMER").

### 5.3 Opt-in semantics

SLA telemetry is emitted for every escalation trigger. The `send_timestamp`
is never optional — it is a construction-required field of the
`escalation_trigger_sent` event. The `ack_timestamp` is optional in the sense
that the customer may or may not produce an ACK, but OBEXGATE's recording of
the ACK (when produced) is not optional.

"Opt-in" in the ticket brief refers to whether the customer **uses** the
telemetry, not whether OBEXGATE **emits** it. OBEXGATE always emits; the
customer opts in by reading.

---

## 6. Boundary Language (inherits from product_boundary_contract.md §1.5, §1.8)

Explicit emit/consume statements that future tickets (WQ-UNI-201, WQ-UNI-214,
downstream DPO/incident/response tickets) inherit:

| OBEXGATE EMITS | CUSTOMER CONSUMES |
|---|---|
| `EscalationTriggerEvent` (§1) | Whatever transport the customer integrates with |
| `escalation_trigger_sent` event (§3.1) | Read to compute SLA conformance |
| `escalation_trigger_unresolvable` event (§4.4) | Read to detect missing bindings |
| `escalation_trigger_acknowledged` event (§3.2) | Produce the ACK that populates this event |

| OBEXGATE CONSUMES | CUSTOMER EMITS |
|---|---|
| `config/customer_bindings/operator_role_bindings.yaml` (§2.2) | Customer writes / updates this file |
| Ack data via future ingestion hook (out of scope) | Customer's human-response workflow produces the ACK |

These emit/consume pairs are the **contract interface** between OBEXGATE and
the customer escalation surface. Future tickets MUST NOT re-derive them.

---

## 7. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-176 (`consequence_ownership_contract.md`) | `consequence_owner` and `accountable_role` carried through from ControlViolationRecord into EscalationTriggerEvent. No re-derivation. |
| WQ-UNI-179 (`role_identity_authority.md`) | `consequence_owner` / `accountable_role` are OBEXGATE-side roles validated against `role_descriptions.md`. `operator_role` is customer-side and NOT validated against that file (§2.1). |
| WQ-UNI-189 §5 (`capability_invariants.md`) | This contract defines the structure §5 refers to; update §5 to cite this contract by path once ratified. |
| WQ-UNI-235 §1.5, §1.8 (`product_boundary_contract.md`) | This contract is the mechanism that makes those matrix rows enforceable. No boundary re-derivation. |
| WQ-UNI-197 (this ticket) | Contract-only pass. Wiring is the Engineering handoff (§9). |
| WQ-UNI-201 (placeholder — escalation transport) | Will specify HOW `escalation_trigger_sent` leaves OBEXGATE (webhook, queue, transport). Must consume `EscalationTriggerEvent` as-is; may NOT modify the schema. |
| WQ-UNI-214 (placeholder — DPO-specific routing) | Will specify a DPO-specific `event_class` convention and any DPO-unique fields in `causal_context`. Must be additive to this contract; may NOT collapse the two-signal separation. |
| `escalation_rules.md` (WQ-UNI-initial) | DIFFERENT CONCEPT — execution-layer halt on unexpected_output. Explicitly distinguished to prevent future confusion. This contract governs **human hand-off from the enforcement gate**; escalation_rules.md governs **agent execution loop halt on unexpected output**. |
| `operator_control_surface.md` (WQ-161) | RELATED but distinct. That contract governs what operators CAN do (observe/classify/propose) via OBEXGATE's own UI. This contract governs how OBEXGATE tells customer-registered operators that something happened. Operator-control-surface is inbound (operator → system); this is outbound (system → operator). |

---

## 8. Relationship to System-Wide Design Invariants

| Invariant | How this contract conforms |
|---|---|
| 1 (Null Is a Construction Failure) | `EscalationTriggerEvent` requires all non-optional fields; missing binding → `UNRESOLVABLE_OPERATOR_ROLE`. |
| 2 (No Silent Defaults) | No default operator_role, no wildcard match, no fallback chain. |
| 3 (Detection Failure Is Fail-Closed) | Missing binding yaml at module import → fail at import. Missing binding at emission → typed failure, not silent pass. |
| 4 (Every Mutation Is Audited) | Both the successful send and the unresolvable-binding failure emit events to ImmutableEventLog. |
| 5 (No Parallel Resolution Logic) | Reuses the role_resolver (`runtime/admissibility/role_resolver.py`) for `consequence_owner` / `accountable_role` validation via the already-frozen ControlViolationRecord. New binding lookup is introduced in a **single** emission module — no parallel lookup elsewhere. |

---

## 9. Handoff Packet to Engineering

```yaml
signal: implementation
ticket_ref: WQ-UNI-197-ENG
primary_owner: Engineering
supporting_roles:
  - QA Tester
  - Runtime Truth Keeper
feature_lock_status: exempt (governance-integrity)

task_goal: >
  Wire the role-to-human escalation contract by adding an additive emission
  module in runtime/compliance/invariant/. Implement EscalationTriggerEvent
  (frozen dataclass), the operator-role binding loader, the emit_escalation_trigger
  hook, UnresolvableOperatorRoleError, and ImmutableEventLog emission for the
  three new event types. Do NOT restructure enforcement_gate.py internals; the
  emission module is called from a downstream integration point that the
  Engineering caller selects. Do NOT ship transport (WQ-UNI-201) or DPO
  routing (WQ-UNI-214). Emit to the log only.

inputs:
  - context/governance/role_to_human_escalation_contract.md  (this spec — canonical)
  - context/governance/consequence_ownership_contract.md     (WQ-UNI-176 field origins)
  - context/governance/role_identity_authority.md            (WQ-UNI-179 resolver discipline)
  - context/governance/product_boundary_contract.md          (§1.5, §1.8 boundary)
  - context/governance/system_design_invariants.md           (Invariants 1–5)
  - runtime/compliance/invariant/enforcement_gate.py         (EnforcementDecision shape — read-only; do not modify)
  - runtime/compliance/invariant/writers/control_violation_writer.py  (ControlViolationRecord shape — read-only; do not modify)
  - runtime/admissibility/role_resolver.py                   (existing role resolver — reuse, do not fork)
  - runtime/state/immutable_event_log.py                     (append_event API + EventType enum — extend additively)

files_to_create:
  - runtime/compliance/invariant/role_to_human_escalation.py
      contents:
        - UNRESOLVABLE_OPERATOR_ROLE = "UNRESOLVABLE_OPERATOR_ROLE"  (module constant)
        - class UnresolvableOperatorRoleError(RuntimeError)           (per §4.2)
        - @dataclass(frozen=True) class EscalationTriggerEvent        (per §1.2)
        - _load_operator_role_bindings() -> dict[str, str]            (file loader, module-import, fail-closed)
        - _derive_event_class(control_id, severity) -> str            (per §1.3)
        - _map_tier_state_to_severity(tier, enforcement_state) -> str (per §1.5)
        - emit_escalation_trigger(...) -> EscalationTriggerEvent      (per §4.3)
  - config/customer_bindings/operator_role_bindings.yaml       (template/empty shell; real content is customer-supplied)

files_to_modify_additively:
  - runtime/state/immutable_event_log.py — extend EventType enum:
      escalation_trigger_sent = "escalation_trigger_sent"
      escalation_trigger_unresolvable = "escalation_trigger_unresolvable"
      escalation_trigger_acknowledged = "escalation_trigger_acknowledged"
    Update EventType.category() to classify these under "action" category.
    Do NOT touch any existing enum values.

files_NOT_to_modify:
  - runtime/compliance/invariant/enforcement_gate.py  (do not change evaluate() or _evaluate_impl())
  - runtime/compliance/invariant/writers/control_violation_writer.py  (already frozen per WQ-UNI-177)
  - runtime/admissibility/external_action_hold.py  (consequence_ownership_contract territory)
  - knowledge/wiki/raw/role_descriptions.md  (read-only per WQ-UNI-179)

typed_failure:
  name:           UnresolvableOperatorRoleError
  constant:       UNRESOLVABLE_OPERATOR_ROLE
  module_path:    runtime/compliance/invariant/role_to_human_escalation.py
  base_class:     RuntimeError
  attributes:     [failure_type, event_class, control_id, severity, violation_ref, registered_classes, detail]
  raise_sites:
    - role_to_human_escalation.py → emit_escalation_trigger() → binding-lookup step
      (the ONLY raise site for this failure; no other module raises it)

constraints_hard:
  - MUST NOT modify enforcement_gate.py — emission is a NEW additive hook; integration points are the caller's choice.
  - MUST NOT modify ControlViolationRecord — its fields are already frozen per WQ-UNI-177.
  - MUST NOT introduce a parallel role resolver — reuse runtime/admissibility/role_resolver.py.
  - MUST NOT page humans, retry sends, or implement SLA timers in this module.
  - MUST NOT validate operator_role strings against role_descriptions.md (§2.1 — customer-side role names).
  - MUST NOT default, wildcard-match, or fallback on missing bindings (§2.4).
  - MUST NOT swallow UnresolvableOperatorRoleError — it MUST propagate unconditionally after audit; catch-log-reraise is compliant. "Swallow" means extinguishing propagation without re-raising; any catch-log-reraise pattern is compliant.
  - MUST NOT mutate EscalationTriggerEvent after construction (frozen).
  - MUST NOT write customer binding data — OBEXGATE only reads the yaml file.
  - MUST NOT emit transport-specific payloads — transport is WQ-UNI-201 territory.

constraints_soft (prefer but not blocking):
  - Prefer yaml.safe_load for binding file parsing; reject yaml.load outright.
  - Prefer pure functions for _derive_event_class and _map_tier_state_to_severity so tests can cover them in isolation.
  - Prefer tuple-shaped registered_classes attribute on the exception for deterministic ordering in test assertions.

test_acceptance_shape:
  test_file: tests/test_wq_uni_197_role_to_human_escalation.py
  policy: real-log; use a tmpdir-scoped ImmutableEventLog; NO mocks for event log, NO mocks for binding loader beyond pointing it at a tmpdir yaml.

  required_tests:
    schema_construction:
      - EscalationTriggerEvent construction with complete field set succeeds and is frozen.
      - EscalationTriggerEvent construction rejects empty/null on any required field (consequence_owner, accountable_role, etc.) via the shared discipline.
      - EscalationTriggerEvent.event_class matches _derive_event_class(control_id, severity) exactly.

    severity_mapping:
      - T1 + BLOCKED_HARD → "critical"
      - T2 + (BLOCKED_WITH_PATH or BLOCKED_EXCEPTION) → "high"
      - T3 + BLOCKED_WITH_PATH → "medium"
      - Each mapping is deterministic across 5 repeated evaluations with same input.

    binding_registry:
      - Valid yaml with event_class → operator_role entries loads at module import.
      - Missing yaml file at module import → construction failure (fail-closed).
      - Empty yaml → module loads with empty registry; first emission raises UnresolvableOperatorRoleError.
      - Speculative-language in `basis` field → loader rejects entry with typed failure.
      - operator_role empty/whitespace-only → loader rejects entry with typed failure.

    emission_happy_path:
      - Given a registered event_class, emit_escalation_trigger() returns an EscalationTriggerEvent with resolved_operator_role populated.
      - ImmutableEventLog receives an "escalation_trigger_sent" event with send_timestamp, event_id, violation_ref, event_class, resolved_operator_role.

    emission_unresolvable:
      - Given an unregistered event_class, emit_escalation_trigger() raises UnresolvableOperatorRoleError.
      - The exception carries event_class, control_id, severity, violation_ref, registered_classes (tuple), detail.
      - ImmutableEventLog receives an "escalation_trigger_unresolvable" event with matching fields.
      - The enforcement_decision is NOT rewritten by this failure (caller responsibility; test asserts no mutation attempt).

    audit_trail:
      - Successful emission produces exactly 1 ImmutableEventLog entry of type escalation_trigger_sent.
      - Unresolvable emission produces exactly 1 ImmutableEventLog entry of type escalation_trigger_unresolvable.
      - No event is emitted on a path that neither succeeds nor raises (no silent paths).

    boundary_preservation:
      - operator_role is NOT validated against role_descriptions.md (asserted by a negative test: a customer-supplied role name absent from role_descriptions.md is accepted).
      - consequence_owner and accountable_role ARE validated via role_resolver (asserted by a positive test on valid roles and a negative test on an unknown role).

  coverage_target: 100% line + branch for role_to_human_escalation.py.
  deterministic_replay: all tests that use emit_escalation_trigger MUST use injected now_fn and event_id_fn to assert byte-identical outputs across N>=5 runs. Match the replay-determinism discipline in system_design_invariants.md §"Replay determinism".

stop_condition:
  - role_to_human_escalation.py exists and exports: EscalationTriggerEvent, UnresolvableOperatorRoleError, UNRESOLVABLE_OPERATOR_ROLE, emit_escalation_trigger.
  - config/customer_bindings/operator_role_bindings.yaml exists as a valid empty-or-template file.
  - immutable_event_log.py EventType enum has three new values; category() classifies them as "action".
  - All required_tests above pass on real log (no mocks beyond binding-loader file path).
  - 100% line + branch coverage on role_to_human_escalation.py.
  - No existing test has regressed.
  - No file outside the additive set in files_to_create / files_to_modify_additively has been touched.

handoff_to: QA Tester (per lifecycle: Engineering → QA → Runtime Truth Keeper → Product Steward)

interface_stability_guarantee: >
  The EscalationTriggerEvent field set, the three ImmutableEventLog event types,
  the UnresolvableOperatorRoleError attribute set, the binding file path, the
  binding file shape (event_class / operator_role / basis), the event_class
  derivation rule, and the severity mapping are stable. Engineering may choose
  internal helper shapes and the binding-file parser implementation detail.
  No further WQ-UNI-197 contract revisions will ship once the Engineering pass
  is in flight. Transport (WQ-UNI-201) and DPO routing (WQ-UNI-214) layer OVER
  this contract additively; they do not modify it.
```

---

## 10. Blocking Questions for Product Steward

None at this time. The contract is self-contained given the upstream
dependencies (WQ-UNI-176, WQ-UNI-179, WQ-UNI-189, WQ-UNI-235) all being
ratified. If Engineering surfaces ambiguity during wiring, the ambiguity
routes back here through QA.

Non-blocking follow-ups flagged for later tickets:

1. **Transport (WQ-UNI-201).** This contract assumes transport exists as a
   separate concern. Until WQ-UNI-201 ships, `escalation_trigger_sent` events
   will be emitted on the assumption that transport's `send_timestamp` is
   OBEXGATE's own emission wall-clock time. When WQ-UNI-201 ratifies, the
   contract may need to distinguish "OBEXGATE-emitted" vs. "transport-sent"
   timestamps. The field name `send_timestamp` is intentionally chosen so the
   later split is additive (`send_timestamp`, `transport_sent_timestamp`).

2. **Acknowledgement ingestion hook.** §3.2 reserves the event_type but does
   NOT define how customer-provided ACK enters OBEXGATE. That ingestion
   surface is outside WQ-UNI-197 and should open as its own ticket when a
   concrete customer integration requires it.

3. **DPO routing (WQ-UNI-214).** §7 reserves coordination. No schema change
   is expected — DPO-specific routing is expected to use `event_class` like
   any other binding. If DPO work needs a distinct field on
   `EscalationTriggerEvent`, WQ-UNI-214 files an additive amendment to §1.2.

---

## 11. Authority

This document is the canonical definition for WQ-UNI-197.

Architect owns the field list, the typed failure mode, the two-signal
separation, the binding file shape, and the boundary language.

Engineering implements §9. May choose internal helper details. May not alter
interface surfaces listed in §9's `interface_stability_guarantee`.

QA Tester validates per §9's test_acceptance_shape.

Runtime Truth Keeper verifies no silent-default path, no parallel role
resolver, no cross-boundary mutation of customer state.

Product Steward closes on lifecycle completion.
