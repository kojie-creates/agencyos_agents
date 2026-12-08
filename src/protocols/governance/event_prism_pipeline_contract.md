# EVF-to-PRISM Pipeline Design Contract

Status: Canonical
wq_id: WQ-UNI-338
Phase: architect_design
Contract Version: 1.0.0
Created: 2026-04-21

---

## Preamble

OBEXGATE three-layer architecture: **Assess (EVF) → Enforce (InnerLight) → Explain (PRISM)**.
EVF is a **blocking gate**, not advisory.
The pipeline is the **Assess-to-Explain bridge**: one EVF submission produces zero or more PRISM reports over time.

This contract replaces the synthetic singleton at `dashboard/server.py:2530` with a properly routed, persistence-backed pipeline.

---

## Section A — EVF Submission Schema (Pipeline Input)

### A.1 Entry Point

The pipeline is triggered by a finalized EVF intake session transitioning to `finalized` status, which emits:

- **EVFSubmission** (`runtime/evf/submission_validator.py`)
- **EVFSubmissionResult** (`runtime/evf/submission_validator.py`)
- **EVFDiagnosticSummary** (`runtime/evf/diagnostic_report.py`) — schema version `1.0.0`

### A.2 EVFSubmission

```
EVFSubmission {
  submission_id:     str          -- Stable UUIDv4 identifier for this submission
  schema_id:         str          -- EVFSchema identifier (e.g. "evf-intake-v2-niti")
  submitted_by:      str          -- Practitioner ID who submitted
  data:              dict[str, Any] -- field_id -> value map (74 fields in v2)
  submitted_at:      str          -- ISO8601 UTC timestamp
}
```

### A.3 EVFSubmissionResult

```
EVFSubmissionResult {
  submission_id:      str
  valid:              bool
  validation_result:  EVFValidationResult
  domain_completions: tuple[DomainCompletion, ...]  -- 10 domains
  admissibility_result: EVFAdmissibilityResult | None
  ready_for_review:   bool
  submitted_at:       str          -- ISO8601 UTC
}
```

### A.4 EVFDiagnosticSummary (v1.0.0)

```
EVFDiagnosticSummary {
  schema_version:      "1.0.0"
  customer_id:          str
  assessment_id:        str          -- UUIDv4; unique per EVF assessment event
  assessed_at:         str          -- ISO8601 UTC
  assessed_by:         str
  assessment_type:     "initial" | "reassessment" | "drift_triggered"
  domains:             tuple[DomainDiagnostic, ...]  -- 10 entries
  composite_indicators: CompositeIndicators  -- 5 booleans
  recommended_tier:    "practitioner" | "tier_1" | "tier_2" | "tier_3"
  blockers:            tuple[str, ...]
  next_review_due:     str          -- ISO8601 UTC; 90-day default
}
```

### A.5 DomainDiagnostic

```
DomainDiagnostic {
  domain_id:          int  -- 1-10
  domain_name:        str  -- e.g. "Execution Boundary Ownership"
  risk_signal:        "indicator_present" | "partial_unclear" | "not_present"
  confidence:         "high" | "medium" | "low"
  evidence_refs:      list[str]
  practitioner_notes: str
  priority_action:    str
}
```

### A.6 EVF-to-PRISM Domain Mapping

10 EVF domains map to 5 PRISM domains:

| EVF Domain | PRISM Domain |
|---|---|
| execution_boundary_ownership | GOVERNANCE |
| incentive_alignment | OPERATIONAL |
| adoption_pathway | GOVERNANCE |
| system_complexity | TECHNICAL |
| evidence_quality | TECHNICAL |
| adversarial_robustness | TECHNICAL |
| drift_and_continuous_validity | OPERATIONAL |
| gate_integrity_under_pressure | OPERATIONAL |
| legal_and_liability_exposure | LEGAL |
| navigation_architecture | GOVERNANCE |

This mapping is implemented in `runtime/evf/prism_bridge.py:_EVF_TO_PRISM_DOMAIN_MAP`.

---

## Section B — PRISM Report Schema (Pipeline Output, 1:N)

One EVF submission (one `assessment_id`) can produce **many PRISM reports** over time.
Each report is an independent `PRISMDecisionPackage`.

### B.1 PRISMDecisionPackage

```
PRISMDecisionPackage {
  package_id:          str   -- UUIDv4; unique per report generation
  system_id:          str   -- From EVFSubmission.system_id (via session)
  domain_evaluations:  tuple[DomainEvaluationRecord, ...]  -- 5 PRISM domains
  gaps:                tuple[EvidenceGap, ...]
  remediation_actions: tuple[RemediationAction, ...]
  overall_score:       float -- 0.0-1.0
  deployable:          bool
  generated_at:        str   -- ISO8601 UTC
  explanation:         DecisionExplanation | None   -- WQ-BRA-002
  explanation_id:      str | None
  trace_id:            str | None
}
```

### B.2 DomainEvaluationRecord

```
DomainEvaluationRecord {
  domain:         PRISMDomain   -- GOVERNANCE | TECHNICAL | OPERATIONAL | LEGAL | FINANCIAL
  score:          float         -- 0.0-1.0
  findings:       tuple[str, ...]
  evidence_refs:  tuple[str, ...]
  evaluated_at:   str           -- ISO8601 UTC
}
```

### B.3 EvidenceGap

```
EvidenceGap {
  criterion_id:  str
  domain:        PRISMDomain
  gap_type:      "missing" | "partial" | "stale"
  description:   str
  severity:      "critical" | "major" | "minor"
}
```

### B.4 RemediationAction

```
RemediationAction {
  action_id:           str
  gap_ref:             str           -- References EvidenceGap.criterion_id
  description:         str
  priority:            "immediate" | "short_term" | "long_term"
  owner_role:          str
  estimated_effort:    str
  regulatory_context:  RegulatoryContext | None
  system_id:           str
  consequence_owner:   str            -- WQ-UNI-183
  accountable_role:    str            -- WQ-UNI-183
  ownership_basis:     str            -- WQ-UNI-183; non-speculative grounding
}
```

### B.5 1:N Cardinality Rule

```
PRISMDecisionPackage.generated_at — each run produces a new package with a new package_id.
assessment_id (EVF) is the parent identifier.
package_id (PRISM) is the child identifier.
One assessment_id -> many package_ids over time.
```

Persistence: `prism_reports.assessment_id` is NOT unique; multiple rows with the same `assessment_id` represent successive reports.

### B.6 Report Types

| Report Type | Trigger | Notes |
|---|---|---|
| `initial` | First submission finalized | Full evaluation |
| `followup` | Reassessment or drift-triggered | Incremental diff from prior |
| `on_demand` | API request via `/api/prism/report/{assessment_id}` | Ad-hoc generation |

---

## Section C — API Contract

### C.1 Pipeline Submission Endpoint (Internal)

```
POST /api/pipeline/evf-to-prism/submit
Triggered by: EVF Intake finalization event
Auth: Service-to-service (internal)
Request Body: {
  session_id:     str   -- EVF IntakeSession.session_id
  assessment_id:  str   -- EVFDiagnosticSummary.assessment_id
}
Response 202: {
  job_id:       str   -- UUIDv4; track via C.3
  assessment_id: str
  status:       "queued"
}
Response 400: { "error": "session_not_finalized" | "assessment_id_missing" }
Response 401: { "error": "unauthorized" }
```

### C.2 PRISM Report Retrieval (Dashboard-Facing)

```
GET /api/prism/report
GET /api/prism/report/{assessment_id}
Auth: X-API-Key header (organisation-level)
Query Params:
  assessment_id   -- optional; if absent, returns latest per-organisation report
  limit          -- optional; default 10; max 100
  offset         -- optional; default 0
Response 200: {
  reports: [
    {
      package_id:      str,
      assessment_id:   str,
      system_id:       str,
      overall_score:   float,
      deployable:      bool,
      generated_at:    str,   -- ISO8601 UTC
      domain_count:     int,   -- always 5
      gap_count:       int,
      action_count:    int,
      report_type:     "initial" | "followup" | "on_demand"
    }, ...
  ],
  pagination: {
    total:  int,
    limit:  int,
    offset: int,
    has_more: bool
  }
}
Response 401: { "error": "ERR_UNAUTHORIZED_INVALID_API_KEY" }
```

### C.3 Pipeline Job Status (Internal)

```
GET /api/pipeline/evf-to-prism/status/{job_id}
Auth: Service-to-service
Response 200: {
  job_id:         str,
  assessment_id:  str,
  status:         "queued" | "running" | "completed" | "failed",
  package_id:     str | null,  -- populated on completion
  error:          str | null,  -- populated on failure
  started_at:     str,          -- ISO8601 UTC
  completed_at:   str | null,
}
Response 404: { "error": "job_not_found" }
```

### C.4 Error States

| HTTP Status | Code | Meaning |
|---|---|---|
| 400 | `ERR_SESSION_NOT_FINALIZED` | Session must be in `finalized` status |
| 400 | `ERR_ASSESSMENT_ID_MISSING` | assessment_id is required |
| 401 | `ERR_UNAUTHORIZED_INVALID_API_KEY` | Invalid or missing X-API-Key |
| 404 | `ERR_ASSESSMENT_NOT_FOUND` | No EVF submission for this assessment_id |
| 404 | `ERR_REPORT_NOT_FOUND` | No PRISM package for this package_id |
| 500 | `ERR_PRISM_PIPELINE_FAILED` | Pipeline threw; include error string |
| 500 | `ERR_EVF_EVALUATION_FAILED` | EVF evaluation threw; include error string |

---

## Section D — UI Contract (Dashboard Consumption)

### D.1 Report Card (Summary View)

```
PRISMReportCard {
  package_id:       str
  assessment_id:    str
  system_id:        str
  overall_score:    float          -- 0.0-1.0; display as percentage
  deployable:       bool
  generated_at:     str            -- ISO8601 UTC; display as human-readable date
  framework_status: list[FrameworkStatusEntry]  -- See D.2
  gap_count:        int
  critical_gaps:    int            -- gaps where severity = "critical"
  recommended_tier: str            -- From EVFDiagnosticSummary
}
```

### D.2 Framework Status Entry

```
FrameworkStatusEntry {
  framework:   str    -- "EU AI Act" | "GDPR" | "SOC 2" | "ISO 27001" | "NIST AI RMF"
  status:      "compliant" | "partial" | "non_compliant" | "not_assessed"
  domains:     list[PRISMDomain]   -- PRISM domains mapped to this framework
}
```

Framework-to-PRISM-domain mapping (from dashboard/server.py:2578–2584):

| Framework | PRISM Domains |
|---|---|
| EU AI Act | LEGAL, TECHNICAL |
| GDPR | LEGAL, OPERATIONAL |
| SOC 2 | TECHNICAL, OPERATIONAL |
| ISO 27001 | TECHNICAL, GOVERNANCE |
| NIST AI RMF | GOVERNANCE, TECHNICAL |

### D.3 Gap List (Detail View)

```
GapListItem {
  criterion_id:  str
  gap_type:      str
  severity:      str
  description:   str
  domain:        str
  priority:      str
  owner_role:    str
}
```

### D.4 Action List (Detail View)

```
ActionListItem {
  action_id:       str
  gap_ref:         str
  description:     str
  priority:        str
  owner_role:      str
  estimated_effort: str
  consequence_owner: str  -- WQ-UNI-183
  accountable_role:  str  -- WQ-UNI-183
  ownership_basis:   str  -- WQ-UNI-183
}
```

### D.5 Dashboard Rendering Rules

1. `overall_score >= 0.8` and `deployable == true`: green badge "Deployable"
2. `overall_score >= 0.5` and `deployable == false`: amber badge "Gaps Remain"
3. `overall_score < 0.5`: red badge "Non-Compliant"
4. `critical_gaps > 0`: show count prominently with red highlight
5. Reports sorted by `generated_at` descending (newest first)
6. Pagination via `limit`/`offset` from API response

---

## Section E — Supabase Persistence Model

### E.1 New Tables

#### evf_prism_pipeline_jobs

```sql
create table if not exists evf_prism_pipeline_jobs (
  job_id          text primary key,
  assessment_id   text not null,
  session_id      text not null,
  status          text not null default 'queued',
  package_id      text,
  error           text,
  created_at      timestamptz default now(),
  started_at      timestamptz,
  completed_at    timestamptz
);
create index if not exists pipeline_jobs_assessment_idx on evf_prism_pipeline_jobs (assessment_id);
create index if not exists pipeline_jobs_status_idx on evf_prism_pipeline_jobs (status);
```

#### prism_reports

```sql
create table if not exists prism_reports (
  package_id      text primary key,
  assessment_id   text not null,
  system_id      text not null,
  overall_score  float not null,
  deployable     boolean not null,
  report_type    text not null,
  report_json    jsonb not null,         -- Full PRISMDecisionPackage as JSON
  evf_summary    jsonb,                   -- Cached EVFDiagnosticSummary for UI
  generated_at   timestamptz not null,
  created_at     timestamptz default now()
);
create index if not exists prism_reports_assessment_idx on prism_reports (assessment_id);
create index if not exists prism_reports_system_idx on prism_reports (system_id);
create index if not exists prism_reports_generated_at_idx on prism_reports (generated_at desc);
```

### E.2 Existing Tables Used

| Table | Purpose |
|---|---|
| `evf_sessions` | Source: IntakeSession; provides session_id, system_id, status |
| `evf_submissions` | EVFSubmission records (via EVFSubmissionStore JSON persistence) |
| `evf_diagnostics` | EVFDiagnosticSummary records (via EVFSubmissionStore JSON persistence) |
| `tickets` | WQ tracking; job metadata stored in `metadata` field |

### E.3 Retention Policy

| Data | Retention |
|---|---|
| `evf_prism_pipeline_jobs` | 30 days after completion |
| `prism_reports` | Indefinite (authoritative record); aged out by separate process |
| `evf_sessions` | Per existing EVF session retention policy |

### E.4 Indexes for 1:N Query Patterns

```sql
-- Get all reports for an assessment (in order)
select * from prism_reports
  where assessment_id = $1
  order by generated_at desc;

-- Get latest report for a system
select * from prism_reports
  where system_id = $1
  order by generated_at desc
  limit 1;

-- Dashboard: latest report per system for an org
select distinct on (system_id) *
  from prism_reports pr
  join evf_sessions s on s.system_id = pr.system_id
  where s.org_id = $1
  order by system_id, generated_at desc;
```

---

## Section F — Singleton Replacement

### F.1 Singleton to be Replaced

**Location**: `dashboard/server.py:2530`
**Handler**: `def _handle_prism_report(self):`
**Current behavior**: Inline synthetic handler that builds hard-coded `PRISMCriterion` list, calls `DomainEvaluator` and `DecisionPackager` directly, and returns a synthetic report without any EVF submission input.

**What it does today** (lines 2530–2622):
1. Authenticates via `X-API-Key`
2. Constructs 12 hard-coded `PRISMCriterion` objects (not derived from EVF)
3. Calls `DomainEvaluator().evaluate_all_domains()` with empty evidence context
4. Calls `DecisionPackager().create_package()`
5. Maps results to a framework posture response
6. Returns JSON — no EVF session, no submission_id, no persistence

**What replaces it**:

| Layer | Replacement |
|---|---|
| Entry point | `GET /api/prism/report` and `GET /api/prism/report/{assessment_id}` routes added to dashboard router (new handlers) |
| Data source | `prism_reports` table queried by `assessment_id` (not inline synthetic) |
| Pipeline trigger | `POST /api/pipeline/evf-to-prism/submit` — called by EVF finalization event |
| Pipeline execution | `PRISMPipeline.run_to_package(EVFSubmission)` in `runtime/prism/api/prism_pipeline.py` — already exists |
| Bridge logic | `EVFPRISMBridge` in `runtime/evf/prism_bridge.py` — already exists |
| Persistence | `prism_reports` table upsert after pipeline completion |
| Job tracking | `evf_prism_pipeline_jobs` table for async job status |

### F.2 Routing Changes Required

1. **Remove** the `elif parsed.path == "/api/prism/report":` branch from `dashboard/server.py`
2. **Add** two new handler methods:
   - `def _handle_prism_report_list(self, parsed):` — handles `GET /api/prism/report`
   - `def _handle_prism_report_detail(self, parsed, assessment_id):` — handles `GET /api/prism/report/{assessment_id}`
3. **New route** in the URL routing table: `elif parsed.path == "/api/pipeline/evf-to-prism/submit":`
4. **Authentication** unchanged: `X-API-Key` header; same org resolution

### F.3 Dependency Chain

```
EVF Intake finalization
  -> POST /api/pipeline/evf-to-prism/submit {session_id, assessment_id}
  -> evf_prism_pipeline_jobs row created (status=queued)
  -> PRISMPipeline.run_to_package(EVFSubmission)
  -> EVFPRISMBridge.evaluate_domains()    [translate EVF -> PRISM input]
  -> PRISMEvidenceGapDetector.detect_gaps()
  -> PRISMPrioritizationEngine.prioritize()
  -> PRISMPackagingEngine.package()        [produces PRISMDecisionPackage]
  -> prism_reports row upserted
  -> evf_prism_pipeline_jobs row updated (status=completed, package_id=...)
  -> GET /api/prism/report/{assessment_id} returns stored report
```

### F.4 Backward Compatibility

The new `GET /api/prism/report` response shape matches the existing shape from the singleton (same `frameworks`, `overall_score`, `overall_status`, `generated_at` fields) to avoid breaking the dashboard frontend.

---

## Section G — Ownership and Constraints

| Concern | Owner | Constraint |
|---|---|---|
| EVF schema fidelity | EVF engine | 74-field v2 Niti Logic instrument |
| Domain mapping | Architect | 10 EVF -> 5 PRISM domains; no divergence |
| PRISM pipeline | PRISM engine | Only via `PRISMPipeline`; no direct evaluator calls |
| Report persistence | Supabase | `prism_reports` is append-only; no mutation post-insert |
| Job state | Pipeline job | `evf_prism_pipeline_jobs.status` is source of truth |
| Dashboard UI | UI layer | Reads only from `prism_reports`; no inline evaluation |
| Singleton removal | Engineering | Must be completed before WQ-UNI-338 closes from QA |

---

## Attestation

This contract was produced by the Architect role per WQ-UNI-338.
It defines structure and constraints only — no implementation code is specified.
Engineering scopes implementation tickets after Product Steward approval gate.

```
wq_id: WQ-UNI-338
phase: architect_design
attested_by: harness-A
attested_at: 2026-04-21T00:00:00Z
design_contract_path: context/governance/evf_prism_pipeline_contract.md
sections_completed: [
  submission_schema, report_schema, api_contract,
  ui_contract, supabase_persistence, singleton_replacement
]
singleton_replaced: dashboard/server.py:2530
ready_for_approval_gate: true
```
