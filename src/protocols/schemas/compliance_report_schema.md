# Compliance Report Schema
# WQ-240 — Compliance Report Generator

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/audit/compliance_report.py

---

## Purpose

Define the canonical schema for regulator-readable compliance reports aggregated
from WQ-236 audit event logs. Reports summarize workflow execution outcomes,
violations, and compliance status for a given time window.

Reports are read-only aggregations — no event records are modified.

---

## 1. Compliance Report Input Schema

```
ComplianceReportInput:
  window:
    start_iso:    string | null   # inclusive; null means open-ended start
    end_iso:      string | null   # inclusive; null means open-ended end

  event_log_path: string         # path to WQ-236 event log (JSONL)
  snapshot_ref:   string | null   # optional snapshot_id to cross-reference
```

---

## 2. Compliance Report Output Schema

```
ComplianceReport:
  report_id:           string              # UUID v4
  generated_at:        string             # ISO8601 UTC
  window:
    start_iso:         string | null
    end_iso:           string | null

  summary:
    total_workflows:   int                # all turn_class events in window
    allowed:           int                # admissibility_result.admissible == true
    blocked:           int                # router.*_blocked events
    overridden:        int                # force_* or override events

  compliance_status:  string             # COMPLIANT | NON_COMPLIANT | UNDER_REVIEW
  status_reason:      string             # human-readable explanation

  top_violations:
    violation_id:      string             # stable identifier
    description:      string             # human-readable description
    count:             int                # occurrences in window
    severity:          string             # HIGH | MEDIUM | LOW

  rule_violations:
    rule_id:           string
    rule_name:         string
    violation_count:   int
    affected_workflows: int

  allowed_workflows_breakdown:
    turn_class:        string
    count:             int

  blocked_workflows_breakdown:
    reason:           string              # block reason string
    count:             int

  data_integrity:
    snapshot_id:       string | null
    content_hash:      string | null
    record_count:       int
    first_trace_id:    string | null
    last_trace_id:      string | null

  schema_version:     string             # fixed "1.0"
```

---

## 3. Compliance Status Determination

```
IF blocked == 0 AND overridden == 0:
    compliance_status = "COMPLIANT"
    status_reason = "No blocked or overridden workflows in reporting window"
ELIF blocked > 0 OR overridden > 0:
    compliance_status = "NON_COMPLIANT"
    status_reason = "Blocked or overridden workflows detected in reporting window"
ELSE:
    compliance_status = "UNDER_REVIEW"
    status_reason = "Report requires manual review"
```

---

## 4. Violation Classification

Violations are derived from event types in the WQ-236 log:

```
router.dispatch_attestation_blocked  → HIGH severity
router.authority_violation           → HIGH severity
router.pipeline_bypass               → HIGH severity
router.admissibility_blocked         → MEDIUM severity
router.state_transition_blocked       → MEDIUM severity
force_dispatch                       → HIGH severity (overridden)
override_authority                   → HIGH severity (overridden)
```

---

## 5. Aggregation Rules

- All counts are unique by `trace_id` — duplicate events for same trace are counted once.
- `total_workflows` includes all turn_class events, regardless of outcome.
- `allowed` counts dispatch events where `admissible == true`.
- `blocked` counts events where any `*_blocked` event was recorded.
- `overridden` counts events where `force_*` or `override_*` was recorded.
- Violations are sorted descending by `count`.
- If a trace_id appears in both blocked and allowed, it counts as blocked only.

---

## 6. Constraints

- Reports must be reproducible: identical inputs must produce identical outputs.
- No event records may be modified or deleted by report generation.
- Report is read-only aggregation — no side effects.
- `generated_at` must be UTC.
- All timestamps in output must be ISO8601 UTC.

---

## Authority

This document is the canonical definition for WQ-240.
Engineering must implement against this contract only.
QA must validate against this contract only.
