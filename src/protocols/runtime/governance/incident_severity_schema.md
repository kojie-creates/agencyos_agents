# Incident Severity Schema

**Work queue authority:** WQ-388
**Upstream schema:** `runtime/oncalls/schema.py` — `SLAPriority` enum (WQ-379)
**Downstream dependents:** incident classification, SLA enforcement, escalation routing, disclosure policy
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines four incident severity tiers aligned with the `SLAPriority` enum in `runtime/oncalls/schema.py`.
This document does not re-define the enum — it provides human-readable definitions, examples,
response-time expectations, escalation paths, and SLA-bound references for each tier.

**Aliasing rule:** Tier names are aliases for `SLAPriority.CRITICAL`, `SLAPriority.HIGH`,
`SLAPriority.MEDIUM`, and `SLAPriority.LOW`. No duplicate enum values are defined here.

---

## Severity Tiers

### P0 — CRITICAL

**Alias:** `SLAPriority.CRITICAL`

**Definition:**
A P0 incident causes a complete loss of a critical governance function. No workaround exists.
All P0 incidents require an immediate emergency response and continuous engagement until resolved.

**Examples:**
- Complete failure of the authority legitimacy evaluation layer (WQ-165), preventing any admissibility evaluation
- Full loss of the immutable event log (WQ-171), causing an irrecoverable audit trail gap
- Complete failure of the rule engine registry, blocking all dispatch decisions
- A kill switch has been activated and cannot be reset
- Data breach confirmed in a regulated data class (P0 equivalent under data_classification.py)

**Response-time expectation:**
- First acknowledgement: within 15 minutes of incident creation
- Resolution deadline: 4 hours from incident creation
- Continuous coverage: primary and secondary on-call must remain engaged until resolution

**Escalation path:**
1. Primary on-call acknowledges → begins containment
2. If no acknowledgement within 15 minutes → escalate to secondary on-call
3. If no acknowledgement within 30 minutes → escalate to escalation-level on-call
4. If unresolved within 2 hours → notify governance board; initiate board-level review
5. If unresolved within 4 hours → executive notification required; incident post-mortem scheduled

**SLA-bound reference:**
```
sla_id:       SLA-0000 (default P0 target — caller-supplied or registry default)
priority:     SLAPriority.CRITICAL   ← alias: P0
response_deadline_secs:    900  (15 minutes)
resolution_deadline_secs: 14400 (4 hours)
escalation_interval_secs: 7200  (2 hours — triggers governance board notification)
escalation_notify:        [governance_board_actor_id, executive_actor_id]
```

**SLA reference location:** `runtime/oncalls/schema.py` — `SLATarget` bound to `SLAPriority.CRITICAL`

---

### P1 — HIGH

**Alias:** `SLAPriority.HIGH`

**Definition:**
A P1 incident causes a significant degradation of a core governance function. A temporary
workaround may be available, but the degradation materially impacts system integrity,
auditability, or security. P1 incidents require prompt engagement but not emergency-level
continuous coverage.

**Examples:**
- Authority legitimacy evaluator returning elevated rate of `degraded` outcomes (above 5% baseline)
- Rule engine registry returning stale rules for a specific scope (above SLA threshold)
- A single override request bypassing the standard approval workflow (governance bypass without record)
- Retention hold registry becoming temporarily unreachable, delaying deletion runs
- An evidence ingestion pipeline falling more than 1 hour behind on a regulated data stream

**Response-time expectation:**
- First acknowledgement: within 1 hour of incident creation
- Resolution deadline: 24 hours from incident creation
- Check-in cadence: responder must provide a status update at least every 4 hours

**Escalation path:**
1. Primary on-call acknowledges → begins containment and investigation
2. If no acknowledgement within 1 hour → escalate to secondary on-call
3. If no acknowledgement within 2 hours → escalate to escalation-level on-call
4. If unresolved within 12 hours → governance board notification
5. If unresolved within 24 hours → executive notification required; incident post-mortem scheduled

**SLA-bound reference:**
```
sla_id:       SLA-0001 (default P1 target)
priority:     SLAPriority.HIGH      ← alias: P1
response_deadline_secs:    3600  (1 hour)
resolution_deadline_secs:  86400 (24 hours)
escalation_interval_secs:  43200 (12 hours)
escalation_notify:         [governance_board_actor_id]
```

**SLA reference location:** `runtime/oncalls/schema.py` — `SLATarget` bound to `SLAPriority.HIGH`

---

### P2 — MEDIUM

**Alias:** `SLAPriority.MEDIUM`

**Definition:**
A P2 incident causes a minor or localized degradation that does not affect core governance
functions. The system continues to operate; the issue is inconvenient or presents a
non-critical risk that should be addressed within normal working hours.

**Examples:**
- A gap detector reporting a scope declaration mismatch for a non-production scope
- A single evidence record failing schema validation but not affecting the broader pipeline
- A governance change approval workflow taking longer than 24 hours (approaching SLA boundary)
- An on-call rotation showing a gap of less than one shift period
- A single override request not yet approved but not yet expired

**Response-time expectation:**
- First acknowledgement: within 4 hours of incident creation (or by next business day)
- Resolution deadline: 5 business days from incident creation
- Check-in cadence: responder must provide a status update at least once per business day

**Escalation path:**
1. Primary on-call acknowledges → begins investigation
2. If no acknowledgement within 4 hours → secondary on-call notified
3. If no acknowledgement within 1 business day → escalation-level on-call notified
4. If unresolved within 3 business days → governance board notification
5. If unresolved within 5 business days → executive notification; post-mortem scheduled

**SLA-bound reference:**
```
sla_id:       SLA-0002 (default P2 target)
priority:     SLAPriority.MEDIUM    ← alias: P2
response_deadline_secs:    14400 (4 hours, or next business day)
resolution_deadline_secs:  432000 (5 business days)
escalation_interval_secs:  259200 (3 business days)
escalation_notify:         []
```

**SLA reference location:** `runtime/oncalls/schema.py` — `SLATarget` bound to `SLAPriority.MEDIUM`

---

### P3 — LOW

**Alias:** `SLAPriority.LOW`

**Definition:**
A P3 incident is a minor issue, informational alert, or preventive observation that does not
require immediate action. P3 items are tracked and addressed in the normal development
cycle. No SLA response deadline applies unless explicitly contracted.

**Examples:**
- A scope declaration is present but has not been used in the current evaluation window
- An evidence record has a non-critical schema deviation that the pipeline tolerates
- A rule version has been superseded but the old version is still in the registry past its retirement date
- A governance change approval has been pending for more than 7 days but no urgency has been flagged
- A diagnostic log shows a recurring but non-fatal error pattern in a non-critical path

**Response-time expectation:**
- First acknowledgement: within 2 business days of incident creation
- Resolution deadline: Next sprint cycle or as contracted
- No mandatory check-in cadence; responder updates as available

**Escalation path:**
1. Primary on-call acknowledges → logs for triage
2. If no acknowledgement within 2 business days → secondary on-call notified
3. If unresolved within 30 days → governance board notification (informational)
4. No executive notification required unless governance board escalates

**SLA-bound reference:**
```
sla_id:       SLA-0003 (default P3 target)
priority:     SLAPriority.LOW       ← alias: P3
response_deadline_secs:    172800 (2 business days)
resolution_deadline_secs:  0      (sprint-bound; no fixed deadline)
escalation_interval_secs:  2592000 (30 days)
escalation_notify:         []
```

**SLA reference location:** `runtime/oncalls/schema.py` — `SLATarget` bound to `SLAPriority.LOW`

---

## Classification Constraints

### Single-Tier Assignment

Each incident is assigned exactly one severity tier at creation.
The assigned tier must be recorded in the incident record and must not be changed
retroactively. If the severity is later determined to be misclassified, a new incident
record must be created with the correct tier; the original record must be closed
with a note explaining the reclassification.

### Minimum Viable Incident Record

An incident record must contain, at minimum:
- `incident_id`: unique identifier
- `severity`: one of `CRITICAL`, `HIGH`, `MEDIUM`, `LOW` (aliasing `SLAPriority`)
- `created_at`: ISO8601 UTC timestamp
- `classification_reason`: free-text explaining why this tier was assigned
- `assigned_to`: actor_id of the primary responder

### Override Prohibition

No actor may manually override the SLA-bound deadlines defined in this document.
SLA targets are defined in `SLATarget` records in the `runtime/oncalls/schema.py` registry.
Deadlines are enforced programmatically; manual override requires a new `SLATarget`
record to be issued and bound to the incident.

---

## Source Grounding

- **This document:** WQ-388
- **SLAPriority enum source:** `runtime/oncalls/schema.py` (WQ-379)
- **SLA target registry:** `runtime/oncalls/schema.py` — `SLATargetStore`
- **Incident classification:** WQ-268 (incident classification boundary enforcement)
- **Kill switch schema:** `runtime/governance/kill_switch.py`

---

## QA-Verifiable Success Criteria

| # | Criterion | Verification method |
|---|---|---|
| 1 | Each severity tier (CRITICAL/HIGH/MEDIUM/LOW) maps 1:1 to `SLAPriority` enum values without redefining them | Code inspection: grep `runtime/governance/incident_severity_schema.md` for enum redefinitions — none must exist |
| 2 | P0 tier references `SLAPriority.CRITICAL` as its alias | Grep for `SLAPriority.CRITICAL` in this file — must appear in P0 section |
| 3 | P1 tier references `SLAPriority.HIGH` as its alias | Grep for `SLAPriority.HIGH` in this file — must appear in P1 section |
| 4 | P2 tier references `SLAPriority.MEDIUM` as its alias | Grep for `SLAPriority.MEDIUM` in this file — must appear in P2 section |
| 5 | P3 tier references `SLAPriority.LOW` as its alias | Grep for `SLAPriority.LOW` in this file — must appear in P3 section |
| 6 | All four tiers include: definition, examples, response-time, escalation path, SLA-bound reference | Manual review: each section must contain all five required fields |
| 7 | Response-time values are numeric (seconds) and consistent with SLA-bound reference section | Cross-check: P0 response ≤900s, P1 response ≤3600s, P2 response ≤14400s, P3 response ≤172800s |
| 8 | No duplicate enum definitions in this file | Grep for `class.*Enum\|enum\.Enum\|class SLAPriority` in this file — must return zero matches |
| 9 | File exists at `runtime/governance/incident_severity_schema.md` | `test -f runtime/governance/incident_severity_schema.md` must return 0 |
| 10 | QA success criteria section exists and contains at least 10 testable rows | Count rows in QA table — must be ≥ 10 |
