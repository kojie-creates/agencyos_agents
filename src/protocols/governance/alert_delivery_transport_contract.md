# Alert Delivery Transport Contract
# WQ-UNI-201 — Alert delivery transport (pluggable transports with send + confirm + retry semantics and typed SLA-bound failure)

Authority: context/governance/
Depends on:
  context/governance/role_to_human_escalation_contract.md (WQ-UNI-197 — trigger event schema, send-proof vs. acknowledgement separation, boundary language)
  context/governance/governance_authorization_contract.md (WQ-UNI-192 — authorization surface for transport-credential handling and registry mutations)
  context/governance/audit_completeness_invariant.md (WQ-UNI-185 — must-log surface)
  context/governance/system_design_invariants.md (Invariants 1–5)
  runtime/state/immutable_event_log.py (WQ-UNI-191 — signed audit entries)
Coordinates with:
  WQ-UNI-214 — DPO-specific routing (layers atop this contract additively; does not modify)
Paired wiring ticket: Engineering (this contract's implementation pass).

Date: 2026-04-16

---

## Governing Rule

> **OBEXGATE hands an `EscalationTriggerEvent` to a registered delivery
> transport adapter, records proof of handoff, and either receives a transport
> confirmation within a declared SLA or raises the typed failure
> `ALERT_DELIVERY_UNCONFIRMED` — which itself emits to the ImmutableEventLog
> and triggers the WQ-UNI-197 escalation chain. OBEXGATE does NOT implement
> transports, does NOT own transport credentials, does NOT interpret
> transport-specific payloads, and does NOT equate delivery confirmation with
> human acknowledgement. Disabling a transport is an audited governance-plane
> mutation; there is no silent disable.**
>
> **Hard lines — this contract never crosses these:**
> - Send-and-forget is rejected at the interface level (no `send()`-only transport).
> - A transport that does not return a confirmation within SLA is treated as non-confirming.
> - Failure of all eligible transports MUST raise `ALERT_DELIVERY_UNCONFIRMED` — never fail-silent.
> - Disabling a transport is itself an event emitted to the ImmutableEventLog.
> - Credentials MUST NOT live in the repo. Credential sourcing is delegated to WQ-UNI-192.
> - Delivery confirmation is NOT human acknowledgement; WQ-UNI-197 §3 separation is preserved unchanged.
>
> Violation of any hard line is a non-conformant implementation.

---

## Purpose

WQ-UNI-197 defines the escalation trigger event and its emission discipline
but explicitly defers "how `escalation_trigger_sent` leaves OBEXGATE" to this
ticket (role_to_human_escalation_contract.md §7, §10 follow-up 1). Without a
declared transport contract:

- An escalation trigger can be emitted to the event log but never delivered.
- An SLA breach has no typed failure mode — "no delivery" is a silent gap.
- "Send-proof" is theoretical; the field `send_timestamp` records OBEXGATE's
  emission wall-clock, not a transport handoff.

This contract closes that gap. It defines:

1. The **transport interface** (send + confirm + retry semantics).
2. The **reference adapter specifications** for webhook, PagerDuty, Opsgenie.
3. The **SLA-bound typed failure** `ALERT_DELIVERY_UNCONFIRMED`.
4. The **ImmutableEventLog schema** for alert-lifecycle events.
5. The **governance-plane audit contract** for transport enable/disable mutations.
6. The **credential-sourcing boundary** (delegated to WQ-UNI-192).

This contract does NOT specify DPO-specific routing (WQ-UNI-214), does NOT
define human-acknowledgement ingestion (future ticket), and does NOT
implement transports beyond the reference-adapter spec.

---

## 1. Transport Interface — `AlertDeliveryTransport`

### 1.1 Placement decision

The transport interface is defined in runtime code at:

```
runtime/compliance/invariant/alert_delivery_transport.py
```

Rationale:

- OBEXGATE convention places governance-plane runtime at
  `runtime/compliance/invariant/`. The paired WQ-UNI-197 module
  (`role_to_human_escalation.py`) lives there already; the transport interface
  is the direct callee of that module's emission path and is co-located for
  discoverability.
- Concrete adapters are NOT governance-plane code. They live under a
  sibling path — `runtime/compliance/invariant/transports/` — as additive
  modules. The interface is governance; the adapters are plumbing.
- `context/governance/transport_boundary.md` governs the MCP bridge-packet
  transport between Claude host and runtime. It is a **different concept**.
  This contract governs alert delivery from OBEXGATE to customer-side
  paging systems. The two never cross. Cross-reference is captured in §7.

### 1.2 Interface signature (governance surface)

```python
@runtime_checkable
class AlertDeliveryTransport(Protocol):
    """
    Pluggable delivery-transport protocol. Implementations MUST be constructed
    with credentials sourced via WQ-UNI-192; OBEXGATE never embeds secrets.

    All methods are synchronous from OBEXGATE's perspective. Adapter
    implementations may use internal async I/O but MUST present a blocking
    call-site. This preserves the existing single-threaded emission path
    in role_to_human_escalation.emit_escalation_trigger.
    """

    transport_id: str
    """
    Stable string identifier for this transport instance. Used in event
    payloads and the transport registry. Examples: "webhook.primary",
    "pagerduty.tier1", "opsgenie.ops".
    """

    enabled: bool
    """
    True when this transport is currently eligible for dispatch. Flipping
    enabled=False MUST emit 'alert_transport_disabled' to the ImmutableEventLog.
    Flipping enabled=True MUST emit 'alert_transport_enabled'.
    """

    def send(self, event: EscalationTriggerEvent) -> TransportSendHandle:
        """
        Hand the event off to the transport. MUST return a TransportSendHandle
        on success. MUST raise TransportSendError on synchronous failure.
        MUST NOT return None. MUST NOT return a handle lacking a send_timestamp.
        """

    def confirm(self, handle: TransportSendHandle, *, timeout_seconds: float) -> TransportConfirmation:
        """
        Block up to `timeout_seconds` waiting for delivery confirmation from
        the transport. Returns a TransportConfirmation on success. Raises
        TransportConfirmTimeout on SLA breach. Raises TransportConfirmError
        on transport-side failure.

        Note: confirmation here means the TRANSPORT accepted delivery (e.g.,
        PagerDuty acknowledged ingestion). It is NOT human acknowledgement;
        WQ-UNI-197 §3 separation is preserved.
        """

    def describe(self) -> TransportDescriptor:
        """
        Return a descriptor suitable for audit logging. MUST NOT include
        credential material. MUST include transport_id, adapter_kind,
        configured SLA, and retry policy.
        """
```

### 1.3 Companion dataclasses

```python
@dataclass(frozen=True)
class TransportSendHandle:
    transport_id: str           # matches adapter's transport_id
    event_id: str               # EscalationTriggerEvent.event_id
    send_timestamp: str         # ISO8601 UTC — transport handoff wall-clock
    transport_reference: str    # opaque; transport-specific (e.g. PagerDuty dedup_key)

@dataclass(frozen=True)
class TransportConfirmation:
    transport_id: str
    event_id: str
    confirm_timestamp: str      # ISO8601 UTC — transport confirmation wall-clock
    transport_reference: str    # mirrors handle's transport_reference
    confirmation_detail: str    # opaque; transport-specific (e.g. "202 Accepted")

@dataclass(frozen=True)
class TransportDescriptor:
    transport_id: str
    adapter_kind: str           # "webhook" | "pagerduty" | "opsgenie"
    sla_confirm_seconds: float  # the SLA this transport claims it can meet
    max_attempts: int           # retry ceiling (§1.5)
    backoff_policy: str         # human-readable policy summary, e.g. "exponential 1s-30s"
```

All three are **frozen dataclasses**. Construction with null/empty required
string fields rejects per Invariant 1. No defaulted, nullable, or
derived-at-read-time fields (matching
`role_to_human_escalation_contract.md` §1.2 discipline).

### 1.4 Send + confirm separation

`send()` and `confirm()` are two distinct calls. OBEXGATE MUST invoke both.
An adapter that performs both internally inside `send()` (collapsing the
pair) is non-conformant: it prevents OBEXGATE from applying a uniform SLA
and from recording both timestamps.

This is the structural rejection of send-and-forget. A transport cannot
omit `confirm()`. The Protocol makes the method mandatory; an implementation
lacking it fails `isinstance(adapter, AlertDeliveryTransport)`.

### 1.5 Retry semantics

Retry is owned by the **dispatcher**, not individual adapters. Adapters
expose their advertised retry ceiling via `TransportDescriptor.max_attempts`
and `backoff_policy`; the dispatcher consults these and drives the loop.

Dispatcher rules:

- Maximum attempts per transport: `min(adapter.max_attempts, 5)`. Cap
  prevents a misconfigured adapter from producing unbounded retries.
- Backoff: exponential with jitter, clamped to [1s, 30s]. The exact schedule
  is an implementation detail of the dispatcher; the interface guarantees
  `confirm(timeout_seconds=...)` is respected per attempt.
- A transport that raises `TransportSendError` on send is retried up to
  its cap; a `TransportConfirmTimeout` on confirm is retried up to its cap;
  a `TransportConfirmError` (transport-side non-retriable failure) breaks
  the loop for that transport (not for the dispatcher — the dispatcher
  moves to the next eligible transport).
- When all eligible transports have exhausted their retry budgets without
  a `TransportConfirmation`, the dispatcher raises `AlertDeliveryUnconfirmedError`.

### 1.6 Transport registry

The dispatcher consults a registry of eligible transports at emission time.
The registry is loaded at module import from:

```
config/customer_bindings/alert_transport_registry.yaml
```

File shape:

```yaml
alert_transport_registry:
  - transport_id:      "pagerduty.tier1"
    adapter_kind:      "pagerduty"
    enabled:           true
    sla_confirm_seconds: 30
    max_attempts:      3
    priority:          1
    basis:             "customer SLA framework §2.3"
    credential_ref:    "wq_uni_192://credentials/pagerduty_tier1"
  - transport_id:      "opsgenie.ops"
    adapter_kind:      "opsgenie"
    enabled:           true
    sla_confirm_seconds: 30
    max_attempts:      3
    priority:          2
    basis:             "customer SLA framework §2.4"
    credential_ref:    "wq_uni_192://credentials/opsgenie_ops"
  - transport_id:      "webhook.fallback"
    adapter_kind:      "webhook"
    enabled:           true
    sla_confirm_seconds: 30
    max_attempts:      3
    priority:          3
    basis:             "customer governance charter §6.2"
    credential_ref:    "wq_uni_192://credentials/webhook_fallback"
```

Registry rules:

- `transport_id` is a non-empty string, unique within the registry. Duplicate → load failure.
- `adapter_kind` is one of the reference-adapter kinds (§2). Unknown → load failure.
- `enabled` is a boolean; absent → load failure (no default).
- `sla_confirm_seconds`, `max_attempts`, `priority` are positive integers (seconds may be float ≥ 1.0).
- `basis` is a non-empty, non-speculative string (same discipline as WQ-UNI-197 §2.1).
- `credential_ref` is an opaque URI consumed by the WQ-UNI-192 credential resolver. Repo-embedded credentials are rejected at load time (§4).
- Priority governs the dispatcher's attempt order (lower = tried first).
- Absence of the registry file at module import → fail-closed (construction failure).

### 1.7 What OBEXGATE does NOT do at the transport surface

- OBEXGATE does NOT parse transport responses beyond the `TransportConfirmation` dataclass.
- OBEXGATE does NOT reshape `EscalationTriggerEvent` per transport; adapters own adapter-side payload mapping.
- OBEXGATE does NOT retry across process restarts; retries are in-process only. Persistent delivery queuing is a future ticket if ever needed.
- OBEXGATE does NOT store transport credentials; credential resolution is performed by the adapter factory using WQ-UNI-192's credential resolver.

---

## 2. Reference Adapter Specifications

Three reference adapters are declared to bound the interface. Concrete
implementation of these adapters is Engineering's scope on a separate
wiring ticket (post this contract). This contract specifies interface
conformance, not transport vendor SDK detail.

### 2.1 Webhook adapter

```
adapter_kind:           "webhook"
required_credentials:   webhook_url, optional bearer_token (resolved via WQ-UNI-192)
send():                 POST JSON body to webhook_url; body = serialized EscalationTriggerEvent + transport envelope
                        Returns TransportSendHandle with transport_reference = response's idempotency key header
                        or a generated UUID4 if absent.
                        Raises TransportSendError on 4xx/5xx or network error.
confirm():              Default "send-is-confirm" mode: confirmation is synthesized from the 2xx response of send().
                        Explicit-confirm mode (opt-in via registry flag): polls a customer-supplied confirmation URL.
                        Default mode MUST be declared in the registry entry via confirmation_mode: "inline_2xx".
```

Webhook's "inline_2xx" mode is the single acceptable collapse of send and
confirm, and only because the HTTP 2xx return from send IS the transport's
delivery confirmation. OBEXGATE records both timestamps from the same
response; `send_timestamp` is pre-response, `confirm_timestamp` is
post-response. The separation is preserved in the event log even though the
network call is single.

### 2.2 PagerDuty adapter

```
adapter_kind:           "pagerduty"
required_credentials:   routing_key (Events API v2), resolved via WQ-UNI-192
send():                 POST /v2/enqueue with payload mapping:
                          event_class   -> dedup_key
                          severity      -> payload.severity (direct: critical|high|medium|low)
                          violation_ref -> payload.custom_details.violation_ref
                          causal_context -> payload.custom_details.causal_context (redacted)
                        Returns TransportSendHandle; transport_reference = response.dedup_key.
confirm():              PagerDuty Events API returns a synchronous dedup_key; confirmation_mode: "inline_ack".
                        Explicit confirmation (queryinng incident state) is out-of-scope for this adapter;
                        open a follow-up ticket if a customer requires it.
```

### 2.3 Opsgenie adapter

```
adapter_kind:           "opsgenie"
required_credentials:   api_key, resolved via WQ-UNI-192
send():                 POST /v2/alerts with payload mapping:
                          event_class   -> alias
                          severity      -> priority (mapped: critical->P1, high->P2, medium->P3, low->P4)
                          violation_ref -> details.violation_ref
                          causal_context -> details.causal_context (redacted)
                        Returns TransportSendHandle; transport_reference = response.data.requestId.
confirm():              Opsgenie returns 202 + requestId; confirmation_mode: "inline_2xx_requestid".
                        The dispatcher treats 202 as confirmation. Polling the requestId for terminal state
                        is out-of-scope for this adapter (future ticket).
```

### 2.4 Adapter registration

Adapters are registered at module import in a single registry module:

```
runtime/compliance/invariant/transports/__init__.py

_ADAPTER_FACTORIES: Dict[str, Callable[[TransportConfig], AlertDeliveryTransport]] = {
    "webhook":   WebhookAdapter.build,
    "pagerduty": PagerDutyAdapter.build,
    "opsgenie":  OpsgenieAdapter.build,
}
```

The factory accepts a `TransportConfig` (parsed registry entry + resolved
credentials) and returns an `AlertDeliveryTransport` instance. Factories
MUST NOT read secrets from environment variables directly — they receive
already-resolved credentials from the WQ-UNI-192 resolver.

---

## 3. Typed Failure — `ALERT_DELIVERY_UNCONFIRMED`

### 3.1 Failure constant

```python
ALERT_DELIVERY_UNCONFIRMED: str = "ALERT_DELIVERY_UNCONFIRMED"
```

Module-level constant at `runtime/compliance/invariant/alert_delivery_transport.py`.
Naming mirrors `UNRESOLVABLE_OPERATOR_ROLE` (WQ-UNI-197 §4.1) and
`UNCONSTRUCTABLE_*` precedent from construction_gates.py.

### 3.2 Exception class

```python
class AlertDeliveryUnconfirmedError(RuntimeError):
    """
    Raised when OBEXGATE cannot obtain delivery confirmation from any eligible
    transport within the declared SLA for an EscalationTriggerEvent.

    Represents a governance-plane dispatch failure: the escalation trigger
    was correctly constructed and the transport layer was correctly invoked,
    but no transport returned a TransportConfirmation within its SLA. This
    is fail-loud: the enforcement path that invoked emission is notified,
    the failure is logged, and the WQ-UNI-197 escalation chain is triggered
    with the failure itself as a new event class.

    Carried data:
      failure_type:           "ALERT_DELIVERY_UNCONFIRMED"
      event_id:               str   — the EscalationTriggerEvent.event_id
      event_class:            str   — the original event_class
      violation_ref:          str   — violation_id
      severity:               str   — severity of the original trigger
      attempts:               tuple[AlertDeliveryAttempt, ...]  — per-transport per-attempt outcome
      first_attempt_at:       str   — ISO8601 UTC
      last_attempt_at:        str   — ISO8601 UTC
      detail:                 str   — human-readable diagnostic
    """
```

- Base class: `RuntimeError`. This is a runtime delivery failure, not an argument-validation failure.
- The exception is raised exactly once, at a single site in the dispatcher.

### 3.3 `AlertDeliveryAttempt` record

```python
@dataclass(frozen=True)
class AlertDeliveryAttempt:
    transport_id:       str
    adapter_kind:       str
    attempt_number:     int           # 1-based within that transport
    send_timestamp:     str           # ISO8601 UTC
    outcome:            str           # "confirmed" | "send_error" | "confirm_timeout" | "confirm_error"
    confirm_timestamp:  Optional[str] # populated only when outcome == "confirmed"
    detail:             str           # error message or confirmation detail
```

The dispatcher builds the attempt tuple as it walks the registry. On
success, the dispatcher returns normally and the final attempt carries
`outcome == "confirmed"`. On total exhaustion, the tuple is passed into
`AlertDeliveryUnconfirmedError` for diagnosis.

### 3.4 Trigger into WQ-UNI-197 escalation chain

When `AlertDeliveryUnconfirmedError` is raised, the dispatcher MUST, before
propagating, invoke `emit_escalation_trigger` from
`role_to_human_escalation.py` with a second event_class:

```
event_class := f"ALERT_DELIVERY_UNCONFIRMED:{severity}"
```

Rationale: the delivery failure is itself an escalation-worthy event. The
customer registers a binding for this event_class (e.g. "page a different
human when the primary paging surface fails"). The recursion is bounded
by the dispatcher: if the secondary escalation also fails, OBEXGATE logs
`alert_delivery_unconfirmed_unrecoverable` to the ImmutableEventLog and
re-raises. No further recursion.

This is the key structural decision: **delivery failure feeds the
escalation chain rather than being absorbed by it**. The primary
delivery attempt, the failure, and the secondary delivery attempt all
become distinct events in the audit trail.

### 3.5 Fail-loud vs. fail-silent

- Fail-silent is rejected: the dispatcher MUST NOT swallow the exception.
- Fail-loud means: (a) log `alert_delivery_unconfirmed` to ImmutableEventLog,
  (b) trigger the secondary escalation chain per §3.4, (c) propagate the
  exception to the caller.
- The caller (enforcement path that invoked emission) decides what, if
  anything, to do with the propagated exception. That decision is out of
  scope for this contract.

### 3.6 SLA basis

The SLA for confirmation is per-transport, declared in the registry
(`sla_confirm_seconds`). This contract does not impose a global SLA; the
customer-declared per-transport SLA is the governing timer. This preserves
the `product_boundary_contract.md` §1.5 hard line: "SLA definition =
CUSTOMER."

OBEXGATE records timestamps and enforces the per-transport SLA at the
interface level. Whether a customer's business-SLA was met is still a
customer-side computation (WQ-UNI-197 §5).

---

## 4. Credential Sourcing — Delegation to WQ-UNI-192

### 4.1 Boundary

Credentials MUST NOT live in this repo. The registry file
(`alert_transport_registry.yaml`) carries **credential references**, not
credential values. A credential reference is an opaque URI understood by
the WQ-UNI-192 credential resolver:

```
wq_uni_192://credentials/<path>
```

The adapter factory receives the resolved credential material (typically
a dict) from the resolver at construction time. OBEXGATE governance code
never sees the secret string beyond the handoff.

### 4.2 Load-time rejection

The registry loader MUST reject any entry whose `credential_ref` appears
to embed credential material directly. Pattern:

- Reject entries where `credential_ref` contains any of: `password=`,
  `token=`, `api_key=`, `Bearer `, `secret=`, or any value that does not
  begin with `wq_uni_192://`.
- Reject entries where adapter-specific fields (e.g. `routing_key`,
  `api_key`, `webhook_url`) are present directly in the registry entry.
  Adapter configuration outside the scheme-prefixed credential_ref is
  rejected.

This is a structural guard against a well-meaning contributor pasting a
secret into the registry file.

### 4.3 What this contract does NOT specify

- The internal shape of the WQ-UNI-192 resolver (secret backend, rotation,
  audit) is owned by WQ-UNI-192.
- The `wq_uni_192://` scheme may evolve; this contract consumes whatever
  the resolver produces at the adapter-factory boundary.
- If WQ-UNI-192 is not yet wired when this contract lands, the dispatcher
  MUST fail-closed at module import with a typed error stating the
  resolver is unavailable. No fallback to env-vars, no inline credentials,
  no "degraded mode."

---

## 5. ImmutableEventLog Event Schema (Alert Lifecycle)

Five new `EventType` values are required. All classified under the `action`
category (following the precedent set for the three WQ-UNI-197 events in
`immutable_event_log.py:165–169`).

### 5.1 `alert_dispatched`

Emitted when the dispatcher selects a transport and calls `send()`.

```
event_type: "alert_dispatched"
payload:
  event_id:            <EscalationTriggerEvent.event_id>
  transport_id:        <str>
  adapter_kind:        <str>
  attempt_number:      <int>        # 1-based within this transport
  send_timestamp:      <ISO8601 UTC>
  transport_reference: <str>        # opaque; from TransportSendHandle
  event_class:         <str>
  severity:            <str>
  violation_ref:       <str>
```

### 5.2 `alert_confirmed`

Emitted when a transport returns a `TransportConfirmation`.

```
event_type: "alert_confirmed"
payload:
  event_id:            <str>
  transport_id:        <str>
  adapter_kind:        <str>
  attempt_number:      <int>
  send_timestamp:      <ISO8601 UTC>
  confirm_timestamp:   <ISO8601 UTC>
  latency_seconds:     <float>      # confirm - send
  transport_reference: <str>
  confirmation_detail: <str>
  event_class:         <str>
  severity:            <str>
  violation_ref:       <str>
```

### 5.3 `alert_delivery_failed`

Emitted when an individual attempt fails (send error, confirm error, or
confirm timeout) but further transports/attempts remain.

```
event_type: "alert_delivery_failed"
payload:
  event_id:        <str>
  transport_id:    <str>
  adapter_kind:    <str>
  attempt_number:  <int>
  send_timestamp:  <ISO8601 UTC>
  outcome:         <str>   # "send_error" | "confirm_timeout" | "confirm_error"
  detail:          <str>
  event_class:     <str>
  severity:        <str>
  violation_ref:   <str>
```

### 5.4 `alert_delivery_unconfirmed`

Emitted exactly once per escalation trigger that exhausts all eligible
transports without a confirmation. Corresponds to the
`AlertDeliveryUnconfirmedError` raise site.

```
event_type: "alert_delivery_unconfirmed"
payload:
  failure_type:       "ALERT_DELIVERY_UNCONFIRMED"
  event_id:           <str>
  event_class:        <str>
  severity:           <str>
  violation_ref:      <str>
  attempts:           list[dict]    # serialized AlertDeliveryAttempt tuple
  first_attempt_at:   <ISO8601 UTC>
  last_attempt_at:    <ISO8601 UTC>
  detail:             <str>
```

### 5.5 `alert_transport_disabled` / `alert_transport_enabled`

Emitted when a transport's `enabled` state flips. Per §1.2, this is an
audited governance-plane mutation — there is no silent disable.

```
event_type: "alert_transport_disabled" | "alert_transport_enabled"
payload:
  transport_id:    <str>
  adapter_kind:    <str>
  mutation_actor:  <str>                  # role name per role_descriptions.md
  mutation_basis:  <str>                  # non-speculative grounding
  prior_state:     "enabled" | "disabled"
  new_state:       "enabled" | "disabled"
  timestamp:       <ISO8601 UTC>
```

`mutation_actor` MUST be validated via `runtime/admissibility/role_resolver.py`
(the same resolver WQ-UNI-197 uses — no parallel resolver). `mutation_basis`
MUST pass the same speculative-language filter applied to the binding
`basis` field (WQ-UNI-197 §2.1).

---

## 6. Governance-Plane Audit Contract — Transport Enable/Disable

### 6.1 Mutation types

Flipping a transport's `enabled` state is a governance-plane mutation. It
maps into the WQ-UNI-192 mutation-type vocabulary as follows:

| Action | WQ-UNI-192 mutation code | Required role (suggested) |
|---|---|---|
| Disable a transport | `MUTATE_REVOKE` | Runtime Truth Keeper or Architect |
| Re-enable a transport | `MUTATE_APPROVE` | Runtime Truth Keeper or Architect |

Authoritative role assignment is owned by WQ-UNI-192's authorization
matrix (§3 of that contract). This contract adds "alert transport registry"
to the set of governed artifacts and defers enforcement to the
`runtime/admissibility/construction_gates.py` path already established.

### 6.2 File-level mutations

Direct edits to `alert_transport_registry.yaml` outside the audited
mutation path are detectable by the dispatcher's load-time hash check:

- At first load, the dispatcher records a SHA-256 of the registry file to
  the ImmutableEventLog as an `audit_export` event.
- At process restart, the new hash is recorded. A hash change not preceded
  by an `alert_transport_disabled`/`alert_transport_enabled` event pair
  (or a governance-approved `MUTATE_REVISE`) is an integrity anomaly —
  detectable by audit tooling, though not enforced at load time. This
  contract declares the detection surface; enforcement tightening is a
  future ticket if anomalies appear in practice.

### 6.3 Why "no silent disable" matters

If a transport can be silently disabled, a customer can quietly turn off
their paging integration and then experience an SLA breach with no audit
trail of why. This contract hard-lines the visibility: every enable/disable
is an event. The ImmutableEventLog is the system of record; the absence
of a matching event is itself evidence of governance breach.

---

## 7. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-197 (`role_to_human_escalation_contract.md`) | Upstream. This contract consumes `EscalationTriggerEvent` as-is; does not modify. §3 send-proof vs. acknowledgement separation is inherited. §10 follow-up 1 is explicitly resolved here (transport_sent_timestamp is now carried in the `TransportSendHandle`, distinct from OBEXGATE's emission `send_timestamp`). |
| WQ-UNI-192 (`governance_authorization_contract.md`) | Credential sourcing and transport-registry mutation authorization are delegated here. This contract does not re-derive the auth matrix; it adds the alert_transport_registry artifact to WQ-UNI-192's scope via §6. |
| WQ-UNI-185 (audit completeness) | The five new event types MUST be added to the must-log surface registry. This is an additive update to `audit_completeness_invariant.md` and is flagged as a concurrent Engineering sub-task. |
| WQ-UNI-214 (DPO-specific routing) | Layers on top of this contract additively. DPO-specific event_classes flow through the same dispatcher; no schema change expected. |
| `transport_boundary.md` | DIFFERENT CONCEPT. That contract governs the MCP bridge-packet transport between the Claude host and the InnerLight runtime. It does not intersect with alert delivery. Both contracts use the word "transport"; neither references the other's scope. |
| `system_design_invariants.md` | Conformance matrix in §8. |

---

## 8. Relationship to System-Wide Design Invariants

| Invariant | How this contract conforms |
|---|---|
| 1 (Null Is a Construction Failure) | All dataclasses reject null/empty required fields. Registry entries with missing fields fail load. `transport_id`, `event_id`, `send_timestamp` are non-nullable throughout. |
| 2 (No Silent Defaults) | No default transport. No wildcard adapter_kind. No implicit enabling. Registry absence → fail-closed. Unknown adapter_kind → load failure. |
| 3 (Detection Failure Is Fail-Closed) | Missing registry file → fail-closed at module import. Missing credentials → fail-closed at adapter construction. All-transports-failed → typed failure, never silent pass. |
| 4 (Every Mutation Is Audited) | Every enable/disable emits to ImmutableEventLog. Every send, confirm, and attempt-failure emits. The typed failure itself emits. Registry hash changes are logged. |
| 5 (No Parallel Resolution Logic) | Reuses `runtime/admissibility/role_resolver.py` for `mutation_actor` validation. Reuses `role_to_human_escalation.emit_escalation_trigger` for the secondary escalation chain — no parallel emitter. |

---

## 9. Handoff Packet to Engineering

See the role_handoff_schema block produced as a separate artifact alongside
this contract (WQ-UNI-201-ENG). Key stability guarantees are:

- `AlertDeliveryTransport` Protocol field/method names
- `TransportSendHandle`, `TransportConfirmation`, `TransportDescriptor` field sets
- `AlertDeliveryUnconfirmedError` attribute set and `ALERT_DELIVERY_UNCONFIRMED` constant
- Registry file path and shape (`alert_transport_registry.yaml`)
- Five `EventType` enum values (`alert_dispatched`, `alert_confirmed`, `alert_delivery_failed`, `alert_delivery_unconfirmed`, `alert_transport_disabled`, `alert_transport_enabled`)
- Credential-reference scheme (`wq_uni_192://`)
- Secondary escalation event_class convention (`ALERT_DELIVERY_UNCONFIRMED:{severity}`)

Engineering chooses internal dispatcher helper shapes, adapter implementation
detail within the Protocol, and retry scheduling internals. Interface surfaces
listed above do not move once the Engineering pass is in flight.

---

## 10. Blocking Questions for Product Steward

Non-blocking notes flagged during this pass:

1. **WQ-UNI-192 dependency.** This contract declares `wq_uni_192://` as the
   credential-resolution scheme. If WQ-UNI-192's resolver is not yet in a
   state that exposes a stable resolver entry point, Engineering will need
   to land a minimal resolver stub (with fail-closed semantics for
   unresolved references) as part of this ticket's wiring. That stub is NOT
   an implementation of WQ-UNI-192 — it is a contract-boundary shim that
   raises a typed failure if WQ-UNI-192 has not yet shipped. Flagging for
   Product Steward in case WQ-UNI-192 needs to be sequenced first.

2. **Recursive secondary escalation.** §3.4 defines a one-deep recursion:
   the delivery failure itself triggers a new escalation event via
   `emit_escalation_trigger`. If that secondary emission ALSO fails (either
   UnresolvableOperatorRoleError because no binding exists for the new
   event_class, or AlertDeliveryUnconfirmedError because the failure-path
   transports also failed), the dispatcher logs
   `alert_delivery_unconfirmed_unrecoverable` and re-raises the original
   error. This is fail-loud with a bounded recursion depth of 1. Product
   Steward should confirm the depth bound is acceptable; deeper recursion
   would require explicit design (none is proposed).

3. **Adapter implementations beyond reference spec.** This contract
   specifies reference-adapter SHAPES (webhook, PagerDuty, Opsgenie) but
   stops short of vendor-SDK-level fidelity. The Engineering wiring ticket
   implements the Protocol surface and the three reference adapters at
   interface-conformance level. Production customer integrations may
   require per-vendor tuning (e.g. PagerDuty v2 vs v3 routing, Opsgenie
   team routing) that opens as separate tickets. Product Steward should
   know this contract does NOT ship customer-ready adapters; it ships the
   interface and three reference adapters that prove the interface.

4. **Audit-completeness surface update.** §7 notes that WQ-UNI-185's
   must-log surface registry needs to add the five new event types. That
   is a governance document update concurrent with this ticket. Flagging
   so Product Steward sequences the governance-doc edit or routes it as a
   sub-ticket.

---

## 11. Authority

This document is the canonical definition for WQ-UNI-201.

Architect owns the interface Protocol, the typed failure mode, the event
schema, the registry file shape, the credential-reference scheme, and the
secondary-escalation convention.

Engineering implements §9 handoff. May choose internal dispatcher helper
shapes, retry scheduling internals, and adapter vendor-SDK detail inside
the Protocol. May not alter interface surfaces listed in §9.

QA Tester validates per the test matrix in the Engineering handoff packet.

Runtime Truth Keeper verifies: no silent-disable path, no env-var
credential fallback, no transport that skips `confirm()`, no absorbed
`AlertDeliveryUnconfirmedError`, no parallel role resolver, no unbounded
recursion on secondary escalation.

Product Steward closes on lifecycle completion.
