# WQ-UNI-222 — Scheduled Compliance Reporting
# Structural Design Contract

Authority: context/governance/WQ-UNI-222_scheduled_reporting.md
wq_id: WQ-UNI-222
status: open
priority: P1
signal: structural_design
primary_owner: Architect

Relates to:
- context/schemas/compliance_report_schema.md (WQ-240 — one-shot compliance report schema)
- runtime/compliance/invariant/exception_analytics.py (WQ-UNI-166 — exception activity patterns)
- runtime/compliance/invariant/redaction_layer.py (WQ-UNI-194 — PII redaction in reports)
- runtime/state/immutable_event_log.py (WQ-UNI-191 — scheduled reports are audited events)
- runtime/audit/audit_report.py (WQ-UNI-027 — audit report structure)
- runtime/compliance/invariant/alert_delivery_transport.py (WQ-UNI-201 — delivery transport reuse)

---

## Purpose

Define the scheduled reporting contract: report types, cadence options, delivery
mechanisms, and tenant-scoped content isolation. Scheduled reports are themselves
governance-audited events (per WQ-UNI-191). All content passes through the PII
redaction layer before delivery (per WQ-UNI-194). All report records carry
region/jurisdiction binding (per WQ-UNI-204).

---

## Governing Rule

> Every scheduled report generation is an audited event. Report emissions are
> recorded in the ImmutableEventLog before delivery is attempted. Delivery
> confirmation is also an audited event. No scheduled report is delivered without
> a corresponding `report_scheduled` event, a `report_generated` event, and a
> `report_delivered` or `report_delivery_failed` event. Silent failure is not
> permitted.

---

## 1. Report Types

Four enumerated report types cover the required coverage surface:

| Report Type | Description | Source Data | WQ Reference |
|---|---|---|---|
| `compliance_posture` | Aggregate compliance status for the reporting window — COMPLIANT / NON_COMPLIANT / UNDER_REVIEW, top violations, rule breakdown | WQ-236 event log via ComplianceReport schema | WQ-240, WQ-UNI-025 |
| `violation_summary` | Detailed breakdown of UCL/SoD violations: count, severity, affected workflows, trend | compliance_violation_mapper output | WQ-UNI-173 |
| `exception_activity` | Exception registry health: active/expired/resolved counts, repeat-violation flags, repeat-authorizer flags, escalation states | exception_analytics engine | WQ-UNI-166 |
| `ownership_coverage` | Control ownership coverage: which controls have an assigned owner, which have no owner, exception coverage ratio | exception_registry + role bindings | WQ-UNI-222 (new) |

Each report type carries:
```
ReportMetadata:
  report_type:       str             # one of the four above
  report_id:        str             # UUID v4
  generated_at:     str             # ISO8601 UTC
  window_start:     str             # ISO8601 UTC — inclusive
  window_end:       str             # ISO8601 UTC — inclusive
  org_id:           str             # tenant identifier — required
  region:           str             # WQ-UNI-204: required per-record binding
  jurisdiction:     str             # WQ-UNI-204: required per-record binding
  schema_version:   str             # fixed "1.0"
```

---

## 2. Cadence Options

| Cadence | Trigger | Notes |
|---|---|---|
| `daily` | Every 24 hours at a configurable hour (default: 02:00 UTC) | Summary of prior calendar day |
| `weekly` | Every 7 days at a configurable hour (default: 02:00 UTC Monday) | Summary of prior week (Monday–Sunday) |
| `monthly` | First day of month at a configurable hour (default: 02:00 UTC) | Summary of prior calendar month |

Cadence is expressed as a `ReportCadence` dataclass:

```
ReportCadence:
  cadence_type:     str             # "daily" | "weekly" | "monthly"
  hour_utc:         int             # 0–23, default 2
  day_of_week:      int | None      # 0=Mon … 6=Sun; required for weekly
  day_of_month:     int | None      # 1–31; required for monthly; 0 = end-of-month
  timezone:         str             # IANA tz e.g. "America/New_York"; default "UTC"
```

Each scheduled subscription has an independent cadence. The scheduler does not
collapse or combine subscriptions.

---

## 3. Delivery Mechanisms

Three delivery mechanisms are defined. All are implemented via the existing
`AlertDeliveryTransport` infrastructure (WQ-UNI-201); no new transport adapters
are introduced by this design.

| Mechanism | Adapter Kind | Payload Format | Notes |
|---|---|---|---|
| `email` | `email` (via WQ-UNI-192 resolver) | HTML + plain-text multipart | Attachment option for full JSON report |
| `webhook` | `webhook` | JSON body, POST | Signature header option for authenticity |
| `api_pull` | N/A (pull model) | Report stored at customer-managed path | Customer retrieves via GET; path is org_id-scoped |

For each mechanism:

```
ReportDeliveryConfig:
  mechanism:        str             # "email" | "webhook" | "api_pull"
  transport_id:     str | None     # required for email/webhook; null for api_pull
  endpoint:         str             # email address, webhook URL, or API pull path
  include_attachment: bool          # for email: attach full JSON report
  retry_count:      int             # 0–3, default 2
  retry_interval_seconds: int       # 60–3600, default 300
```

Delivery is governed by the existing `dispatch_alert()` function from
`alert_delivery_transport.py`. The scheduled report subsystem calls `dispatch_alert()`
with a `ReportDeliveryEvent` payload (a subclass of `EscalationTriggerEvent` is
not required — the scheduled report subsystem uses the transport layer directly,
not the escalation path).

Delivery confirmation events:
- `report_delivered` — transport confirmed delivery within SLA
- `report_delivery_failed` — all transport retries exhausted; delivery is failed

---

## 4. Tenant-Scoped Content Model

All reports are strictly tenant-isolated. The `org_id` field is the primary
isolation key. No cross-tenant aggregation is permitted in any report.

```
TenantReportScope:
  org_id:           str             # required; identifies the tenant
  region:           str             # WQ-UNI-204 — required; data residency binding
  jurisdiction:     str             # WQ-UNI-204 — required; data residency binding
  allowed_orgs:     frozenset[str]  # Engineering: must set to {org_id} for all queries
```

Engineering constraint: All event-log queries and aggregation functions used
by the scheduled report subsystem MUST filter by `org_id` and MUST include the
`region`/`jurisdiction` binding from `TenantReportScope`. No global queries.
No unspecific jurisdiction bucket.

---

## 5. Report Content Schema (per type)

### 5.1 Compliance Posture Report

```
CompliancePostureScheduledReport:
  metadata:         ReportMetadata
  cadence:          ReportCadence
  delivery:         ReportDeliveryConfig

  summary:
    total_workflows:    int
    allowed:            int
    blocked:            int
    overridden:         int

  compliance_status:  str    # COMPLIANT | NON_COMPLIANT | UNDER_REVIEW
  status_reason:      str

  top_violations:
    - violation_id:  str
      description:   str
      count:         int
      severity:      str    # HIGH | MEDIUM | LOW

  rule_violations:
    - rule_id:       str
      rule_name:     str
      violation_count: int
      affected_workflows: int

  data_integrity:
    snapshot_id:     str | null
    content_hash:    str | null
    record_count:     int
    first_trace_id:  str | null
    last_trace_id:   str | null

  schema_version:    str    # "1.0"
```

### 5.2 Violation Summary Report

```
ViolationSummaryScheduledReport:
  metadata:         ReportMetadata
  cadence:          ReportCadence
  delivery:         ReportDeliveryConfig

  window_summary:
    total_violations: int
    ucl_violations:   int
    sod_violations:   int

  violations_by_severity:
    high:   int
    medium: int
    low:    int

  top_violations:
    - violation_id:       str
      control_id:          str
      description:         str
      count:               int
      first_seen:          str    # ISO8601
      last_seen:           str    # ISO8601
      owner:               str | null

  repeat_violations:
    - violation_id:       str
      exception_count:    int
      escalation_state:    str    # NOMINAL | ELEVATED | EXHAUSTED
      last_exception_at:   str    # ISO8601

  schema_version:    str    # "1.0"
```

### 5.3 Exception Activity Report

```
ExceptionActivityScheduledReport:
  metadata:         ReportMetadata
  cadence:          ReportCadence
  delivery:         ReportDeliveryConfig

  summary:
    total_exceptions:     int
    active_exceptions:    int
    expired_exceptions:   int
    resolved_violations: int

  health_status:    str    # healthy | degraded | critical

  flagged_violations:
    - violation_id:       str
      control_id:          str
      flags:               tuple[str]   # repeat_violation | repeat_authorizer | approaching_limit | exhausted | stale_justification
      exception_count:     int
      escalation_state:    str
      authorizers:         tuple[str]
      latest_exception_at: str

  repeat_authorizers:
    - actor_id:    str
      auth_count:  int

  schema_version:  str    # "1.0"
```

### 5.4 Ownership Coverage Report

```
OwnershipCoverageScheduledReport:
  metadata:         ReportMetadata
  cadence:          ReportCadence
  delivery:         ReportDeliveryConfig

  summary:
    total_controls:     int
    owned_controls:     int
    unmanaged_controls: int
    coverage_ratio:     float    # owned_controls / total_controls

  owned_controls:
    - control_id:   str
      control_name: str
      owner:        str         # actor_id or role
      has_active_exception: bool

  unmanaged_controls:
    - control_id:   str
      control_name: str
      has_active_exception: bool

  exception_coverage:
    total_exceptions:     int
    covered_controls:     int    # controls with at least one active exception

  schema_version:  str    # "1.0"
```

---

## 6. Audit Event Schema (WQ-UNI-191)

Every scheduled report cycle emits three events to `ImmutableEventLog`:

### 6.1 Report Scheduled Event

```
EventType: "report_scheduled"
Payload:
  report_id:        str
  org_id:           str
  region:           str
  jurisdiction:     str
  report_type:      str
  cadence:          dict    # cadence_type, hour_utc, etc.
  delivery:         dict    # mechanism, endpoint, transport_id
  scheduled_for:    str    # ISO8601 UTC — intended generation time
  trace_id:         str
  turn_number:      int
  sequence:         int
```

### 6.2 Report Generated Event

```
EventType: "report_generated"
Payload:
  report_id:        str
  org_id:           str
  region:           str
  jurisdiction:     str
  report_type:      str
  window_start:     str
  window_end:       str
  generation_time_ms: int
  content_hash:     str    # SHA-256 of generated report JSON
  trace_id:         str
  turn_number:      int
  sequence:         int
```

### 6.3 Report Delivered / Delivery Failed Event

```
EventType: "report_delivered" | "report_delivery_failed"
Payload:
  report_id:        str
  org_id:           str
  region:           str
  jurisdiction:     str
  report_type:      str
  delivery_mechanism: str
  attempt_count:    int
  delivered_at:     str | null    # ISO8601 UTC; null on failure
  error_detail:     str | null
  trace_id:         str
  turn_number:      int
  sequence:         int
```

---

## 7. PII Redaction Pipeline (WQ-UNI-194)

Before any report content is emitted to delivery, the full report payload is
processed through `RedactionLayer.classify_and_redact()` (per WQ-UNI-194).

Applied order:
1. Generate raw report content from event-log aggregation.
2. Run `RedactionLayer.redact_payload(report_dict)` — all PII/PHI/SECRET fields
   are hashed or dropped per classification registry.
3. Compute `correlation_hash` for the original (pre-redaction) payload.
4. Attach `redaction_metadata` block to the report:
   ```
   redaction_metadata:
     correlation_hash: str
     hashed_count:    int
     dropped_count:   int
     retained_count:  int
   ```
5. Emit `report_generated` event with pre-redaction content hash in the event log
   (preserves auditability while protecting PII in delivery).

---

## 8. Data Residency Binding (WQ-UNI-204)

All scheduled report content is bound to the tenant's declared `region` and
`jurisdiction` at generation time. The scheduler reads the tenant's binding
from the customer configuration (via the wq_uni_192:// resolver) and passes it
to all event-log queries and report construction.

Hard constraint: No report may be generated or delivered for a tenant whose
`region`/`jurisdiction` is unset or empty. The scheduler fails closed:
```
if not region or not jurisdiction:
    raise ImmutableLogError(
        f"WQ-UNI-204 jurisdiction boundary violation: "
        f"region={region!r} jurisdiction={jurisdiction!r} required for "
        f"scheduled report for org_id {org_id!r}"
    )
```

---

## 9. Scheduler Architecture

### 9.1 Components

| Component | Responsibility | Location |
|---|---|---|
| `ReportScheduler` | Crontab-style scheduling; fires at configured intervals | `runtime/reporting/scheduler.py` |
| `ReportAggregator` | Pulls and aggregates event-log data per report type | `runtime/reporting/aggregator.py` |
| `RedactionPipeline` | Applies WQ-UNI-194 redaction before delivery | `runtime/reporting/redaction_pipeline.py` |
| `DeliveryDispatcher` | Calls `dispatch_alert()` for email/webhook; stores for api_pull | `runtime/reporting/delivery_dispatcher.py` |
| `ScheduledReportConfig` | Registry of all subscriptions (org_id, report_type, cadence, delivery) | `runtime_state/scheduled_report_registry.yaml` |
| `ReportEventEmitter` | Writes all three audit events to ImmutableEventLog | `runtime/reporting/event_emitter.py` |

### 9.2 New Module Structure

```
runtime/reporting/
  __init__.py
  scheduler.py          # ReportScheduler
  aggregator.py         # per-type aggregation (4 report types)
  redaction_pipeline.py # wraps RedactionLayer
  delivery_dispatcher.py# dispatch_alert wrapper + api_pull storage
  event_emitter.py      # report_scheduled / report_generated / report_delivered events
  schemas.py            # all dataclasses for this design
  cadence.py            # cadence evaluation helpers
  tests/
    __init__.py
    test_scheduler.py
    test_aggregator.py
    test_redaction_pipeline.py
    test_delivery_dispatcher.py
```

### 9.3 Registry Schema

```
scheduled_report_registry.yaml:
  scheduled_reports:
    - report_id:      str
      org_id:         str
      report_type:    str
      cadence:
        cadence_type: str
        hour_utc:     int
        day_of_week:  int | null
        day_of_month: int | null
        timezone:     str
      delivery:
        mechanism:    str
        transport_id: str | null
        endpoint:     str
        include_attachment: bool
        retry_count: int
        retry_interval_seconds: int
      enabled:        bool
      basis:          str    # non-speculative grounding
      created_at:     str    # ISO8601
```

---

## 10. Engineering Handoff Packet

```
signal: implementation
primary_owner: Engineering
supporting_roles:
  - QA Tester (validation)
  - Runtime Truth Keeper (audit completeness verification)
task_goal:
  Implement the scheduled compliance reporting subsystem per the
  WQ-UNI-222 structural design contract. Produce: scheduler, aggregator,
  redaction pipeline, delivery dispatcher, event emitter, and registry
  file schema.

inputs:
  - context/governance/WQ-UNI-222_scheduled_reporting.md (this file)
  - runtime/compliance/invariant/redaction_layer.py (WQ-UNI-194)
  - runtime/state/immutable_event_log.py (WQ-UNI-191, WQ-UNI-204)
  - runtime/compliance/invariant/alert_delivery_transport.py (WQ-UNI-201)
  - runtime/compliance/invariant/exception_analytics.py (WQ-UNI-166)
  - runtime/compliance/invariant/compliance_violation_mapper.py (WQ-UNI-173)
  - runtime/audit/audit_report.py (WQ-UNI-027)

constraints_hard:
  1. Scheduled reports are audited events — report_scheduled / report_generated /
     report_delivered events MUST be written to ImmutableEventLog before delivery.
  2. All report content passes through RedactionLayer.classify_and_redact()
     before delivery (WQ-UNI-194). No raw PII in delivery payload.
  3. region + jurisdiction are required per-record binding fields for every event
     emitted (WQ-UNI-204). No global or unspecified jurisdiction bucket.
  4. Tenant isolation: all event-log queries MUST filter by org_id. No cross-tenant
     aggregation. No global queries.
  5. dispatch_alert() from alert_delivery_transport.py is used for email/webhook
     delivery. No new transport adapters are introduced.
  6. api_pull reports are stored at an org_id-scoped path; customer retrieves via GET.
  7. Delivery retry: up to retry_count with retry_interval_seconds between attempts.
  8. No speculative language in any registry entry basis field.

constraints_soft:
  - Cadence hour defaults to 02:00 UTC if not specified.
  - Default retry_count: 2; default retry_interval_seconds: 300.
  - api_pull reports stored at runtime_state/reports/{org_id}/{report_type}/{window}.json

stop_condition:
  - All four report types implement aggregation and redaction pipeline.
  - Scheduler fires on configured cadence and emits all three audit events per cycle.
  - Delivery via email and webhook confirmed by TransportConfirmation.
  - api_pull storage confirmed by file existence.
  - QA validates: PII absent from delivery payload, audit events present in event log,
    tenant isolation verified by org_id filter enforcement.

handoff_to: Engineering
```

---

## 11. Success Criteria (Architecture Verification)

1. **Report types enumerated** — four types defined with full content schemas.
2. **Cadence options defined** — daily / weekly / monthly with configurable hour and timezone.
3. **Delivery mechanisms specified** — email (via dispatch_alert), webhook (via dispatch_alert),
   api_pull (stored at org_id-scoped path).
4. **Tenant-scoped content model defined** — org_id filter enforced on all queries,
   region + jurisdiction required per WQ-UNI-204.
5. **Engineering handoff packet ready** — §10 above is the authoritative handoff.
6. **WQ-UNI-191 coordination** — three-event audit sequence (scheduled/generated/delivered)
   fully specified.
7. **WQ-UNI-194 coordination** — RedactionLayer pipeline integrated into aggregator output
   before delivery.
8. **WQ-UNI-204 coordination** — region + jurisdiction required binding on all events and
   report content; no unspecified bucket.

---

## Authority

This document is the canonical structural design for WQ-UNI-222.
Engineering must implement against this contract only. No deviation from
the report type definitions, cadence options, delivery mechanisms, or
audit event schema without architectural review.