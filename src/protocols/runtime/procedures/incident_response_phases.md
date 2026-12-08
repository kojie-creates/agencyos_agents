# Incident Response Phases

**Work queue authority:** WQ-388
**Upstream schema:** `runtime/procedures/schema.py` — `ProcedureType.incident_response` (WQ-308)
**Downstream dependents:** incident SLA tracking, evidence collection, post-mortem scheduling
**Status:** canonical design record — do not modify without a new WQ item

---

## Purpose

Defines three sequential phases for responding to a governance incident:
**containment**, **investigation**, and **remediation**. Each phase has explicit entry
criteria, exit criteria, responsible actors, and evidence collection requirements.

This document is human-execution guidance only. No phase transitions are automated.
All phase entries and exits are recorded as events in the incident timeline.

Compatible with `ProcedureType.incident_response` from `runtime/procedures/schema.py`
(WQ-308). When an incident is created, a `ProcedureExecution` record (WQ-308) is
emitted with `procedure_type = ProcedureType.incident_response`.

---

## Phase 1 — Containment

### Objective

Stop the incident from causing further damage. Isolate the affected governance function,
halt ongoing data loss or integrity degradation, and establish a stable state from which
investigation can proceed safely.

### Entry Criteria

All of the following must be true before the containment phase may begin:
- An incident record exists with a severity tier assigned (P0–P3) per `runtime/governance/incident_severity_schema.md`
- A primary responder (on-call actor) has been identified and acknowledged the incident
- The affected governance function has been identified (e.g., "override approval workflow", "evidence ingestion")
- Initial scope of impact has been estimated (number of actors, data classes, or system components affected)

### Exit Criteria

All of the following must be true before the containment phase may be declared complete:
- The affected governance function has been halted or isolated (no new transactions processing through the affected path)
- The immediate source of the incident has been identified and neutralized or blocked
- Evidence of the incident onset has been captured (see evidence collection requirements)
- No further immediate data loss or integrity degradation is occurring
- A secondary responder has been briefed and is available for handoff

### Responsible Actors

| Role | Responsibility |
|---|---|
| Primary on-call (initiator) | Executes containment actions; records all steps in incident timeline |
| Secondary on-call (support) | Assists with containment; provides coverage if primary is unavailable |
| Escalation-level on-call (oversight) | Receives status updates at containment entry and exit; may authorize emergency measures |

### Evidence Collection Requirements

During containment, the following evidence must be captured and stored before any
system changes are made:

1. **Incident record** — created at incident creation; must contain `incident_id`, `severity`, `created_at`, `assigned_to`
2. **Timeline snapshot** — at least one timestamped log entry capturing system state at or immediately before the first symptom detection
3. **Affected scope log** — any scope-related events (gap detector alerts, scope declaration mismatches) from the 1-hour window preceding incident detection
4. **Authority legitimacy snapshot** — a point-in-time record of any `AuthorityLegitimacyResult` events in the event log for the affected scope during the incident window (must not include provenance chain details)
5. **Evidence ingestion log** — any evidence records filed during the containment window, with their current status in the pipeline
6. **Override request log** — any override requests filed in connection with the incident (without revealing approval logic)

Evidence must be captured before any remediation action is taken. If evidence capture
is not technically feasible before a containment action (e.g., emergency system shutdown),
the actor must record the technical reason in the incident timeline.

---

## Phase 2 — Investigation

### Objective

Determine the root cause of the incident, assess full scope of impact, and identify
all affected actors, systems, and data classes. Produce a finding that can be used
to define remediation actions.

### Entry Criteria

All of the following must be true before the investigation phase may begin:
- Containment phase exit criteria have been met
- The incident record has been updated to reflect containment completion (containment_exit_at timestamp)
- The primary responder has transitioned from emergency-response mode to investigation mode
- A dedicated investigation window has been opened (logged in the incident timeline)

### Exit Criteria

All of the following must be true before the investigation phase may be declared complete:
- Root cause has been identified and documented in the incident record with supporting evidence
- Full impact scope has been assessed: all affected actor IDs, data classes, governance functions, and time windows are documented
- No additional affected components are being discovered (no new symptom reports within a 4-hour observation window)
- A draft remediation plan has been written and reviewed by the secondary responder
- The governance board has been notified for P0 and P1 incidents per escalation path

### Responsible Actors

| Role | Responsibility |
|---|---|
| Primary on-call (lead investigator) | Drives investigation; documents findings; updates incident record |
| Secondary on-call (investigation support) | Assists with log analysis, evidence review, scope assessment |
| Escalation-level on-call (review) | Reviews investigation findings; approves remediation plan for P1+ |
| Governance board (oversight) | Receives investigation findings for P0 and P1; may direct additional investigation scope |

### Evidence Collection Requirements

During investigation, the following evidence must be collected and preserved:

1. **Incident record updates** — all timeline entries from containment and investigation phases must be persisted
2. **Root cause document** — free-text description of the root cause, with references to specific log entries, evidence records, or configuration records that support the finding
3. **Impact scope record** — list of all affected entity identifiers (actor IDs, data class names, governance function names, time ranges) with evidence references for each
4. **Evidence pipeline state** — a snapshot of all evidence records in the pipeline for the affected scope, with their current status and any anomalies observed
5. **Governance change log** — any governance changes (override grants, policy changes, scope declarations) made in the 7-day window preceding the incident, with actor IDs and timestamps
6. **Rule engine version log** — the active rule version and version history for the affected scope during the incident window
7. **On-call shift log** — which actors were on-call and at what role during the incident onset window (for correlation with incident patterns)
8. **SLA status record** — response deadline and resolution deadline status at investigation phase entry, updated at investigation phase exit

Evidence collected during investigation must be stored in the evidence schema per
`runtime/evidence/schema.py` (WQ-266) and must be referenced by `incident_id`
in the incident record.

---

## Phase 3 — Remediation

### Objective

Eliminate the root cause, restore full governance function, and implement controls
to prevent recurrence. Complete the incident lifecycle and close the incident record.

### Entry Criteria

All of the following must be true before the remediation phase may begin:
- Investigation phase exit criteria have been met
- Root cause document has been completed and reviewed
- Remediation plan has been drafted with specific action items, owners, and deadlines
- P0/P1: Governance board has reviewed and approved the remediation plan
- P2/P3: Secondary on-call has reviewed and acknowledged the remediation plan

### Exit Criteria

All of the following must be true before the remediation phase may be declared complete
and the incident record closed:
- All root cause remediation actions have been completed and verified
- The affected governance function has been restored to normal operation
- A regression window of at least 4 hours has been observed with no recurrence of symptoms
- A post-mortem has been scheduled within 5 business days (P0/P1) or 15 business days (P2/P3)
- The incident record has been updated with `resolved_at` timestamp
- All evidence collected during the incident has been finalized and stored in the evidence schema

### Responsible Actors

| Role | Responsibility |
|---|---|
| Primary on-call (remediation lead) | Executes remediation actions; coordinates with other actors as needed |
| Secondary on-call (verification) | Verifies that remediation actions are complete and effective |
| Escalation-level on-call (sign-off) | Provides sign-off for P0 and P1 remediation completion |
| Governance board (post-mortem owner) | Owns post-mortem scheduling and corrective action tracking |

### Evidence Collection Requirements

During remediation, the following evidence must be collected and preserved:

1. **Remediation action log** — timestamped list of each remediation action taken, the actor who took it, and the evidence that the action was effective
2. **Verification record** — evidence that the governance function has been restored (e.g., system health check results, pipeline throughput metrics, error rate returns to baseline)
3. **Control change record** — any new controls, alerts, or governance mechanisms added to prevent recurrence, with the specific risk they address
4. **Post-mortem schedule** — confirmed date, time, and participants for the post-mortem meeting, recorded in the incident timeline
5. **Final incident record** — incident record updated with `resolved_at`, `root_cause_summary`, `remediation_actions_taken`, and `post_mortem_scheduled_at`
6. **SLA final status** — whether each SLA deadline (response and resolution) was met, with timestamps and any violation details

---

## Phase Sequencing Constraints

### Sequential Only

Phases must proceed in order: containment → investigation → remediation.
No phase may be skipped. A phase cannot begin before the prior phase's exit criteria are met.

If new information discovered during investigation reveals that containment was
incomplete, the incident must return to the containment phase. Re-entry to an earlier
phase must be logged in the incident timeline with a reason.

### No Concurrent Phases

Only one phase is active at any given time for a given incident. If a second incident
occurs during an active response, it is handled by a secondary responder in parallel.
The primary responder does not simultaneously manage two incident phases.

### Phase Transition Records

Every phase transition must produce a `ProcedureExecution` record per
`runtime/procedures/schema.py` (WQ-308):
- `execution_id`: unique identifier (UUID4)
- `procedure_id`: the `procedure_id` of the `ProcedureRecord` for incident_response
- `triggered_by`: `"phase_containment_entry"` | `"phase_containment_exit"` | `"phase_investigation_entry"` | `"phase_investigation_exit"` | `"phase_remediation_entry"` | `"phase_remediation_exit"`
- `event_context`: `{"incident_id": "...", "phase": "...", "actor": "...", "notes": "..."}`
- `executed_at`: ISO8601 UTC timestamp of the transition
- `actor`: actor_id of the responder executing the transition

---

## Incident Closure

An incident is considered closed when:
1. The remediation phase exit criteria have been met
2. The `resolved_at` timestamp has been recorded in the incident record
3. The post-mortem has been scheduled
4. All evidence has been stored in the evidence schema

The incident record remains open during the post-mortem. It is closed after the
post-mortem is completed and corrective actions have been tracked to completion.

---

## Source Grounding

- **This document:** WQ-388
- **ProcedureType enum:** `runtime/procedures/schema.py` (WQ-308)
- **ProcedureRecord and ProcedureExecution:** `runtime/procedures/schema.py` (WQ-308)
- **Severity tiers and SLA references:** `runtime/governance/incident_severity_schema.md` (WQ-388)
- **Evidence schema:** `runtime/evidence/schema.py` (WQ-266)

---

## QA-Verifiable Success Criteria

| # | Criterion | Verification method |
|---|---|---|
| 1 | File exists at `runtime/procedures/incident_response_phases.md` | `test -f runtime/procedures/incident_response_phases.md` must return 0 |
| 2 | Exactly three phases are defined: containment, investigation, remediation | Count `### Phase` headings — must be exactly 3 |
| 3 | Each phase has a defined "Entry Criteria" section | Count "Entry Criteria" headings — must be exactly 3 |
| 4 | Each phase has a defined "Exit Criteria" section | Count "Exit Criteria" headings — must be exactly 3 |
| 5 | Each phase has a defined "Responsible Actors" section | Count "Responsible Actors" headings — must be exactly 3 |
| 6 | Each phase has a defined "Evidence Collection Requirements" section | Count "Evidence Collection" headings — must be exactly 3 |
| 7 | Phase sequencing constraint states phases are sequential only, no skipping | Grep for "sequential\|no concurrent\|cannot be skipped" in phase sequencing section — must have at least 1 match |
| 8 | Phase transition events are defined with at least 6 transition types (entry/exit per 3 phases) | Count distinct `triggered_by` values listed in Phase Sequencing Constraints section — must be ≥ 6 |
| 9 | Evidence collection requirements in each phase list at least 2 specific evidence items | Count numbered evidence items in containment, investigation, and remediation sections — each must be ≥ 2 |
| 10 | QA success criteria section exists and contains at least 10 testable rows | Count rows in QA table — must be ≥ 10 |
