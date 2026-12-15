# UK SMCR — Senior Manager Designation per Governed System (Individual Accountability Metadata)

**Status:** Canonical design record
**wq_id:** WQ-UNI-3041
**Phase:** architect_design
**Signal:** structural_design
**Contract Version:** 1.0.0
**Created:** 2026-04-27
**Next:** Product Steward (Feasible Structural Design Escalation Rule)

---

## Preamble

UK SMCR (Senior Managers and Certification Regime) requires named natural persons in Senior Management Functions (SMF) with documented prescribed responsibilities, personally accountable to FCA/PRA. EU AI Act Article 14 provides role-based oversight but not individual liability — SMCR gap is not closed by deployed EU articles.

This design defines a **configuration-layer metadata surface** recording SMF designation per governed system. It is additive to the existing UK compliance layer (`runtime/compliance/uk/`). No new enforcement engine is created; OBEXGATE audit log already IS the evidential basis.

**Constraints:**
- No new enforcement engine — OBEXGATE audit log already IS the evidential basis
- P3 roadmap, promote-on-trigger on first UK FS customer
- Must NOT double-implement EU AI Act article monitoring (already covered by Art 9/13/14/17)
- Configuration-layer metadata only, not runtime engine change
- Customer supplies SMF holder identity per governed system

---

## Section A — Architectural Placement

### A.1 Decision: New `smcr/` sub-package within UK compliance module

SMCR metadata lives in a new `runtime/compliance/uk/smcr/` sub-package, parallel to the existing `runtime/compliance/uk/duaa/` sub-package. Rationale:

| Candidate | Disposition | Rationale |
|---|---|---|
| New top-level module `runtime/compliance/smcr/` | Rejected | SMCR is UK-specific and operationally couples with FCA/PRA modules. Keeping it inside `uk/` preserves the UK jurisdiction boundary. |
| Extension of existing `runtime/compliance/uk/fca_module.py` | Rejected | SMCR is a distinct regulatory regime (not FCA guidance). FCA module handles FG21/1 AI/ML guidance and Consumer Duty. SMCR is statutory instrument under FSMA 2000. |
| Extension of existing `runtime/compliance/uk/schema.py` | Partially accepted | New schema types are added to a new `smcr/schema.py`, but `UKRegulatoryFramework` enum is extended in the existing `schema.py` to keep the framework enum unified. |
| New schema separate from any UK package | Rejected | SMCR is UK-only. Keeping it outside the UK boundary would misrepresent jurisdiction. |

### A.2 Filesystem Layout

```
runtime/compliance/uk/
  __init__.py
  schema.py                          # + UK_SMCR enum value added
  uk_regulatory_surface.py           # + SMCR metadata in query result
  smcr/
    __init__.py
    schema.py                        # SMFDesignationRecord, SMFAttestationRecord
    engine.py                        # designation CRUD, attestation, compliance check
    control_violation.py             # SMCR-specific violations (WQ-UNI-430 pattern)
    tests/
      __init__.py
      test_smcr_engine.py
      test_smcr_schema.py
```

### A.3 Tenant Isolation

SMCR metadata is per-tenant (customer data: SMF holder names, FRNs, designation dates). Follows the tenant isolation pattern in `runtime/compliance/tenant_surface_registry.py`:

- `smcr_designations`: tenant-scoped surface, isolation `strict`
- `smcr_attestations`: tenant-scoped surface, isolation `strict`

---

## Section B — SMCR Schema

### B.1 UKRegulatoryFramework Enum Extension

Add `UK_SMCR = "UK_SMCR"` to `runtime/compliance/uk/schema.py::UKRegulatoryFramework`. This surfaces SMCR as a first-class regulatory framework alongside FCA/PRA/UK_GDPR/UK_AISI/UK_DUAA.

### B.2 SMFDesignationRecord

```python
@dataclass(frozen=True)
class SMFDesignationRecord:
    """
    SMCR Senior Management Function (SMF) designation for a governed system.

    Maps to FCA SMF codes (SMF1-SMF28+), SYSC 4.7 prescribed responsibilities,
    and PRA SS28/15 designation requirements.

    The system_id binds this designation to a governed system within OBEXGATE.
    Multiple designations may exist for the same system (different SMF functions)
    and over time (handover chain via effective_to).

    Fields:
        designation_id:               UUIDv4 — stable unique identifier
        system_id:                    Governed system identifier
        smf_holder_name:              Named natural person holding the SMF
        fca_reference_number:         FCA Firm Reference Number (FRN)
        smf_function_code:            SMF code e.g. "SMF24", "SMF7"
        prescribed_responsibility_refs: SYSC 4.7 / SS28/15 prescribed responsibility
                                      references allocated to this system
        designation_scope:            "UK" (extensible for future jurisdictions)
        effective_from:               ISO8601 UTC — start of designation
        effective_to:                 ISO8601 UTC or None — end of designation;
                                      None = current designation
        statement_of_responsibilities_ref: Optional reference to SoR document
        designated_by:                Role/organisation that made the designation
        attested_at:                  ISO8601 UTC or None — last attestation timestamp
        attestation_event_id:         ImmutableEventLog event ID or None
        created_at:                   ISO8601 UTC — record creation timestamp
    """
    designation_id: str
    system_id: str
    smf_holder_name: str
    fca_reference_number: str
    smf_function_code: str
    prescribed_responsibility_refs: tuple[str, ...]
    designation_scope: str
    effective_from: str
    effective_to: str | None
    statement_of_responsibilities_ref: str | None
    designated_by: str
    attested_at: str | None
    attestation_event_id: str | None
    created_at: str
```

Validation rules (`__post_init__`):
- `smf_function_code` must match pattern `SMF\d+` (SMF1-SMF28+ including subcodes)
- `effective_from` must be parseable ISO8601
- `effective_to` must be > `effective_from` when present
- At least one `prescribed_responsibility_ref` required (SMCR always allocates at least one)
- `designation_scope` must be "UK" initially (extensible)

### B.3 SMFAttestationRecord

```python
@dataclass(frozen=True)
class SMFAttestationRecord:
    """
    Tamper-evident SMF attestation event — the SMF holder's affirmation of
    prescribed responsibilities, recorded in OBEXGATE audit log.

    Maps to Witness tetrad:
      Deed:      SMF holder accepts prescribed responsibilities
      Witness:   ImmutableEventLog records the attestation event
      Testimony: This record (event payload in the log)
      Arbiter:   FCA/PRA review or OBEXGATE audit trail examination

    Fields:
        attestation_id:       UUIDv4 — stable unique identifier
        designation_id:       References SMFDesignationRecord.designation_id
        attested_by:          SMF holder name (matches SMFDesignationRecord.smf_holder_name)
        smf_function_code:    SMF code at attestation time
        affirmation:          "confirmed" | "qualified" | "disputed"
        qualification_notes:  Free text when affirmation is not "confirmed"
        attested_at:          ISO8601 UTC — when the SMF holder attested
        git_commit_sha:       HEAD sha at attestation time (W2 freshness discipline)
        event_log_id:         ImmutableEventLog event ID for cross-reference
    """
    attestation_id: str
    designation_id: str
    attested_by: str
    smf_function_code: str
    affirmation: str
    qualification_notes: str | None
    attested_at: str
    git_commit_sha: str
    event_log_id: str
```

Validation rules:
- `affirmation` must be one of `{"confirmed", "qualified", "disputed"}`
- `qualification_notes` required when `affirmation != "confirmed"`
- `git_commit_sha` must be valid 40-char hex or 7-char hex

### B.4 SMCR Failure Types

Add to `UK_REGULATORY_FAILURE_TYPES` tuple in `runtime/compliance/uk/schema.py`:

```python
"UK_SMCR_DESIGNATION_MISSING",       # Governed system has no SMF designation
"UK_SMCR_ATTESTATION_MISSING",       # Designation exists but SMF holder has not attested
"UK_SMCR_ATTESTATION_EXPIRED",       # Attestation older than review period
"UK_SMCR_HANDOVER_GAP",              # Gap between effective_to and next designation
"UK_SMCR_PRESCRIBED_RESPONSIBILITY_GAP",  # Required PR not allocated to any SMF
```

### B.5 UKRegulatorySurfaceQueryResult Extension

Add to the existing dataclass:

```python
smcr_designations: tuple[SMFDesignationRecord, ...]   # current + historical
smcr_latest_attestation: SMFAttestationRecord | None
```

---

## Section C — Witness Integration

### C.1 Tetrad Mapping

| Primitive | SMCR Expression | Implementation |
|---|---|---|
| **Deed** | SMF holder accepts prescribed responsibilities | `smcr/engine.py::record_attestation()` |
| **Witness** | Attestation recorded in ImmutableEventLog | Event type `uk_smcr_smf_attestation_recorded` emitted via `ImmutableEventLog.append_event()` |
| **Testimony** | The attestation payload plus supporting designation metadata | `SMFAttestationRecord` serialized to event payload |
| **Arbiter** | FCA/PRA regulatory review, or OBEXGATE audit snapshot verification | Ed25519-signed audit snapshots (WQ-239); regulator accesses via export bundle |

### C.2 Event Types

Two new ImmutableEventLog event types:

1. **`uk_smcr_smf_designation_recorded`** — emitted when a new SMF designation is created or updated. Payload:
   - `designation_id`, `system_id`, `smf_holder_name`, `smf_function_code`
   - `effective_from`, `effective_to`
   - `prescribed_responsibility_refs` (abbreviated)

2. **`uk_smcr_smf_attestation_recorded`** — emitted when the SMF holder attests. Payload:
   - `attestation_id`, `designation_id`, `attested_by`, `smf_function_code`
   - `affirmation`, `qualification_notes`
   - `git_commit_sha`

### C.3 AuditedWriter Pattern

The SMCR engine's attestation writer extends `AuditedWriter` (from `runtime/compliance/audit_markers.py`), following the same pattern as `ControlViolationWriter`:

```python
class SMFAttestationWriter(AuditedWriter):
    REQUIRED_EVENT_TYPE = "uk_smcr_smf_attestation_recorded"
    # Writes attestation events to ImmutableEventLog
```

This ensures:
- The writer is registered in the must-log surface registry
- CI discovers it via `discover_marked_surfaces()`
- Audit completeness invariant is satisfied

### C.4 Attestation Chain Design

The attestation chain provides tamper-evident handover audit trail:

```
Designation A (SMF24, Alice, 2026-01-01 → None)
  ├── Attestation A1 (Alice, confirmed, 2026-01-15)
  ├── Attestation A2 (Alice, confirmed, 2026-04-15)  ← periodic
  │
  └── Designation B (SMF24, Bob, 2026-06-01 → None)  ← handover
      └── Designation A closed: effective_to = 2026-05-31
          └── Attestation B1 (Bob, confirmed, 2026-06-01)
```

Chain integrity rules:
1. No gap between Designation A.effective_to and Designation B.effective_from (handover gap detection)
2. Each designation must have at least one attestation before effective_from
3. Overlapping designations for the same SMF code on the same system are an anomaly
4. The ImmutableEventLog sequence (trace_id, turn_number, sequence) provides ordering proof

---

## Section D — PRISM Report Surface

### D.1 UK Regulatory Surface Integration

The SMCR module exposes itself through the existing UK regulatory query surface:

```python
def query_uk_regulatory_surface(..., has_smcr_applicable_system: bool = False) -> UKRegulatorySurfaceQueryResult:
    # When has_smcr_applicable_system is True:
    #   - UK_SMCR added to applicable_frameworks
    #   - SMCR designations and latest attestation populated
```

### D.2 PRISM Domain Mapping

SMCR compliance evaluates to the **LEGAL** PRISM domain (individual accountability under FSMA 2000). The mapping:

| SMCR Criterion | PRISM Domain | PRISM Finding |
|---|---|---|
| SMF designation exists for governed system | LEGAL | Present/Missing/Expired |
| SMF holder has current attestation | LEGAL | Present/Overdue/Missing |
| Prescribed responsibilities allocated | LEGAL | Complete/Partial/Gap |
| Handover chain continuous | GOVERNANCE | Continuous/Gap detected |

### D.3 Report Card Surfacing

The PRISM report framework list (defined in `evf_prism_pipeline_contract.md` §D.2) gains:

| Framework | PRISM Domains |
|---|---|
| UK SMCR | LEGAL, GOVERNANCE |

When UK SMCR is in scope, the PRISM `DomainEvaluationRecord` for LEGAL includes SMCR-specific findings.

---

## Section E — Compliance Detection

### E.1 ControlViolationWriter Integration

Following the WQ-UNI-430 pattern (already used by FCA, PRA, GDPR modules):

```python
# Control ID assignment (UCL convention)
UCL_SMCR_DESIGNATION_MISSING = "UCL-SMCR-001"
UCL_SMCR_ATTESTATION_MISSING = "UCL-SMCR-002"
UCL_SMCR_ATTESTATION_EXPIRED = "UCL-SMCR-003"
```

Violations are emitted via `ControlViolationWriter` when compliance checks detect gaps.

### E.2 Compliance Check Function

```python
def evaluate_smcr_compliance(system_id: str) -> SMCRComplianceResult:
    """
    Evaluate SMCR compliance posture for a governed system.

    Checks:
    1. At least one active SMFDesignationRecord (effective_to is None)
    2. All active designations have a current attestation (< 12 months old)
    3. No gaps in SMF handover chain for same function code
    4. All prescribed responsibilities allocated

    Returns SMCRComplianceResult with pass/fail per criterion.
    Emits ControlViolationRecord for each failing criterion.
    """
```

---

## Section F — Promote-on-Trigger Criteria

### F.1 Trigger Conditions

This design is P3 roadmap. Promote to active development when EITHER:

1. **First UK financial services customer deployment** — Any governed system deployed for a UK-regulated entity triggers SMCR applicability
2. **Amelie (Niti Logic) explicit request** — If EVF field mapping identifies SMCR as a required coverage area for an assessment

### F.2 No Cross-Dependency with Sibling Tickets

| Ticket | Relationship | Ruling |
|---|---|---|
| WQ-UNI-3042 (FCA/PRA-shaped reporting/REP returns) | Independent | SMCR metadata is input to reporting, not dependent on it |
| WQ-UNI-3043 (SMCR conduct rules attestation surface) | Independent | Conduct rules are a separate SMCR pillar (certification regime); this ticket covers SMF designation only |
| WQ-UNI-3044 (UK GDPR Art 22 ADM) | Independent | Different regulatory instrument; no schema coupling |

Per Feasible Structural Design Escalation Rule (sibling pattern from `feedback_sibling_ticket_ps_architect_pattern.md`): each sibling routes independently through the escalation rule. No cross-dependency.

---

## Section G — Implementation Constraints for Engineering

When this design is promoted to active development, Engineering must follow:

1. **Additive only** — No existing UK module (FCA, PRA, UK GDPR, AISI, DUAA) may be modified except:
   - `runtime/compliance/uk/schema.py` — add `UK_SMCR` enum value and failure types
   - `runtime/compliance/uk/uk_regulatory_surface.py` — extend query result schema

2. **No runtime engine changes** — SMCR is configuration-layer metadata. No changes to:
   - `runtime/compliance/invariant/`
   - `runtime/compliance/posture_engine.py`
   - `runtime/compliance/enforcement_gate.py`

3. **Witness fidelity** — Every attestation must produce an ImmutableEventLog event. The Writer must extend `AuditedWriter`.

4. **Tenant isolation** — All SMCR records are tenant-scoped (customer PII). Must enforce `org_id` filtering.

5. **Event type registration** — New event types `uk_smcr_smf_designation_recorded` and `uk_smcr_smf_attestation_recorded` must be registered in the EventType enum.

6. **Coverage** — 100% coverage per project policy. Waivers only for unreachable branches (e.g. `if not _CONTROL_VIOLATION_AVAILABLE:` guards per existing pattern).

7. **PRISM integration deferred** — SMCR data populates the UK regulatory surface but PRISM domain evaluation for SMCR is a downstream concern (post-promotion). The schema is designed for future mapping to the LEGAL domain.

---

## Section H — Supabase Persistence Model (Future, Post-Promotion)

When promoted, Engineering introduces two new tables (pattern follows `evf_prism_pipeline_contract.md` Section E):

```sql
create table if not exists smcr_designations (
  designation_id          text primary key,
  system_id              text not null,
  org_id                 text not null,
  smf_holder_name        text not null,
  fca_reference_number   text not null,
  smf_function_code      text not null,
  prescribed_responsibility_refs text[] not null,
  designation_scope      text not null default 'UK',
  effective_from         timestamptz not null,
  effective_to           timestamptz,
  statement_of_responsibilities_ref text,
  designated_by          text not null,
  attested_at            timestamptz,
  attestation_event_id   text,
  created_at             timestamptz default now()
);
create index if not exists smcr_designations_system_idx on smcr_designations (system_id);
create index if not exists smcr_designations_org_idx on smcr_designations (org_id);

create table if not exists smcr_attestations (
  attestation_id        text primary key,
  designation_id        text not null references smcr_designations(designation_id),
  attested_by           text not null,
  smf_function_code     text not null,
  affirmation           text not null,
  qualification_notes   text,
  attested_at           timestamptz not null,
  git_commit_sha        text not null,
  event_log_id          text not null,
  created_at            timestamptz default now()
);
create index if not exists smcr_attestations_desig_idx on smcr_attestations (designation_id);
```

**Note:** This SQL is informational for the structural design. Implementation happens only after the promote-on-trigger condition is met and a new execution item is created per the Feasible Structural Design Escalation Rule.

---

## Section I — Open Questions

| Item | Description | Required Resolution Before Engineering |
|---|---|---|
| OQ-1: SMF code enumeration | Should valid SMF codes be a closed enum or open string matching `SMF\d+`? Closed enum prevents typos but requires maintenance on FCA rule changes. Recommend open string with pattern validation. | Architect to confirm before engineering |
| OQ-2: Attestation period | SMCR does not specify a fixed attestation period. FCA Handbook suggests annual review. Should the system enforce 12-month re-attestation? | Product Steward decides |
| OQ-3: Storage for promoted state | Pre-promotion: in-memory dict (following existing FCA/PRA pattern) or file-based JSON? Post-promotion: Supabase tables per §H. | Engineering decides pre-promotion storage based on scope |

---

## Attestation

```
wq_id: WQ-UNI-3041
phase: architect_design
signal: structural_design
verdict: feasible
bounded_recommendation: true
design_contract_path: context/governance/WQ-UNI-3041_smcr_design_contract.md
sections_completed: [
  architectural_placement, schema_design, witness_integration,
  prism_surface, compliance_detection, promote_trigger_criteria,
  sibling_independence, implementation_constraints
]
next_action: route_via_feasible_structural_design_escalation_rule
```
