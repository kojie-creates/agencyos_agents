# WQ-UNI-223 — Event-Triggered Reporting (Critical Violation Immediate Reports)

## Architect — Structural Design Output

**Date:** 2026-04-16
**Signal:** `structural_design`
**Status:** `open` -> Architectural authority exercised
**Primary Owner:** Architect
**Depends on:** WQ-UNI-201 (alert delivery transport), WQ-UNI-222 (scheduled reporting infrastructure)
**Coordinates with:** WQ-UNI-194 (PII redaction), WQ-UNI-204 (report delivery residency)

---

## Governing Rule

> **When a Tier-1 or Tier-2 escalation event fires, OBEXGATE dispatches an immediate
> alert via WQ-UNI-201 transports FIRST, then asynchronously generates a full
> violation report. The alert delivery path is never blocked by report generation.
> Triggered reports are themselves audited events with the same ImmutableEventLog
> discipline as all other governance events. The report delivery path reuses
> WQ-UNI-201 transports and is subject to the same delivery-confirmation semantics.
> When the same event appears in both a triggered report and a scheduled report
> (WQ-UNI-222), deduplication prevents duplicate notification while preserving
> both records in the audit trail.**

---

## 1. Purpose

WQ-UNI-223 defines the event-triggered reporting contract for critical violations.
It answers:

1. Which event types trigger immediate reports
2. What content those reports contain (violation context, causal trace, ownership, recommended actions)
3. How reports are delivered (via WQ-UNI-201 transports with confirmation)
4. How deduplication works when the same event appears in both triggered and scheduled reports
5. How triggered reports themselves become audited events

This contract complements WQ-UNI-222 (scheduled reporting) — together they cover
all reporting modes. This contract does NOT modify WQ-UNI-201; it reuses it.

---

## 2. Trigger Event Taxonomy

### 2.1 Tier-1 Trigger Events (Immediate Report Required)

These events ALWAYS produce an immediate triggered report:

| Event Class | Source Ticket | Severity | Description |
|---|---|---|---|
| `TIER1_VIOLATION_DETECTED` | WQ-UNI-215 (breach detection) | CRITICAL | Tier-1 governance boundary crossed |
| `ADVERSARIAL_INPUT_DETECTED` | WQ-UNI-190 (adversarial input) | CRITICAL | Malicious or manipulative input detected |
| `AUTHORITY_BOUNDARY_VIOLATION` | WQ-UNI-186 (Tier-2 escalation) | CRITICAL | Actor exceeded granted authority scope |
| `COMMIT_BOUND_BYPASS` | WQ-UNI-186 (Tier-2 escalation) | CRITICAL | Commit-boundary enforcement was bypassed |
| `INVARIANT_BREAK_DETECTED` | WQ-UNI-215 (breach detection) | CRITICAL | Runtime invariant violated |
| `ALERT_DELIVERY_UNCONFIRMED` | WQ-UNI-201 §3 | CRITICAL | All transports failed to confirm alert delivery |

### 2.2 Tier-2 Trigger Events (Escalation-Path Immediate Reports)

These events produce an immediate triggered report as part of the WQ-UNI-197 escalation chain:

| Event Class | Source Ticket | Severity | Description |
|---|---|---|---|
| `ESCALATION_TIER2_TRIGGERED` | WQ-UNI-186 | HIGH | Tier-2 escalation threshold reached |
| `OPERATOR_ROLE_UNRESOLVABLE` | WQ-UNI-197 | HIGH | No resolvable operator for escalation |
| `GOVERNANCE_DECISION_OVERRIDE` | WQ-UNI-186 | HIGH | Authorized override of governance decision |

### 2.3 Triggering Rule

```
IF event.event_class IN TIER1_TRIGGERS OR event.event_class IN TIER2_TRIGGERS:
    dispatch_immediate_report(event)
```

The trigger evaluation happens at the enforcement emission site, BEFORE the
EscalationTriggerEvent is handed to the WQ-UNI-201 dispatcher.

---

## 3. Report Content Schema

### 3.1 Immediate Report Document Structure

```python
@dataclass(frozen=True)
class ImmediateReport:
    report_id: str               # UUID v4 — unique per report instance
    triggered_by_event_id: str  # EscalationTriggerEvent.event_id that triggered this report
    triggered_by_event_class: str
    generated_at: str            # ISO8601 UTC — report generation timestamp
    triggered_at: str            # ISO8601 UTC — original event timestamp

    # Full violation context
    violation_context:
        violation_id: str
        violation_type: str      # matches event_class
        severity: str            # CRITICAL | HIGH
        description: str         # human-readable violation description
        raw_payload: dict         # full event payload (PII-redacted per WQ-UNI-194 at egress)

    # Causal trace from PRISM
    causal_trace:
        trace_id: str
        sequence: list[TraceSegment]   # ordered list of causal chain segments
        root_cause: str           # root cause summary
        contributing_factors: list[str]
        input_state_summary: str
        governance_decision_summary: str

    # Ownership chain
    ownership_chain:
        violating_actor_id: str | null   # null if system-generated
        violating_actor_role: str
        owner_id: str
        operator_id: str | null
        escalated_to: str | null        # role or human EscalationTarget

    # Recommended actions
    recommended_actions:
        immediate: list[str]     # actions to take within 1 hour
        short_term: list[str]     # actions to take within 24 hours
        long_term: list[str]      # actions to take within 7 days

    # Delivery metadata
    delivery_metadata:
        transport_id: str         # which WQ-UNI-201 transport delivered this report
        delivery_confirmed: bool
        delivery_confirmed_at: str | null  # ISO8601 UTC
        report_recipient_role: str
        report_recipient_contact: str  # redacted at egress per WQ-UNI-194

    # Deduplication
    deduplication:
        scheduled_report_id: str | null  # WQ-UNI-222 scheduled report containing same event
        deduplication_key: str     # hash(event_id + violation_id) — stable across report types
        is_duplicate_of_scheduled: bool  # true if this event also appears in a scheduled report
```

### 3.2 TraceSegment Structure

```python
@dataclass(frozen=True)
class TraceSegment:
    segment_id: str         # position in sequence (0-indexed)
    step_type: str           # "input_validation" | "authority_check" | "rule_evaluation" | "decision" | "enforcement"
    step_label: str          # human-readable step label
    inputs: dict             # inputs to this step
    outputs: dict            # outputs / decisions from this step
    rule_id: str | null      # applicable rule if any
    verdict: str             # "pass" | "fail" | "bypass" | "override"
    causalRelevance: str      # "direct" | "contributing" | "incidental"
```

### 3.3 PII Handling at Content Level (WQ-UNI-194 Coordination)

The `raw_payload` and `ownership_chain` fields contain PII. The rule:

- **Report generation**: Full fidelity, no redaction (internal audit trail)
- **Report delivery via WQ-UNI-201 transport**: PII redaction applied at transport payload mapping step (WQ-UNI-194 redaction adapter)
- **Scheduled report (WQ-UNI-222)**: WQ-UNI-194 redaction applied at aggregation time, not at this layer

This mirrors the Art. 12 binding pattern from WQ-UNI-207: canonical log is full-fidelity,
egress applies redaction.

---

## 4. Delivery Contract (WQ-UNI-201 Transport Reuse)

### 4.1 Transport Selection

Triggered reports use the SAME transport registry as WQ-UNI-201 alerts.
The dispatcher is shared:

```
runtime/compliance/invariant/report_delivery_dispatcher.py
```

The dispatcher is invoked with a `ReportDeliveryRequest`:

```python
@dataclass(frozen=True)
class ReportDeliveryRequest:
    report: ImmediateReport
    transport_id: str        # from transport registry
    report_kind: str         # "immediate_triggered" — distinguishes from alert delivery
```

### 4.2 Delivery Semantics

Identical to WQ-UNI-201 alert delivery:

1. `send(report)` — hands `ImmediateReport` to the transport adapter
2. `confirm(handle, timeout_seconds)` — waits for transport confirmation
3. On success: emit `report_delivery_confirmed` to ImmutableEventLog
4. On timeout/failure: emit `report_delivery_failed`, retry per transport's `max_attempts`
5. On total exhaustion: emit `report_delivery_unconfirmed`, trigger escalation via WQ-UNI-197

### 4.3 Event Types Added to ImmutableEventLog

Three new `EventType` values for report lifecycle:

```
report_immediately_triggered:
  report_id, event_id, event_class, severity, triggered_at, generation_duration_ms

report_delivery_confirmed:
  report_id, transport_id, confirm_timestamp, latency_ms

report_delivery_failed:
  report_id, transport_id, attempt_number, outcome, detail

report_delivery_unconfirmed:
  report_id, failure_type, attempts
```

These are additive to the five alert events from WQ-UNI-201 §5.

### 4.4 Non-Delay Guarantee (Hard Constraint)

> **Report generation MUST NOT block alert delivery.**

Implementation rule: The enforcement gate that fires the `EscalationTriggerEvent`
for WQ-UNI-201 dispatch does NOT wait for `ImmediateReport` generation.

```
enforcement_gate.py:
  1. emit_escalation_trigger(event)           # -> WQ-UNI-201 fires synchronously
  2. await asyncio.create_task(               # report generation is fire-and-forget from alert path
       generate_immediate_report(event)
     )
  3. return alert_dispatch_result             # enforcement continues without report
```

This is the same async fire-and-forget pattern used for audit-log writes that cannot
block the enforcement path.

---

## 5. Deduplication Contract (WQ-UNI-222 Coordination)

### 5.1 Deduplication Key

Each triggered report carries a stable deduplication key:

```
deduplication_key = SHA256(event_id + ":" + violation_id)
```

This key is:
- Stable: same event always produces same key
- Unique: different events produce different keys
- Computed at report generation time, stored in the report record

### 5.2 Scheduled Report Deduplication Rule

When WQ-UNI-222 generates a scheduled report, it queries the report event log
for any `report_immediately_triggered` events within the same window:

```
FOR each violation_id IN scheduled_report.window_violations:
    triggered_match = query_event_log(
        event_type="report_immediately_triggered",
        violation_id=violation_id
    )
    IF triggered_match EXISTS:
        # Mark as already-reported in the scheduled report
        mark_in_scheduled_report(
            violation_id=violation_id,
            immediate_report_id=triggered_match.report_id,
            immediate_report_triggered_at=triggered_match.triggered_at
        )
        # Do NOT include duplicate violation detail in scheduled report body
        # The scheduled report SUMMARY still notes: "N violations also received immediate reports"
```

### 5.3 Audit Trail Preservation

Deduplication is a **notification deduplication**, not an **event deduplication**:

- The triggered report record is ALWAYS created and audited
- The scheduled report record is ALWAYS created and audited
- Both appear in the ImmutableEventLog
- The scheduled report marks the event as "also-triggered" in its summary section
- No violation record is ever deleted or modified

### 5.4 Deduplication in Report Delivery

When a scheduled report (WQ-UNI-222) is delivered to the same recipient as a
triggered report for the same violation:

- The scheduled report delivery does NOT re-transmit violation details already
  sent in the triggered report
- Instead, the scheduled report contains a reference: "Violation V-123 was
  reported immediately at [timestamp]. See report [report_id]."
- This prevents notification fatigue while preserving complete audit records

---

## 6. Report Generation Pipeline

### 6.1 Module Placement

```
runtime/compliance/invariant/immediate_report_generator.py
```

Rationale: Co-located with OBEXGATE enforcement logic (`enforcement_gate.py`),
alert emission (`role_to_human_escalation.py`), and the WQ-UNI-201 transport
interface. This is the enforcement layer's reporting companion.

### 6.2 Generation Steps

```
generate_immediate_report(event: EscalationTriggerEvent) -> ImmediateReport:
  1. Extract violation_context from event payload
  2. Query PRISM causal trace using event.trace_id
  3. Reconstruct ownership_chain from event payload + role_resolver
  4. Generate recommended_actions from violation_type + rule_id
  5. Assign report_id (UUID v4)
  6. Compute deduplication_key
  7. Emit report_immediately_triggered to ImmutableEventLog
  8. Submit ReportDeliveryRequest to report_delivery_dispatcher (async)
  9. Return ImmediateReport (fire-and-forget from caller's perspective)
```

### 6.3 PRISM Trace Reconstruction

The causal trace is reconstructed from the ImmutableEventLog using the event's
`trace_id`:

```
query_event_log(event_type=ANY, trace_id=event.trace_id)
  -> sort by sequence number
  -> reconstruct TraceSegment list
  -> identify root_cause and contributing_factors via verdict pattern matching
```

This is the same trace reconstruction used by WQ-UNI-207's Art. 12 exporter.

---

## 7. Coordinate with WQ-UNI-194 (PII Redaction)

### 7.1 Redaction Boundary

| Stage | PII Status |
|---|---|
| Event emission | PII present in event payload |
| ImmediateReport generation | PII present (internal audit) |
| ImmutableEventLog (report events) | PII present (internal audit) |
| WQ-UNI-201 transport send (egress) | WQ-UNI-194 redaction applied |
| WQ-UNI-222 scheduled report aggregation | WQ-UNI-194 redaction applied at aggregation time |
| Auditor export (WQ-UNI-207) | Full fidelity (internal log) |

### 7.2 Required Redaction Fields

At minimum, WQ-UNI-194 must redact before transport delivery:
- `violating_actor_id` -> redacted to role only (e.g., "operator: felix.montanez" -> "operator: [REDACTED]")
- `report_recipient_contact` -> redacted to role only
- `raw_payload` fields marked as PII per WQ-UNI-194 schema

---

## 8. Coordinate with WQ-UNI-204 (Report Delivery Residency)

WQ-UNI-204 governs where report delivery artifacts (delivery receipts, confirmation
records) are stored. This contract:

- Produces `report_delivery_confirmed` / `report_delivery_failed` / `report_delivery_unconfirmed`
  events to the ImmutableEventLog
- The residency of those events (region, retention) is governed by WQ-UNI-204
- No delivery artifact is stored outside the ImmutableEventLog without WQ-UNI-204 direction

---

## 9. Engineering Handoff Packet

### 9.1 New Files Required

| File | Purpose |
|---|---|
| `runtime/compliance/invariant/immediate_report_generator.py` | `generate_immediate_report()` function + `ImmediateReport` dataclass |
| `runtime/compliance/invariant/report_delivery_dispatcher.py` | Report delivery dispatcher reusing WQ-UNI-201 transport registry |
| `runtime/compliance/invariant/report_delivery_transport.py` | `ReportDeliveryTransport` (alias of `AlertDeliveryTransport` for reports) |
| `runtime/compliance/invariant/triggered_report_events.py` | New `EventType` values for report lifecycle |
| `runtime/compliance/invariant/scheduled_report_deduplicator.py` | Deduplication logic for WQ-UNI-222 coordination |
| `tests/compliance/invariant/test_immediate_report_generator.py` | Unit tests |
| `tests/compliance/invariant/test_report_deduplication.py` | Deduplication integration tests |

### 9.2 File Modifications

| File | Change |
|---|---|
| `runtime/state/immutable_event_log.py` | Add four new `EventType` values: `report_immediately_triggered`, `report_delivery_confirmed`, `report_delivery_failed`, `report_delivery_unconfirmed` |
| `runtime/compliance/invariant/enforcement_gate.py` | Add async `generate_immediate_report()` call after `emit_escalation_trigger()` (fire-and-forget) |
| `runtime/compliance/invariant/transports/__init__.py` | Register `ReportDeliveryTransport` as aliasing `AlertDeliveryTransport` |
| `context/governance/audit_completeness_invariant.md` | Add the four new report event types to must-log surface |
| `context/governance/alert_delivery_transport_contract.md` | Add cross-reference to this contract |

### 9.3 Interface Stability Surfaces

The following surfaces are STABLE once this contract ships — Engineering may not alter:

- `ImmediateReport` dataclass field set and types
- `TraceSegment` dataclass field set and types
- `ReportDeliveryRequest` dataclass field set
- `deduplication_key` computation (SHA256 of event_id + violation_id)
- Non-delay guarantee: `generate_immediate_report()` MUST be async fire-and-forget
- Transport reuse: reports MUST use WQ-UNI-201 registry, not a separate transport registry

### 9.4 Constraint Checklist for Engineering

- [ ] Report generation does NOT block alert delivery (hard constraint)
- [ ] Triggered reports are audited events (ImmutableEventLog)
- [ ] Delivery uses WQ-UNI-201 transport registry (shared, not duplicated)
- [ ] Delivery confirmation semantics identical to WQ-UNI-201 alerts
- [ ] Deduplication key is SHA256(event_id + violation_id)
- [ ] Scheduled report marks "already-triggered" violations without re-transmitting detail
- [ ] PII redaction applied at transport egress (WQ-UNI-194)
- [ ] Delivery events emitted to ImmutableEventLog (4 new event types)

### 9.5 Dependencies

Engineering MUST wait for these interfaces to be stable before wiring:

| Dependency | Interface Needed |
|---|---|
| WQ-UNI-201 | `AlertDeliveryTransport` Protocol, `TransportSendHandle`, `TransportConfirmation`, registry path |
| WQ-UNI-222 | Scheduled report window query API (can be stubbed initially) |
| WQ-UNI-194 | Redaction adapter interface (can use pass-through initially) |
| WQ-UNI-215 | Breach detection event schema (must be finalized) |
| WQ-UNI-190 | Adversarial input event schema (must be finalized) |

---

## 10. Success Criteria Checklist

- [x] 1. Trigger events enumerated: Tier-1 (6 event classes), Tier-2 (3 event classes) — see §2
- [x] 2. Report content includes full causal context (PRISM trace) + ownership chain + recommended actions — see §3
- [x] 3. Delivery uses WQ-UNI-201 transports with delivery confirmation — see §4
- [x] 4. Deduplication rule for scheduled reports specified (notification deduplication, audit preservation) — see §5
- [x] 5. Engineering handoff packet ready — see §9

---

## 11. Verdict and Handoff

**Verdict: FEASIBLE**

The design reuses existing infrastructure (WQ-UNI-201 transports, ImmutableEventLog,
PRISM trace reconstruction) and adds only the report generation and delivery
dispatcher layer. The non-delay guarantee is a hard constraint enforced at the
enforcement gate call site.

**Handoff to: Engineering**

Engineering implements per the handoff packet in §9. Stability surfaces are
enumerated in §9.3 — those interfaces do not move once this contract ships.

Product Steward routes WQ-UNI-223 to Engineering with this contract as the
authoritative design input.

---

## 12. Relationship to System-Wide Design Invariants

| Invariant | How this contract conforms |
|---|---|
| 1 (Null Is a Construction Failure) | `ImmediateReport`, `TraceSegment`, `ReportDeliveryRequest` are frozen dataclasses; null fields reject at construction |
| 2 (No Silent Defaults) | Transport registry absence -> fail-closed; no default transport for reports |
| 3 (Detection Failure Is Fail-Closed) | All-transports-failed for report delivery -> `report_delivery_unconfirmed` + WQ-UNI-197 escalation |
| 4 (Every Mutation Is Audited) | Four new report lifecycle events; all emitted to ImmutableEventLog; deduplication does not delete records |
| 5 (No Parallel Resolution Logic) | Reuses PRISM trace reconstruction from WQ-UNI-207; reuses WQ-UNI-201 transport registry; reuses `role_resolver.py` for ownership |

---

## 13. Cross-Reference Table

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-201 (`alert_delivery_transport_contract.md`) | Transport reuse. Reports use the same `AlertDeliveryTransport` interface and registry. |
| WQ-UNI-222 (scheduled reporting) | Complements. Triggered reports (this) + scheduled reports (WQ-UNI-222) = complete reporting. Deduplication coordination in §5. |
| WQ-UNI-194 (PII redaction) | Redaction applied at transport egress. Internal log is full-fidelity. |
| WQ-UNI-204 (report delivery residency) | Report delivery events stored in ImmutableEventLog per WQ-UNI-204 residency rules. |
| WQ-UNI-215 (breach detection) | One of the Tier-1 trigger event sources. Schema must be stable before full wiring. |
| WQ-UNI-190 (adversarial input) | One of the Tier-1 trigger event sources. Schema must be stable before full wiring. |
| WQ-UNI-186 (Tier-2 escalation) | Tier-2 events defined here; escalation chain defined there. |
| WQ-UNI-197 (role-to-human escalation) | Triggered reports feed the escalation chain; delivery failure triggers escalation per §4.4. |
| WQ-UNI-207 (Art. 12 exporter) | PRISM trace reconstruction is shared. Both use `query_event_log(trace_id=...)`. |
