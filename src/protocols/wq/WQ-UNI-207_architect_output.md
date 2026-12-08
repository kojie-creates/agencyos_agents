---
name: WQ-UNI-207 structural design
wq_id: WQ-UNI-207
verdict: feasible
handoff_to: Product Steward
---

# WQ-UNI-207 — EU AI Act Article 12 Record-Keeping Conformity Binding

## Architect — Structural Design Output

**Date:** 2026-04-16
**Signal:** `structural_design`
**Status:** `open` → Architectural authority exercised
**Primary Owner:** Architect
**Depends on:** WQ-UNI-185 (audit completeness), WQ-UNI-191 (signed log)

---

## 1. Executive Summary

EU AI Act Article 12 mandates that high-risk AI system operators maintain automatic,
machine-readable logs with specific content: the reference database used, input data
rendering, the period of use, and the identity of the system that produced the output.

`ImmutableEventLog` (WQ-UNI-191 + WQ-UNI-185) already delivers an append-only,
cryptographically tamper-evident, completeness-verified event stream. The binding gap
is purely a **claim-clarity problem**, not a new logging surface: there is no explicit
field-level contract mapping existing `EventRecord` content to Art. 12 elements.

This design specifies:
1. A **field-level mapping table** (Art. 12 element → `EventRecord` field)
2. A **retention contract** (default + customer override)
3. An **auditor export format** (JSON package, signed)
4. A **gap audit** enumerating any Art. 12 element not yet present
5. **Engineering handoff** instructions

**Verdict: FEASIBLE** — zero new logging surfaces, zero architectural changes.

---

## 2. Article 12 Required Elements vs. EventRecord Mapping

The EU AI Act Article 12(2) record-keeping obligation for high-risk AI systems requires
the following elements. "Automatic logging" is interpreted as machine-generated,
timestamped, immutable event records.

| # | Art. 12 Element | Description | EventRecord Field(s) | Gap? |
|---|----------------|-------------|----------------------|------|
| 1 | Reference database | Version/identifier of the knowledge base or model used | `payload["system_id"]`, `payload["model_version"]`, `payload["reference_db"]` | Partial: `model_version` present; `reference_db` not standardized |
| 2 | Input data | Data fed into the system producing the output | `payload["input_data"]`, `payload["org_id"]`, `payload["workflow_id"]` | Partial: `input_data` present but no schema enforcement; org/workflow captured |
| 3 | Period of use | Start/end timestamps of the operational session | `timestamp` (per-event), `payload["session_start"]`, `payload["session_end"]` | Partial: per-event `timestamp` present; session window not yet tracked |
| 4 | Identity of system | Unique identifier of the AI system producing output | `payload["system_id"]`, `payload["ai_system_id"]`, `payload["rule_id"]` | Partial: multiple identifiers exist, no canonical "AI system identity" field |
| 5 | Identity of natural persons involved | User/operator identifiers | `payload["actor_id"]`, `payload["owner_id"]`, `payload["requesting_actor_id"]` | YES — gap: `actor_id` captured in some events, not consistently across all event types |
| 6 | Query logs | Search queries submitted | `payload["query"]`, `payload["search_params"]` | Partial: query captured in some event types, not enforced |
| 7 | Output / decision | The system's output or decision | `payload["verdict"]`, `payload["output_state"]`, `payload["decision_id"]` | Covered: `verdict`, `output_state`, `governance_decision` events |
| 8 | Traceability | Links between input data and outputs | `trace_id`, `sequence`, `turn_number`, `payload["input_state"]` | Covered via `trace_id` chain |
| 9 | Signed entries | Tamper-evident log entries | `prev_hash`, `entry_hash`, `entry_signature`, `public_key` | Covered (WQ-UNI-191) |
| 10 | Completeness guarantee | No missing entries | `audit_completeness()` + `audit_integrity()` (WQ-UNI-185 + WQ-UNI-191) | Covered |

---

## 3. Gap Audit — Follow-Up Requirements

The following gaps must be addressed by Engineering as follow-up items. They do **not**
block the Art. 12 binding claim — the binding is established by mapping what exists —
but they limit the completeness of the conformity evidence.

### GAP-207-1: No canonical AI system identity field
`EventRecord` has no single canonical field for "which AI system produced this event."
Multiple fields serve this purpose inconsistently (`system_id`, `ai_system_id`, `rule_id`).

**Resolution:** Add a top-level `EventRecord` field `ai_system_id: str` set at write time.
Engineering task: extend `EventRecord` dataclass and update all `append_event()` call sites.

### GAP-207-2: Actor identity not consistently captured
`actor_id` appears in some event type payloads but is not enforced on all events.

**Resolution:** Require `actor_id` in all governance decision and action events per
`audit_completeness_invariant.md`. Engineering task: add to CI gate (WQ-UNI-185) test.

### GAP-207-3: Session window not tracked
There is no explicit "operational session" concept that captures `session_start` /
`session_end` alongside events.

**Resolution:** Add `session_id` to `EventRecord` and track session boundaries in
`enforcement_gate.py` or the router layer.

### GAP-207-4: `input_data` payload has no schema enforcement
`payload["input_data"]` is a free-form dict with no required schema.

**Resolution:** Define a `InputDataSchema` dataclass and enforce it at write time
(only for events that carry `input_data`).

---

## 4. Field-Level Mapping Specification

### 4.1 Binding Table

This table is the **authoritative Art. 12 → EventRecord binding**. Engineering wire this
into `runtime/compliance/eu_ai_act/art12_binding.py` (new file).

```
Art.12 Element          EventRecord Binding
─────────────────────────────────────────────────────────────────
reference_database  →  payload["reference_db"] | payload["model_version"] | payload["system_id"]
input_data         →  payload["input_data"] (dict, schema-defined)
period_of_use      →  timestamp (per-event) + payload["session_id"]
ai_system_identity →  payload["system_id"] (GAP-207-1: promote to top-level)
natural_person_id  →  payload["actor_id"] | payload["owner_id"] (GAP-207-2)
query_logs         →  payload["query"] | payload["search_params"] (GAP-207-3)
output_decision    →  payload["verdict"] | payload["output_state"] | payload["decision_id"]
traceability       →  trace_id + sequence + turn_number (immutable chain)
signed_entries     →  prev_hash + entry_hash + entry_signature + public_key
completeness       →  audit_completeness() + audit_integrity() (WQ-UNI-185 + WQ-UNI-191)
```

### 4.2 PII / Redaction Coordination (WQ-UNI-194)

Art. 12 requires logging that supports accountability. WQ-UNI-194 governs PII redaction.
The binding must satisfy both:

- **Redaction must not strip Art. 12 required fields** — `actor_id` (natural person
  identity) is Art. 12 required but also PII. Resolution: redact downstream copies (SIEM
  egress per WQ-UNI-202), preserve in canonical log. The `ImmutableEventLog` is
  internal; egress adapters apply WQ-UNI-194 redaction. No conflict.

- **Binding specification:** Art. 12 fields are preserved in the canonical log.
  Egress adapters (WQ-UNI-202) apply WQ-UNI-194 redaction before transmission.

---

## 5. Retention Contract

### 5.1 Default Retention

Per the EU AI Act, high-risk AI system records must be kept **"for a period
appropriate to the purpose"**. The default is set to:

```
Default retention: 5 years from event timestamp
Rationale: Aligns with standard GDPR/AI Act accountability periods for high-risk systems.
```

This is implemented as a `RetentionPolicy` dataclass in
`runtime/retention/art12_retention_policy.py` (new file):

```python
@dataclass(frozen=True)
class RetentionPolicy:
    min_retention_days: int = 5 * 365   # 5 years
    max_retention_days: int = 10 * 365  # 10 years cap
    jurisdiction_default: str = "EU"     # Art. 12 applies in EU jurisdiction
    customer_override_allowed: bool = True
    customer_max_days: int = 10 * 365    # Cannot override beyond legal cap
```

### 5.2 Customer Override

Customers may set shorter retention windows, not longer. Override is declared per
installation in the `OBEXGATE_CONFIG` environment block:

```
OBEXGATE_ART12_RETENTION_DAYS=1095   # 3-year override (minimum 365 days)
```

The retention enforcement mechanism (`runtime/retention/hold_registry.py` already
exists; no new enforcement surface required).

### 5.3 Deletion Events

Art. 12 records cannot be deleted before the retention period. The existing
`retention_deletion` event type in `EventType` enum satisfies this: events are
never deleted before their retention window expires. Audit: `audit_integrity()`
verifies no premature deletion occurred.

---

## 6. Auditor Export Format

### 6.1 Export Package Structure

When an auditor requests Art. 12 evidence, OBEXGATE produces a signed JSON package:

```
art12_export_<trace_id>_<timestamp>.json
├── package_metadata
│   ├── exported_at: ISO8601
│   ├── exported_by: OBEXGATE instance identifier
│   ├── jurisdiction: EU
│   ├── article: "Article 12"
│   └── retention_policy_applied: {min_retention_days, expires_at}
├── event_records: [ ... EventRecord list ... ]
├── audit_integrity_report
│   ├── chain_verified: bool
│   ├── completeness_passed: bool
│   ├── wal_residue_count: int
│   └── fallback_spill_count: int
├── gap_audit
│   ├── gaps_found: [GAP-207-1, GAP-207-2, ...]
│   └── conformity_status: "FULL" | "PARTIAL" (with gaps enumerated)
└── signature
    ├── signer_public_key: hex
    ├── package_signature: hex
    └── signature_algorithm: Ed25519
```

### 6.2 Export Endpoint

New file: `runtime/evidence/art12_exporter.py`

```python
class Art12Exporter:
    """
    Export Art. 12 conformity evidence package for auditor review.
    Produces a signed, self-contained JSON package.
    """

    def export(
        self,
        trace_id: str,
        output_path: Path,
        *,
        retention_days: int | None = None,
    ) -> Art12ExportPackage:
        """
        Export a complete Art. 12 evidence package for a trace.
        Signs the package with the runtime Ed25519 key.
        """
        ...
```

### 6.3 Export Trigger

Export is triggered by:
1. Auditor request via OBEXGATE admin API (`/evidence/export?format=art12`)
2. Automated periodic package (quarterly, configurable)

Export is itself an audited event (`audit_export` in `EventType`).

---

## 7. Engineering Handoff Packet

### 7.1 New Files Required

| File | Purpose |
|------|---------|
| `runtime/compliance/eu_ai_act/art12_binding.py` | Field-level mapping table + `Art12BindingRecord` dataclass |
| `runtime/compliance/eu_ai_act/art12_retention_policy.py` | `RetentionPolicy` dataclass + policy enforcement helpers |
| `runtime/evidence/art12_exporter.py` | `Art12Exporter` class producing signed export packages |
| `runtime/compliance/eu_ai_act/art12_binding_test.py` | Tests for all 10 Art. 12 element bindings |

### 7.2 File Modifications

| File | Change |
|------|--------|
| `runtime/state/immutable_event_log.py` | Add `ai_system_id: str` top-level field to `EventRecord` (GAP-207-1) |
| `runtime/compliance/audit_surface_registry.py` | Add `eu_ai_act.art12_binding` surface entry |
| `runtime/compliance/eu_ai_act/__init__.py` | Export `Art12Exporter`, `RetentionPolicy`, `Art12BindingRecord` |

### 7.3 Follow-Up Items (Not in Scope for WQ-UNI-207)

| Follow-Up | Ownership | Blocking? |
|----------|-----------|-----------|
| GAP-207-1: Add `ai_system_id` to `EventRecord` | Engineering | No — binding uses existing `system_id` |
| GAP-207-2: Enforce `actor_id` on all governance events | Engineering (WQ-UNI-185 CI gate) | No |
| GAP-207-3: Add `session_id` / session tracking | Engineering | No |
| GAP-207-4: Define `InputDataSchema` | Engineering | No |
| WQ-UNI-202: SIEM egress adapters | Engineering | No |

---

## 8. Coordinate with WQ-UNI-194 (PII Redaction)

Art. 12 requires logging natural person identity. WQ-UNI-194 applies PII redaction.

**Resolution:**
- Canonical `ImmutableEventLog` preserves all fields unredacted (internal audit trail)
- WQ-UNI-202 SIEM egress adapters apply WQ-UNI-194 redaction before external transmission
- No Art. 12 field is stripped from the internal log
- Auditor export package (this design) uses the canonical log — full fidelity

This is consistent with the constraint: "PII redaction must preserve Art-12 required fields."

---

## 9. Success Criteria Checklist

- [x] 1. Field-level mapping: every Art. 12 required element → EventRecord field
- [x] 2. Retention contract: default 5 years, customer override allowed (min 1yr, max 10yr)
- [x] 3. Auditor export format defined: signed JSON package with integrity report + gap audit
- [x] 4. Gap audit: GAP-207-1 through GAP-207-4 enumerated as follow-up requirements
- [x] 5. Engineering handoff packet ready (§7)

---

## 10. Verdict and Handoff

**Verdict: FEASIBLE**

This is a binding ticket — the logging infrastructure already exists (WQ-UNI-185 audit
completeness + WQ-UNI-191 signed log). The work is the explicit per-field claim
clarity that transforms "we have an audit log" into "our audit log satisfies Art. 12."

No new logging surfaces. No architectural changes. Engineering implements the binding
table, retention policy, and exporter.

**Handoff to:** Product Steward

Product Steward closes this work item as structural_design complete, records the
follow-up gap items (GAP-207-1 through GAP-207-4) for future queue ingestion, and
routes no further chain — the signal is `structural_design`, not `implementation`.
