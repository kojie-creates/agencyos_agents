# Session Summary — 2026-05-02

_authority: operational_

---

## One Number

**Architecture fully spec'd for EU AI Act Domains 11-17 integration. 15 tickets designed. 6-stage Niti Logic workflow mapped. 3 confirmed bugs found. 1 missing layer identified (NormalizedEVFRecord). Gated on 2026-05-03 Amelia session.**

---

## What Happened

### Amelia Ticket Submissions (2 tickets created)
- **WQ-UNI-484** — Schema contract + parser spec for EU AI Act domains 11-17 (schema_euaia_addendum_v1.json)
- **WQ-UNI-485** — DOCX SDT tag mapping for integrating domains 11-17 into EVF_Intake_Instrument_v3_integrated.docx

### Architecture Review (D1-D5 decisions)
- **D1 (Schema dynamism):** Static per-edition schema. NormalizedEVFRecord absorbs all fields. Engines consume normalized records, not raw dicts.
- **D2 (Wire shape):** Typed `NormalizedEVFRecord` between flattener and engines. Engine contract enforced via `EVFDiagnosticEngineProtocol` + mypy.
- **D3 (Normalization layer):** Confirmed gap exists. InnerLight builds 6 files (schema, normalizer, source_map, warnings, system_identity, versioning).
- **D4 (Diagnostic summary):** Extend existing summary, not separate. Extended `DiagnosticSummaryRow` with per-system + org-wide sections.
- **D5 (Composite indicators):** Deferred. Build raw data plumbing first.

### Confirmed Bugs Found
1. `evf/rest_api.py` line 89 — docstring says "Defaults to all 6 domains" but there are 10
2. `orchestrator/jurisdiction_registry.py` — missing 7 article registrations (Art 4, 10, 11, 12, 13, 15, 26)
3. `orchestrator/decision_context.py` PRECEDENCE_RANK — missing ranks for 7 new articles

### 6-Stage Niti Logic Workflow (Amelia's delivery model)
| Stage | Owner | Detail |
|-------|-------|--------|
| T1: Sales | Niti + Kojie | 3 pricing tiers (TBC), demo scoping |
| T2: EVF Intake | Niti | DOCX → schema → NormalizedEVFRecord |
| T3: Tech Assessment | Niti | Deeper dive, triggered after intake |
| T4: Systems (OBEXGATE) | Kojie | Shadow AI discovery, enforcement wiring |
| T5: Implementation | Niti | Practitioner support, remediation plans |
| T6: Training | Niti | Handover to client |

### Key Architecture Decisions
- NormalizedEVFRecord added as Layer 2 between raw EVFSubmission.data and engines
- DOCX is internal practitioner tool only — never client-facing
- Signed artifacts delivered via email (chain of custody), not website
- PRISM (Problem > Rules > Inputs > Strategy > Move) is actual client-facing deliverable
- Shadow AI merge logic not spec'd yet — pure design question for 05-03
- sys_count NOT carried in session model — engines read from field_values
- Composite key does NOT include sys_count — uniqueness model unchanged
- **sys_count guard clause** — engine must treat per-system fields as optional until sys_count present, then apply conditional requirement. If partner submits domain 11 fields before sys_count, engine handles gracefully. Small guard clause in T4, not a design change (Kojie, 2026-05-02).

### Amelia's Pending Questions (Answered)
1. **sys_count session state** — Not carried. `EVFIntakeSession` has fixed domain tuple, no two-phase schema.
2. **Composite key uniqueness** — Unchanged. Key = (session_reference, assessment_type, date_of_intake).
3. **Shadow AI merge** — Not spec'd. Design question for 05-03.

### Amelia's Deliverables Received
- Full schema JSON (NormalizedEVFRecord + AISystemAssessment + ArticleAssessment + EvidenceBinding + SourceMapEntry)
- 6-stage workflow YAML (pricing TBC)
- PRISM stubs for Domains 11-17

---

## Ticket Inventory

| ID | Title | Status |
|----|-------|--------|
| WQ-UNI-484 | Schema contract + parser spec for EU AI Act domains 11-17 | Architect (paused) |
| WQ-UNI-485 | DOCX SDT tag mapping for domains 11-17 into v3 instrument | Architect (paused) |
| WQ-UNI-487 | Amelia session — pricing, workflow triggers, FRIA ownership, T1-T15 prioritization | Product Steward (open) |

---

## What Remains

**WQ-UNI-487 — 2026-05-03 with Amelia:**
- Price T1/T2/T3 tiers
- Stage 3 trigger (auto vs opt-in)
- FRIA ownership (Niti Logic or legal partner)
- Vendor contract amendment process
- Referral partner commissions
- Shadow AI merge logic spec
- T1-T15 priority ordering
- ArticleAssessment dataclass sign-off

**Post-session:**
- Write 15 tickets (T1-T15) covering domain_meta through PRISM stubs
- Fix 3 confirmed bugs
- Route WQ-UNI-484 (schema) and WQ-UNI-485 (DOCX) through Engineering
