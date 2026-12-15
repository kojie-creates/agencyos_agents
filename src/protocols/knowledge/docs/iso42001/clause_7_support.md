# ISO 42001 Clause 7 -- Support

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3528
Status: DOCUMENTED (not certified)

## 7.1 Resources

### Resource Determination Process

AIMS resources are managed through the ResourcesEngine
(`runtime/compliance/iso_42001/resources.py`). The organization determines and
provides resources needed for AIMS establishment, implementation, maintenance,
and continual improvement.

### Resource Categories

| Category | Current Allocation | Provider | Adequacy |
|----------|-------------------|----------|----------|
| Personnel | Product Steward, Architect, Engineering, QA Tester, Truth Keeper, Distribution Packager (6 lifecycle roles) | Internal | Adequate |
| Infrastructure | Supabase (work queue, handoffs), Fly.io (runtime), Vercel (dashboard) | External (SaaS) | Adequate |
| Tooling | Ticketing client, validation gates, lifecycle commit tool, git worktrees | Internal | Adequate |
| Financial | 5-tier USD pricing, Stripe billing, InDA commercial engagement | Internal + Customer | Adequate for MVP |
| External | Niti Logic (EVF + PRISM IP partnership) | Partner | Adequate |

### Resource Adequacy Review

Resources are reviewed at planned intervals (90-day default) via
`check_adequacy()`. Insufficient resources are flagged via
`list_under_resourced()` and escalated to management.

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Resources engine | `runtime/compliance/iso_42001/resources.py` | DOCUMENTED |
| Resource register | `runtime/compliance/iso_42001/resources.py` (ResourcesStore) | DOCUMENTED |
| Allocation tracking | `runtime/compliance/iso_42001/resources.py` (ResourceAllocation) | DOCUMENTED |

## 7.2 Competence

**Status: IMPLEMENTED.**

Personnel competence is managed through the PersonnelCompetenceEngine
(`runtime/compliance/iso_42001/personnel_competence.py`). Covers:

- Competence criteria defined for each AIMS role (PersonnelRole)
- Competence evidence records with UCL control traceability (CompetenceRecord)
- Competence gap identification and remediation (get_competence_gaps)
- Role-based competence verification (is_personnel_competent_for_role)

Evidence path: `runtime/compliance/iso_42001/personnel_competence.py`
Status: IMPLEMENTED -- runtime-wired with passing tests.
Not modified in this ticket -- Clause 7.2 coverage is complete from prior work.

## 7.3 Awareness

**Status: IMPLEMENTED.**

Personnel awareness is managed through the PersonnelCompetenceEngine
(`runtime/compliance/iso_42001/personnel_competence.py`). Covers:

- Awareness training programs with defined curriculum (AwarenessProgram)
- Training completion tracking with expiry and renewal (AwarenessTraining)
- Role-based awareness requirements (required_for_roles)
- Assessment-verified completion (score, status tracking)

Evidence path: `runtime/compliance/iso_42001/personnel_competence.py`
Status: IMPLEMENTED -- runtime-wired with passing tests.
Not modified in this ticket -- Clause 7.3 coverage is complete from prior work.

## 7.4 Communication

### AIMS Communication Process

Internal and external communications relevant to the AIMS are managed through
the CommunicationEngine (`runtime/compliance/iso_42001/communication.py`).
Each communication specifies:

- **What:** Content and purpose of the communication
- **When:** Trigger (scheduled, event-driven, ad_hoc) and frequency
- **With whom:** Target audience (internal roles, external stakeholders, regulators)
- **How:** Channel (dashboard, report, email, meeting, API)

### Communication Types

| Type | Trigger | Audience | Channel | Owner |
|------|---------|----------|---------|-------|
| Internal reporting | Scheduled (weekly) | Product Steward, Architect | Dashboard | Engineering |
| External stakeholder | Event-driven | Customers, partners | Report, meeting | Product Steward |
| Incident | Event-driven | Internal + affected parties | Email, dashboard | Engineering |
| Policy update | Event-driven | All AIMS personnel | Email, dashboard | Product Steward |
| Audit response | Ad hoc (audit triggered) | Auditors, regulators | Report | Truth Keeper |

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Communication engine | `runtime/compliance/iso_42001/communication.py` | DOCUMENTED |
| Communication type registry | `runtime/compliance/iso_42001/communication.py` (CommunicationType enum) | DOCUMENTED |
| Delivery tracking | `record_delivery()`, `acknowledge()` methods | DOCUMENTED |

## 7.5 Documented Information

### Document Control Procedure

AIMS documented information is managed through the DocumentInfoEngine
(`runtime/compliance/iso_42001/documented_info.py`). Controls cover:

- **Creation:** Documents created with type, format, version, owner, and clause reference
- **Review and approval:** Documents approved by designated authority with review timestamps
- **Distribution and access:** File paths tracked; format declared for accessibility
- **Retention and disposal:** Retention periods enforced; `retained_until` calculated
- **Version control:** Version string on all documents; superseded status for obsolete versions
- **Change control:** Status lifecycle: draft -> review -> approved -> archived -> superseded

### Document Types

| Type | Retention (days) | Review Cycle | Example |
|------|-----------------|--------------|---------|
| policy | 1095 (3 years) | Annual | AI policy (Clause 5.2) |
| procedure | 1095 (3 years) | Annual | Change planning process (Clause 6.3) |
| record | 2555 (7 years) | N/A (immutable) | Competence records |
| evidence | 2555 (7 years) | N/A (immutable) | Witness deeds, test results |
| register | 1095 (3 years) | Annual | Requirement matrix |
| form | 730 (2 years) | Biennial | EVF intake form |

### Current AIMS Documented Information

| Document | Type | Clause | Format | Status |
|----------|------|--------|--------|--------|
| Clause 4 -- Context of Organization | policy | 4.1-4.4 | markdown | approved |
| Clause 5 -- Leadership and Policy | policy | 5.1-5.3 | markdown | approved |
| Clause 6 -- Planning | policy | 6.1-6.3, 8.4 | markdown | draft |
| Clause 7 -- Support | policy | 7.1-7.5 | markdown | draft |
| Requirement matrix | register | All | python | approved |
| Risk assessment engine | procedure | 6.1 | python | implemented |
| Personnel competence engine | procedure | 7.2-7.3 | python | implemented |

### Evidence

| Artifact | Path | Status |
|----------|------|--------|
| Documented information engine | `runtime/compliance/iso_42001/documented_info.py` | DOCUMENTED |
| Document control lifecycle | `runtime/compliance/iso_42001/documented_info.py` (DocumentStatus enum) | DOCUMENTED |
| Retention enforcement | `retained_until`, `list_due_for_review()` | DOCUMENTED |

## Clause 7 Summary

| Sub-clause | Title | Coverage Status |
|-----------|-------|----------------|
| 7.1 | Resources | DOCUMENTED |
| 7.2 | Competence | IMPLEMENTED |
| 7.3 | Awareness | IMPLEMENTED |
| 7.4 | Communication | DOCUMENTED |
| 7.5 | Documented information | DOCUMENTED |

**Overall Clause 7 status: DOCUMENTED (not certified).** 7.2 and 7.3 are
runtime-wired and IMPLEMENTED. 7.1, 7.4, and 7.5 have documented engines
with verifiable artifact paths.
