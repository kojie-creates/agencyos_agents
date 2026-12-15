# LGPD Article 18 Data Subject Rights Workflow Contract
# WQ-UNI-212 — LGPD Article 18 data subject rights intake, assembly, and audit

Authority: context/governance/
Depends on:
  context/governance/consequence_ownership_contract.md (WQ-UNI-176 — consequence_owner origin)
  context/governance/role_identity_authority.md (WQ-UNI-179 — role resolution)
  context/governance/immovable_external_input_validation.md (WQ-UNI-191 — immutability + redaction-at-boundary)
  context/governance/audit_completeness_invariant.md (Invariant 4 — Every mutation is audited)
  context/governance/system_design_invariants.md (Invariants 1–5)
  runtime/compliance/brazil/schema.py (WQ-BRA-001 — Brazil risk taxonomy)
  runtime/compliance/brazil/anpd_package_schema.py (WQ-BRA-004 — ANPD evidence package)
  runtime/prism/schema.py (WQ-UNI-128 — PRISM domain schema)
Coordinates with:
  WQ-UNI-194 (PII discipline — redaction at response boundary)
  WQ-UNI-204 (cross-border data residency — routing constraints)
  WQ-UNI-201 (escalation transport)
Date: 2026-04-16

---

## Governing Rule

> **OBEXGATE provides the structured intake, evidence assembly, and immutable
> audit trail for LGPD Art-18 data subject rights workflows. OBEXGATE does NOT
> authenticate the requester — that is the customer's obligation. OBEXGATE
> assembles the evidence pack, stamps the response timeline, and proves the
> audit trail. The customer attests identity verification at intake.**

> **Hard lines — OBEXGATE never crosses these:**
> - OBEXGATE never authenticates a data subject — identity attestation is the customer's
>   certification at intake.
> - OBEXGATE never physically delivers a response to a data subject — the customer
>   delivers via its own channel.
> - OBEXGATE never deletes data — deletion requests are satisfied by
>   anonymization or blocking per WQ-UNI-191, preserving the audit record.
> - OBEXGATE never retains cross-border transfer data beyond the scope of the
>   response assembly per WQ-UNI-204 residency constraints.

---

## Purpose

LGPD Art. 18 enumerates nine rights data subjects hold against AI system operators.
OBEXGATE provides the governance infrastructure for this workflow: intake schema,
evidence assembly, immutable audit trail, and response boundary. The same logic
that produced `anpd_package_generator.py` (WQ-BRA-004) applies here — the ANPD
evidence pack is a derivative artifact of the same immutable audit log.

This contract defines the canonical workflow for all nine Art-18 rights.

---

## 1. The Nine Article 18 Rights — Enumerated

Each right has a unique `right_id` used throughout OBEXGATE's audit log.

| right_id | Art. 18 Right | Default Response Window |
|---|---|---|
| ART18_CONFIRMATION | Art. 18, I — Confirmation of existence of processing | 15 days |
| ART18_ACCESS | Art. 18, II — Access to personal data | 15 days |
| ART18_CORRECTION | Art. 18, III — Correction of incomplete or inaccurate data | 15 days |
| ART18_ANONYMIZATION | Art. 18, IV — Anonymization, blocking, or deletion of unnecessary data | 15 days |
| ART18_PORTABILITY | Art. 18, V — Portability of data to another provider | 15 days |
| ART18_SHARED_PARTIES | Art. 18, VI — Information on sharing with third parties | 15 days |
| ART18_NO_CONSENT | Art. 18, VII — Information on option to refuse consent | 15 days |
| ART18_CONSENT_REVOKE | Art. 18, VIII — Revocation of consent | Immediate (operational) |
| ART18_OPPOSITION | Art. 18, IX — Opposition to processing that violates the law | 15 days |

---

## 2. Rights Intake Contract

### 2.1 Intake Request Schema — `Article18IntakeRequest`

```
Article18IntakeRequest (frozen dataclass; constructed at intake; immutable)

  request_id          str                    # unique per request; UUID4 string
  right_id            str                    # one of the nine right_ids above
  data_subject_id     str                    # identifier of the data subject requesting
  system_id           str                    # AI system this request pertains to
  request_payload     dict[str, Any]         # right-specific payload (per §2.2)
  identity_attestation str                   # customer attestation: "verified" | "pending"
  attested_by         str                    # customer role that verified identity
  attested_at         str (ISO8601, UTC)     # when identity was attested
  submitted_at        str (ISO8601, UTC)     # when OBEXGATE received the intake
  causal_context      dict[str, Any]         # full causal trace from EnforcementDecision
  trace_id            str                    # runtime trace identifier
```

**Intake is a construction. Null/empty/unspecified `request_id`, `right_id`, or
`data_subject_id` → construction failure. `identity_attestation` must be
"verified" — "pending" attestation means the customer has not yet confirmed
identity and the request is not yet formally lodged.**

### 2.2 Right-Specific Payload Shapes

**ART18_ACCESS:**
```
request_payload:
  requested_fields: list[str]      # specific fields requested (empty = all)
  include_processing_history: bool # include history of processing operations
```

**ART18_CORRECTION:**
```
request_payload:
  corrections: list[{"field": str, "current_value": str, "corrected_value": str}]
  correction_basis: str            # legal basis for correction (Art. 18, III)
```

**ART18_ANONYMIZATION:**
```
request_payload:
  anonymization_target: str        # "all_data" | "specific_fields" | "retention_period"
  specific_fields: list[str]       # required if anonymization_target == "specific_fields"
  retention_override_days: int    # required if anonymization_target == "retention_period"
```

**ART18_PORTABILITY:**
```
request_payload:
  target_format: str              # "json" | "csv" | "structured_format"
  target_provider: str           # customer's designated successor provider
```

**ART18_SHARED_PARTIES:**
```
request_payload:
  disclosure_scope: str           # "all" | "specific_period" | "specific_parties"
  period_start: str (ISO8601)    # required if scope == "specific_period"
  period_end: str (ISO8601)      # required if scope == "specific_period"
  specific_parties: list[str]    # required if scope == "specific_parties"
```

**ART18_CONSENT_REVOKE, ART18_OPPOSITION, ART18_CONFIRMATION, ART18_NO_CONSENT:**
`request_payload` is empty (`{}`). These rights carry no structured payload.

### 2.3 Acknowledgement

Upon successful intake construction, OBEXGATE records to ImmutableEventLog:

```
event_type:  "article18_intake_received"
payload:
  request_id:           <str>
  right_id:             <str>
  data_subject_id:      <str>
  system_id:            <str>
  acknowledged_at:       <ISO8601 UTC>
  response_deadline:    <ISO8601 UTC>  # submitted_at + 15 days (or Art. 18 §3 extended)
```

Acknowledgement does NOT imply the request will be granted — it is proof of
receipt and deadline. The customer delivers the substantive response via its own
channel.

---

## 3. Response Timeline Binding

### 3.1 Default Timeline

LGPD Art. 19 default: **15 calendar days** from intake acknowledgement.

OBEXGATE records `response_deadline` on intake. The deadline is customer-computed
from the `acknowledged_at` timestamp. OBEXGATE does NOT enforce the deadline
— it only proves when the deadline was set and when the evidence pack was
assembled for response.

### 3.2 Extended Timeline (Art. 19 §3)

Art. 19 §3 permits extension by an additional 15 days where justified
complexity requires it. The customer declares the extension via:

```
event_type:  "article18_timeline_extension_declared"
payload:
  request_id:           <str>
  original_deadline:     <ISO8601 UTC>
  extended_deadline:     <ISO8601 UTC>
  extension_basis:      str           # "justified_complexity" | "regulatory_required"
  declared_by:          str           # customer role declaring extension
  declared_at:           <ISO8601 UTC>
```

### 3.3 Response Delivery Record

When the customer delivers the response to the data subject, it registers the
delivery with OBEXGATE for audit completeness:

```
event_type:  "article18_response_delivered"
payload:
  request_id:           <str>
  delivery_channel:      str           # "email" | "portal" | "written" | "certified_mail"
  delivered_at:          <ISO8601 UTC>
  delivered_by:          str           # customer role
  data_subject_acknowledged: bool    # whether data subject confirmed receipt
```

---

## 4. Evidence Pack Assembly

### 4.1 Per-Right Evidence Pack

For each Art-18 request, OBEXGATE assembles a structured evidence pack
(`Article18EvidencePack`) containing:

```
Article18EvidencePack (frozen dataclass)

  pack_id              str
  request_id           str
  right_id             str
  system_id             str
  evidence_items:       tuple[Article18EvidenceItem, ...]
  assembled_at:        str (ISO8601 UTC)
  assembled_by:        str                    # "OBEXGATE" — automated assembly
  integrity_hash:      str                    # SHA256 of pack contents
```

**Evidence items per right:**

| right_id | Evidence Required |
|---|---|
| ART18_CONFIRMATION | System processing record, applicable legal basis |
| ART18_ACCESS | Full data subject record, processing history, source systems |
| ART18_CORRECTION | Original record, correction request, corrected record (post-update) |
| ART18_ANONYMIZATION | Pre-anonymization record, anonymization operation log, anonymized record |
| ART18_PORTABILITY | Structured data export, target provider acknowledgment |
| ART18_SHARED_PARTIES | Disclosure log, third-party recipient list, purpose of disclosure |
| ART18_NO_CONSENT | Consent record, withdrawal evidence |
| ART18_CONSENT_REVOKE | Consent withdrawal record, processing cessation confirmation |
| ART18_OPPOSITION | Opposition filing, basis for opposition, assessment record |

### 4.2 Evidence Item Schema — `Article18EvidenceItem`

```
Article18EvidenceItem (frozen dataclass)

  item_id:          str
  evidence_type:    str                    # "intake", "attestation", "record",
                                          # "correction", "anonymization", "portability",
                                          # "disclosure_log", "consent_record",
                                          # "revocation", "opposition", "delivery_receipt"
  description:      str
  content_ref:      str                    # path or identifier of actual content
  generated_at:     str (ISO8601 UTC)
  validity_start: str
  validity_end:   str
  redacted:       bool                    # True if WQ-UNI-194 redaction applied
```

### 4.3 Redaction at Response Boundary (WQ-UNI-194 Coordination)

Before evidence pack is assembled for delivery, WQ-UNI-194 redaction is applied.
Redacted evidence items are flagged with `redacted: True`. The redaction
operation itself is logged:

```
event_type:  "article18_evidence_redacted"
payload:
  pack_id:            <str>
  item_id:            <str>
  redaction_applied_by: str              # "OBEXGATE-WQ-UNI-194"
  redaction_timestamp: <ISO8601 UTC>
  redaction_basis:    str                # "pii" | "third_party_secret" | "legal_hold"
```

Redaction never removes evidence that must be retained per LGPD Art. 37.
Redaction applies to PII/SENSITIVE fields within evidence items, not the
existence of the evidence item itself.

---

## 5. Cross-Border Response Routing (WQ-UNI-204 Coordination)

### 5.1 Residency Constraint

LGPD Art. 18 responses involving data transfers to countries without
adequacy decisions require additional safeguards. WQ-UNI-204 defines the
residency boundary contract.

When `system_id` maps to a cross-border transfer scope:

```
event_type:  "article18_cross_border_routing_required"
payload:
  request_id:           <str>
  transfer_jurisdiction: str            # destination country/jurisdiction
  adequacy_status:      str            # "adequate" | "equivalent" | "restricted"
  safeguard_applied:   str            # "SCCs" | "BCRs" | "consent" | "legitimate_interest"
  safeguard_ref:       str            # reference to safeguard documentation
```

OBEXGATE does NOT apply the safeguard — it records the customer's declared
safeguard and its reference. The safeguard document itself is part of the
evidence pack.

### 5.2 Prohibited Transfer Response

If the destination jurisdiction is flagged as prohibited under LGPD
cross-border transfer rules:

```
event_type:  "article18_transfer_prohibited"
payload:
  request_id:           <str>
  jurisdiction:          str
  prohibition_basis:    str
  alternative_delivery: str            # "on_premises" | "encrypted_physical_media"
```

---

## 6. Consequence Ownership (WQ-UNI-176)

Each Art-18 request and response is owned per WQ-UNI-176:

| Role | Responsibility |
|---|---|
| `DataProtectionOfficer` | Custodian of evidence pack; signs off on response |
| `LegalComplianceLead` | Assesses opposition and revocation requests |
| `DataGovernanceLead` | Approves anonymization and deletion operations |
| `AuthorityReviewBoard` | Escalation point for contested responses |

`consequence_owner`, `accountable_role`, and `ownership_basis` are stamped
on every `Article18EvidencePack` at assembly time.

---

## 7. Cross-References

| Ticket / Contract | Relationship |
|---|---|
| WQ-UNI-176 (`consequence_ownership_contract.md`) | Every evidence pack carries WQ-UNI-176 ownership stamps |
| WQ-UNI-191 (`immovable_external_input_validation.md`) | Deletion requests → anonymization or blocking; original record preserved |
| WQ-UNI-194 (PII discipline) | Redaction applied at evidence pack assembly before delivery |
| WQ-UNI-204 (residency) | Cross-border transfer scope declared at intake; routing constraint applied |
| WQ-BRA-001 (`brazil/schema.py`) | Brazil risk taxonomy applies if the AI system is subject to PL-2338/2023 |
| WQ-BRA-004 (`brazil/anpd_package_schema.py`) | Art-18 evidence pack feeds the ANPD compliance evidence package |
| WQ-UNI-128 (`prism/schema.py`) | PRISM domain evaluation record may serve as evidence item for ART18_OPPOSITION |

---

## 8. Hard Lines Summary

| Hard Line | What OBEXGATE Does |
|---|---|
| Never authenticate a data subject | Customer attests identity at intake; OBEXGATE records the attestation |
| Never physically deliver a response | OBEXGATE assembles evidence pack and audit trail; customer delivers |
| Never delete data | Anonymization or blocking per WQ-UNI-191 preserves audit record |
| Never retain data beyond residency scope | WQ-UNI-204 constraints applied at evidence assembly |
| Never skip audit trail | Every event logged to ImmutableEventLog with trace_id binding |
| Never suppress timeline | `response_deadline` stamped at intake; extension declared explicitly |

---

## 9. Engineering Handoff Packet

```yaml
signal: implementation
ticket_ref: WQ-UNI-212-ENG
primary_owner: Engineering
supporting_roles:
  - QA Tester
  - Runtime Truth Keeper
feature_lock_status: exempt (LGPD compliance — regulatory obligation)

task_goal: >
  Implement the LGPD Art-18 workflow intake module in
  runtime/compliance/lgpd/article_18_workflow.py.
  Implement Article18IntakeRequest, Article18EvidencePack,
  Article18EvidenceItem, and the evidence assembly engine.
  Do NOT build a delivery mechanism — only intake, evidence assembly,
  ImmutableEventLog emission, and response boundary audit.

inputs:
  - context/governance/lgpd_article_18_rights_workflow_contract.md (this spec)
  - context/governance/consequence_ownership_contract.md (WQ-UNI-176)
  - context/governance/immovable_external_input_validation.md (WQ-UNI-191)
  - context/governance/audit_completeness_invariant.md
  - runtime/compliance/brazil/schema.py (BrazilClassificationResult)
  - runtime/prism/schema.py (PRISMDecisionPackage — evidence for opposition)

files_to_create:
  - runtime/compliance/lgpd/__init__.py
  - runtime/compliance/lgpd/article_18_workflow.py
      contents:
        - RIGHT_ID enum (9 values per §1)
        - Article18IntakeRequest (frozen dataclass, per §2.1)
        - Article18EvidenceItem (frozen dataclass, per §4.2)
        - Article18EvidencePack (frozen dataclass, per §4.1)
        - IntakeValidationError (ValueError subclass)
        - EvidenceAssemblyError (ValueError subclass)
        - assemble_evidence_pack(request_id, right_id, system_id, ...) -> Article18EvidencePack
        - record_intake_acknowledgement(request, event_log) -> None  # emits article18_intake_received
        - record_response_delivery(request_id, channel, event_log) -> None  # emits article18_response_delivered

files_NOT_to_modify:
  - runtime/compliance/brazil/schema.py (WQ-BRA-001 — closed taxonomy)
  - runtime/prism/schema.py (WQ-UNI-128 — PRISM schema; add additive types only if needed)
  - runtime/state/immutable_event_log.py (additive EventType extension only)

constraints_hard:
  - MUST NOT implement a delivery mechanism — evidence assembly only
  - MUST NOT authenticate data subjects — customer attests at intake
  - MUST NOT store full PII in evidence pack — WQ-UNI-194 redaction applied
  - MUST NOT allow deletion — anonymization or blocking only per WQ-UNI-191
  - MUST emit all events to ImmutableEventLog with trace_id
  - MUST stamp consequence ownership per WQ-UNI-176 on every evidence pack
  - MUST apply WQ-UNI-204 cross-border routing constraints

handoff_to: QA Tester (per lifecycle: Engineering → QA → Runtime Truth Keeper → Product Steward)
```
