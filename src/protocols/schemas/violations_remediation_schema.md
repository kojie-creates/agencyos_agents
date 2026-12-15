# Violations Remediation Section — Auditor-Grade Schema

**Status**: Draft 2026-05-14. Author: coordinator-kojie. Pending architect approval.
**Source**: Gap identified during 2026-05-13 Amelie align session. Confirmed 2026-05-14 by Amelie.
**Authority target**: canonical schema for the **remediation section** of system-generated compliance reports. Sister doc to `context/schemas/compliance_report_schema.md` (WQ-240).

---

## Purpose

Auditors do not accept reports that enumerate violations without showing **how each violation was contained, corrected, verified, and closed**. The existing `compliance_report_schema.md` defines `top_violations` and `rule_violations` rows with counts + severity only. No remediation fields exist.

This schema defines the **per-violation remediation row** that must appear in every system-generated compliance report intended for an external auditor (FRIA, DPIA, Annex IV, ACR, SOC 2 evidence packs, UK regulatory pack, sovereign deployment audit bundles).

Without this schema, OBEXGATE reports remain marketing artefacts rather than regulatory artefacts (Amelie's framing, 2026-05-13).

---

## Section 1 — RemediationRow schema

Each violation in a compliance report carries a `RemediationRow` attached as a sibling structure. One `RemediationRow` per distinct violation occurrence (not per occurrence count — aggregated occurrences share a row).

### 1.1 Required fields

| Field | Type | Description |
|---|---|---|
| `violation_id` | `str` | Stable cross-reference. Format: `vio_{hex_token}`. Matches the `violation_id` in the parent `top_violations` or `rule_violations` row. |
| `article_ref` | `str` | Regulatory article or control reference. Format examples: `"EU AI Act Art. 14"`, `"GDPR Art. 33"`, `"ISO 42001 §6.2.3"`, `"SOC 2 CC7.4"`. |
| `obligation_summary` | `str` | Verbatim one-line statement of what the obligation requires. Sourced from per-framework article registry (e.g. `runtime/reporting/evf_matrix/_eu_ai_act_articles.py`). |
| `breach_description` | `str` | System-generated narrative of what actually happened. NOT boilerplate. Must reference concrete trace_ids, system_ids, time windows. |
| `detected_at` | `str` | ISO8601 UTC timestamp of first detection. |
| `detected_by` | `str` | Detection mechanism. Enum: `admissibility_gate`, `drift_detection`, `audit_log_review`, `user_report`, `external_disclosure`, `regulator_inquiry`, `red_team_exercise`. |
| `severity` | `Literal["HIGH","MEDIUM","LOW"]` | Article-driven (see Section 3). Not author-chosen. |
| `affected_scope` | `dict` | Workflows / users / data subjects / systems impacted. Shape per Section 1.3. |
| `root_cause_category` | `Literal["process","config","training_data","deployment","third_party","unknown"]` | Categorical. `unknown` only permitted when investigation is open. |
| `containment_action` | `ContainmentAction` | Immediate steps to halt blast radius. Shape per Section 1.4. |
| `corrective_action` | `CorrectiveAction` | The fix applied. Shape per Section 1.5. |
| `verification` | `Verification` | Proof the fix worked. Shape per Section 1.6. |
| `recurrence_prevention` | `RecurrencePrevention` | Process / policy change preventing re-occurrence. Shape per Section 1.7. |
| `status` | `Literal["open","contained","corrected","verified","closed"]` | Lifecycle state. Section 2 defines transitions. |
| `closure_signoff` | `ClosureSignoff \| None` | Who approved closure + when. Required when `status == "closed"`. |
| `evidence_bundle_ref` | `str` | Reference to packaged evidence bundle: hashes, log entries, witness chain. Format: `bundle_{hex_token}`. |
| `regulator_disclosure` | `RegulatorDisclosure \| None` | If disclosure required, the disclosure record. Shape per Section 1.8. |
| `schema_version` | `str` | Fixed `"1.0"` for this schema. |

### 1.2 Forbidden fields

A `RemediationRow` MUST NOT contain:
- `note` / `comment` / `description` free-text outside the structured fields above (forces auditor-readable structure)
- Author-set severity (severity is article-driven, see Section 3)
- Author-set status without a corresponding state transition record (see Section 2)

### 1.3 affected_scope structure

```
affected_scope:
  workflow_ids:    list[str]    # WQ trace_ids affected
  user_count:      int          # distinct users / actors (0 if not applicable)
  data_subjects:   int          # distinct data subjects (GDPR-style; 0 if not applicable)
  system_ids:      list[str]    # AI systems involved
  time_window:
    start_iso:     str          # earliest affected event
    end_iso:       str          # latest affected event (== detected_at if instantaneous)
  jurisdiction_codes: list[str] # ISO 3166-1 alpha-2 + special codes (EU, UK)
```

### 1.4 ContainmentAction structure

```
ContainmentAction:
  action_taken:      str                    # narrative of immediate response
  action_owner:      str                    # role or user_id accountable
  initiated_at:      str                    # ISO8601 UTC
  completed_at:      str | None             # null while in progress
  blast_radius_halted: bool                 # was further spread stopped
  artifacts:         list[str]              # evidence hashes / log entry refs
```

### 1.5 CorrectiveAction structure

```
CorrectiveAction:
  action_type:       Literal["code_change","config_update","retraining","policy_change","data_deletion","access_revocation","disclosure","other"]
  description:       str                    # what was done
  action_owner:      str
  due_by:            str                    # ISO8601 UTC; article-driven (see Section 3)
  started_at:        str
  completed_at:      str | None
  change_references: list[str]              # commit SHAs, ticket IDs, policy doc refs
  artifacts:         list[str]              # evidence hashes
```

### 1.6 Verification structure

```
Verification:
  method:            Literal["test_run","replay","witness_attestation","independent_audit","external_assessment"]
  performed_by:      str                    # MUST differ from CorrectiveAction.action_owner (SoD)
  performed_at:      str
  evidence_refs:     list[str]              # hashes, log entries, witness signatures
  result:            Literal["pass","fail","inconclusive"]
  notes:             str | None             # only for inconclusive
```

### 1.7 RecurrencePrevention structure

```
RecurrencePrevention:
  preventive_actions: list[str]             # process / policy / control changes
  owner:              str
  implemented_at:     str | None            # null until implemented
  monitoring_plan:    str                   # how recurrence will be detected if attempted
```

### 1.8 RegulatorDisclosure structure

```
RegulatorDisclosure:
  regulator_body:    str                    # e.g. "ICO", "CNIL", "EU AI Office", "FCA"
  jurisdiction:      str                    # ISO 3166-1 alpha-2
  required_by:       str                    # ISO8601 UTC deadline (article-driven, see Section 3)
  disclosed_at:      str | None
  disclosure_ref:    str | None             # case number or filing reference
  status:            Literal["required","scheduled","disclosed","acknowledged"]
```

### 1.9 ClosureSignoff structure

```
ClosureSignoff:
  signed_by:         str                    # role or user_id
  signed_at:         str
  signature_ref:     str                    # witness attestation hash (signature must be cryptographically verifiable via runtime/witness)
```

---

## Section 2 — Status lifecycle

```
open
  └─> contained        (after ContainmentAction.completed_at present + blast_radius_halted=true)
       └─> corrected   (after CorrectiveAction.completed_at present)
            └─> verified (after Verification.performed_at + Verification.result == "pass")
                 └─> closed (after ClosureSignoff present)
```

### Transitions

Each transition MUST emit an event to the audit log (`runtime/audit/`) and a witness attestation. Status field in the report is read-only; it is computed from the presence + values of the transition records.

### Reopens

If a `verified` or `closed` violation recurs (matched by `article_ref` + `affected_scope` overlap), the new occurrence does NOT reuse the prior `violation_id`. A new row is created with `breach_description` referencing the prior `violation_id` for traceability, and the prior row's `recurrence_prevention.monitoring_plan` is flagged as `triggered`.

---

## Section 3 — Per-Article severity + deadline table

Severity and corrective-action `due_by` are article-driven. This is the canonical table. Engineering must derive — not author — these values.

### 3.1 EU AI Act

| Article | Obligation | Severity | Notify regulator within | Correct by |
|---|---|---|---|---|
| Art. 14 | Human oversight failure | HIGH | per Art 73 (serious incident) — 15 days | 30 days |
| Art. 15 | Accuracy / robustness / cybersecurity | HIGH | per Art 73 if serious incident | 30 days |
| Art. 9 | Risk management system failure | MEDIUM | none unless cascade | 60 days |
| Art. 10 | Data governance failure | HIGH (if rights impact) / MEDIUM otherwise | per GDPR Art 33 if personal data | 30 days |
| Art. 11 | Technical documentation gap | LOW | none | 90 days |
| Art. 12 | Record-keeping failure | MEDIUM | none | 60 days |
| Art. 13 | Transparency failure | MEDIUM | none unless deployer-impact | 60 days |
| Art. 16 | Provider obligation breach | HIGH | EU AI Office — case by case | 30 days |
| Art. 26 | Deployer obligation breach | MEDIUM | none | 60 days |
| Art. 27 | FRIA missing for high-risk system | HIGH | per Art 73 | 30 days |
| Art. 50 | Transparency to natural persons | MEDIUM | none unless mass | 60 days |
| Art. 72 | Post-market monitoring failure | MEDIUM | none | 60 days |
| Art. 73 | Serious incident | HIGH | 15 days (immediate fatality: 2 days) | 30 days |

### 3.2 GDPR

| Article | Obligation | Severity | Notify regulator within | Correct by |
|---|---|---|---|---|
| Art. 5 | Lawfulness / purpose limitation / data min | HIGH | per Art 33 if personal data breach | 30 days |
| Art. 22 | Automated decision-making | HIGH | per Art 33 | 30 days |
| Art. 25 | Data protection by design | MEDIUM | none | 60 days |
| Art. 32 | Security of processing | HIGH | per Art 33 | 30 days |
| Art. 33 | Breach notification | HIGH | **72 hours** (DPA) | n/a (this IS the notification) |
| Art. 34 | Subject notification | HIGH | "without undue delay" | n/a |
| Art. 35 | DPIA missing | MEDIUM | none unless high risk | 30 days |

### 3.3 NIS2

| Article | Obligation | Severity | Notify regulator within | Correct by |
|---|---|---|---|---|
| Art. 23 | Significant incident | HIGH | **24h early warning + 72h notification + 1 month final** | per CSIRT |

### 3.4 SOC 2

| Trust Service Criteria | Severity | Correct by |
|---|---|---|
| CC1-CC9 (Common Criteria) | varies by criterion | per Type 2 attestation cycle |
| CC7.4 (Incident management) | HIGH | 30 days |
| Availability / Confidentiality / Processing Integrity / Privacy | per criterion | per Type 2 |

### 3.5 UK SMCR / FCA / PRA

| Reference | Obligation | Severity | Correct by |
|---|---|---|---|
| SYSC 4.1 | Effective control | HIGH | 30 days |
| SMCR SMF | Senior Manager accountability breach | HIGH | per FCA case |
| UK GDPR Art. 22 | ADM | HIGH | per ICO |

### 3.6 ISO 42001

| Section | Obligation | Severity | Correct by |
|---|---|---|---|
| §6.1 | Risk assessment | MEDIUM | per cycle |
| §6.2 | AI objectives | MEDIUM | per cycle |
| §8.1 | Operational planning + control | HIGH | 30 days |
| §10 | Improvement / nonconformity | HIGH | 30 days |

### 3.7 Extensibility

New jurisdictions add subsections following the same shape: `(article_ref, obligation, severity, notify_within, correct_by)`. Per-Article registry files in `runtime/reporting/<framework>/` are the runtime source of truth; this schema doc is the spec.

---

## Section 4 — Auditor-grade template language patterns

Reports must use **structured, evidentiary language**, not marketing language. Below are the canonical patterns. The report builder MUST produce text matching these patterns; deviations require architect sign-off.

### 4.1 Breach description pattern

```
On {detected_at}, {detection_method} identified that {affected_scope_summary}
was {breach_action} in violation of {article_ref} ({obligation_summary}).
Affected: {workflow_count} workflows, {user_count} users, {data_subject_count}
data subjects across {jurisdictions}. Root cause: {root_cause_category}.
Reference trace_id: {primary_trace_id}.
```

Example (auto-generated):
> On 2026-05-13T14:32:17Z, drift_detection identified that 3 high-risk
> AI systems were operating outside calibrated accuracy thresholds in violation
> of EU AI Act Art. 15 (Accuracy, robustness and cybersecurity). Affected: 247
> workflows, 89 users, 0 data subjects across EU. Root cause: training_data.
> Reference trace_id: tr_8f3a2c91.

### 4.2 Containment action pattern

```
At {initiated_at}, {action_owner} executed {action_taken}. Blast radius halted:
{blast_radius_halted}. Completed: {completed_at}. Evidence: {artifacts[*]}.
```

### 4.3 Corrective action pattern

```
Corrective action ({action_type}) initiated {started_at} by {action_owner}.
{description}. Due by {due_by} per {article_ref}. Completed: {completed_at}.
Change references: {change_references[*]}.
```

### 4.4 Verification pattern

```
Verification performed by {performed_by} (independent of correction owner)
at {performed_at} via {method}. Result: {result}. Evidence hashes:
{evidence_refs[*]}.
```

### 4.5 Recurrence prevention pattern

```
To prevent recurrence: {preventive_actions[*]}. Owner: {owner}. Implemented:
{implemented_at}. Monitoring: {monitoring_plan}.
```

### 4.6 Closure pattern

```
Closed {closure_signoff.signed_at} by {closure_signoff.signed_by} with witness
attestation {closure_signoff.signature_ref} (cryptographically verifiable via
runtime/witness).
```

### 4.7 Forbidden language

The report builder MUST NOT emit:
- Marketing adjectives: "robust", "comprehensive", "industry-leading", "best-in-class"
- Hedging without quantification: "may have", "could", "potentially" (unless from `Verification.result == "inconclusive"` + `notes`)
- Forward-looking commitments without an action record
- Passive voice when the actor is known

---

## Section 5 — Data sources (runtime → report mapping)

| RemediationRow field | Runtime source |
|---|---|
| `violation_id`, `article_ref` | `runtime/audit/` access log (WQ-253) + per-framework registries |
| `obligation_summary` | per-framework Article registry (e.g. `runtime/reporting/evf_matrix/_eu_ai_act_articles.py`) |
| `breach_description` | `runtime/decision_graph/` causal trace + `runtime/audit/` events |
| `detected_at`, `detected_by` | `runtime/audit/` immutable access log |
| `affected_scope` | `runtime/decision_graph/` chain store + `runtime/admissibility/` field authority map |
| `root_cause_category` | `runtime/diagnostics/` confidence surface + `runtime/reflect/` drift incident review |
| `containment_action` | `runtime/enforcement/` outcome store + `runtime/audit/` events |
| `corrective_action` | engineering closure events in `runtime/audit/` (ticket links, commit SHAs) |
| `verification` | `runtime/witness/` Ed25519 attestations + `runtime/audit/` independent review records |
| `recurrence_prevention` | `runtime/reflect/` policy_feedback + `runtime/policy_registry/` versioning |
| `evidence_bundle_ref` | `runtime/audit/` auditor evidence bundles + `runtime/reporting/evidence_packager/` |
| `regulator_disclosure` | new — requires `runtime/regulator_disclosure/` (likely new package; see open question 1) |
| `closure_signoff` | `runtime/witness/` signed signoff event |

---

## Section 6 — Open questions

1. **Does `runtime/regulator_disclosure/` exist?** Initial scan suggests no. If not: new package required for tracking regulator notifications (NIS2 24h/72h, GDPR 72h, EU AI Act Art 73 15-day). Suggest opening as separate ticket.

2. **Independence-of-verification (SoD)** — schema enforces `Verification.performed_by` ≠ `CorrectiveAction.action_owner`. Runtime needs to detect + reject same-actor verification. Likely lives in `runtime/sod/` (Separation of Duties) — already shipped per audit. Need to wire into report builder.

3. **Per-framework severity drift** — Section 3 hardcodes severity per Article. If a new framework version downgrades severity, table needs versioning. Suggest `schema_version` per framework subsection + a `framework_version` field on each RemediationRow.

4. **Multi-jurisdiction violations** — when one breach implicates EU AI Act Art 14 AND GDPR Art 22 AND ISO 42001 §8.1, do we emit 3 RemediationRows or 1 with a list of article_refs? Recommend 3 rows with shared `evidence_bundle_ref` for cross-reference. Defer to architect.

5. **Witness attestation availability** — Section 1.9 requires `closure_signoff.signature_ref` resolves to a cryptographically verifiable witness attestation. If `runtime/witness/` is not deployed for the tenant, closure cannot be auditor-grade. Need fallback or hard requirement decision.

---

## Section 7 — Verification step

Three test cases validate the schema:

### Case 1 — Full lifecycle
GDPR Art 33 breach detected, contained within 24h, corrected within 48h, verified by independent reviewer, closed with witness signoff. Report generated includes complete RemediationRow with all transitions present.

### Case 2 — Open in-progress
EU AI Act Art 14 breach detected, contained, correction in progress past due_by. Report shows `status: corrected = false`, `due_by` in past, escalation_required surfaces in report.

### Case 3 — Recurrence
Violation closed 30 days prior recurs. New RemediationRow created with new `violation_id`. Prior row's `recurrence_prevention.monitoring_plan` flagged as `triggered`. Both rows appear in report with cross-reference.

---

## Constraints

- No marketing language in any auto-generated field
- Severity is article-driven, not author-chosen
- SoD enforced: verification owner ≠ correction owner
- Closure requires cryptographic witness signoff
- Status field is computed, not authored
- All timestamps ISO8601 UTC

---

## Authority

This document defines the canonical schema for the violations remediation section of system-generated compliance reports. Engineering must implement the `RemediationRow` schema and the report-builder integration. QA must validate that reports produced for InDA pilot and investor-facing audits contain remediation sections matching this schema.

Sibling docs:
- `context/schemas/compliance_report_schema.md` — generic report skeleton (WQ-240)
- `runtime/reporting/evf_matrix/_eu_ai_act_articles.py` — EU AI Act per-Article obligation registry
- `context/governance/remediation_path.md` — DIFFERENT concept (admissibility retry); do not confuse
