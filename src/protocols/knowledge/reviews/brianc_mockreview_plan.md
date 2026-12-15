# Brian Couzens Review: OBEXGATE Governance Gaps -- Structural Plan

## Status

- **Author:** Architect
- **Signal:** structural_design
- **Source:** MOCK-BR-UMBRELLA and sub-tickets MOCK-BR-001 through MOCK-BR-008, plus MOCK-BR-RECOMMENDATIONS
- **Review document:** `knowledge/reviews/brianc_mockreview.md`
- **Ticket stage:** All nine tickets currently at `product_steward` (status `open`)

---

## 1. Structural Analysis -- Root Cause Clusters

Eight gaps do not form eight independent work streams. They collapse into three structural clusters sharing root causes:

### Cluster A: Foundational Inventory and Evidence (MOCK-BR-001, MOCK-BR-002)

**Root cause:** OBEXGATE has 88 compliance engines and runtime enforcement, but no unified inventory of what controls exist and no mechanism to package evidence of their operation for external consumption. The enforcement engine produces logs; it does not produce audit-ready artifacts or attestation bundles.

- **001 (CBOM)** -- there is no AI Control Bill of Materials. A `cbom_generator.py` exists but covers only cryptographic surfaces (CycloneDX-CBOM). The AI governance equivalent -- what controls exist, what gaps, what is explicitly excluded -- does not exist.
- **002 (Evidence Packaging)** -- no audit-ready exports. `runtime/evidence/` handles external evidence *ingestion* (WQ-266), not packaging. `evidence_manifest/` (WQ-283) produces per-requirement artifact manifests but only within the EVF compliance engine surface. No board-ready or auditor-ready export bundles exist.

**Dependency:** 001 must precede 002. You cannot package evidence for controls you have not inventoried.

### Cluster B: External Stakeholder Visibility (MOCK-BR-003, MOCK-BR-005, MOCK-BR-006)

**Root cause:** OBEXGATE is an engine-room product designed for CAIOs and engineers. It has no surfaces for board members, vendor assessors, or adopting organizations to understand posture without reading runtime internals.

- **003 (Board Dashboard)** -- `runtime/reporting/executive_summary.py` (WQ-224) produces periodic narrative reports in non-technical language. This is a document generator, not an interactive dashboard. No real-time or near-real-time board-level posture surface exists.
- **005 (Vendor Assessment)** -- `vendor_risk/` (WQ-105) covers SOC 2 CC9.2 vendor risk management. `supply_chain/` (WQ-377) covers NIS2 Art 18 supply chain. Neither assesses an AI model vendor's own governance posture. The gap is AI-model-specific vendor assessment, not general vendor risk.
- **006 (Maturity Model)** -- no progression framework exists. Observer/Enforce binary is a mode switch, not a maturity ladder. Org's cannot locate themselves on a capability curve or understand what readiness criteria apply at the next level.

**Dependencies:** All three depend on Cluster A (dashboard content needs CBOM coverage data; vendor assessment needs evidence packaging for vendor evidence collection; maturity model needs CBOM to define level capabilities). They are independent of each other.

### Cluster C: Continuous Assurance and Operationalization (MOCK-BR-004, MOCK-BR-007, MOCK-BR-008)

**Root cause:** OBEXGATE is a compliance enforcement tool. Brian's critique is that compliance is static while risk moves. The system needs a bridge from rule-pass/fail to continuous assurance, practitioner operating model, and adjacent governance domains.

- **004 (Residual Risk)** -- `risk_mgmt/` (WQ-375) implements NIS2 Art 21 risk management (framework-specific, register-oriented). There is no general-purpose residual risk engine that scores control effectiveness, tracks risk trends across frameworks, or measures the gap between compliance (rules passed) and protection (actually safe).
- **007 (Practitioner Playbook)** -- no governance operating model documentation exists. The agent-based ticket lifecycle is a development workflow, not a CAIO/transformation-lead playbook. No RACI, no incident response flows, no board reporting rhythm, no regulator engagement protocol.
- **008 (Crypto Governance)** -- structurally orthogonal to the other gaps. eIDAS integration exists (`runtime/compliance/eidas/`). PKI/PQC readiness is unaddressed. This is a scope-assessment ticket, not an implementation ticket.

**Dependencies:** 004 feeds 003 (risk trends for dashboard) and 007 (risk measurement procedures in playbook). 007 depends on 002 (evidence packaging) and 003 (board dashboard) for playbook content. 008 is independent.

### Cross-Cluster Dependency Map

```
    001 (CBOM)
       |
       v
    002 (Evidence Packaging)
     /    |    \
    v     v     v
  003    005   006
   |            |
   v            |
  004 <---------+
   |
   v
  007          008 (independent)
```

---

## 2. Boundary Decisions -- What Belongs Where

### OBEXGATE Core (`runtime/`)

The following must live in `runtime/` because they are continuous operational capabilities that enforcement depends on:

| Gap | Module | Rationale |
|-----|--------|-----------|
| 001 CBOM extension | `runtime/compliance/` -- extend existing `control_inventory.py` and `cbom_generator.py` | CBOM must update as engines are added/removed; runtime is the authority on what controls exist |
| 002 Evidence export | `runtime/reporting/` -- new `evidence_packager/` sub-package | Export is the packaging layer of the existing `reporting` module; it wraps `evidence_manifest/` data |
| 004 Risk measurement | `runtime/compliance/` -- new `residual_risk/` sub-package | Must consume `compliance_monitor.py` output and `risk_mgmt/` data; lives alongside existing risk modules |
| 005 Vendor AI assessment | `runtime/compliance/vendor_risk/` -- extend existing module | AI model vendor assessment is an extension of the existing vendor risk surface, not a new module |

### New Product Boundary (`dashboard/`)

Per architectural precedent (`feedback_dashboard_placement.md`): new product UIs live in their own root-level directory, not inside `ui/`.

| Gap | Placement | Rationale |
|-----|-----------|-----------|
| 003 Board Dashboard | `dashboard/` -- new root-level directory | Executive dashboard is a distinct product surface with its own UI, not an extension of the InnerLight prototype in `ui/` |

### Documentation / Playbook (`knowledge/`)

| Gap | Placement | Rationale |
|-----|-----------|-----------|
| 006 Maturity Model | `knowledge/wiki/canonical/` -- new document `maturity_model.md` | A maturity model is a reference framework, not runtime code. It must be versioned and canonical. |
| 007 Practitioner Playbook | `knowledge/wiki/canonical/` -- new document `practitioner_playbook.md` | Playbook is governance operating model documentation, not executable code. Lives in canonical knowledge. |
| 008 Crypto Governance Scoping | `knowledge/reviews/` -- extend `brianc_mockreview.md` with scoping section | This is an assessment ticket that produces a scope decision, not an implementation. |

### Existing Modules That Change

| Module | Change | Reason |
|--------|--------|--------|
| `runtime/compliance/control_inventory.py` | Extend with AI-control fields (framework mapping, gap score, exclusion list) | CBOM needs richer metadata than current ControlEntry provides |
| `runtime/compliance/cbom_generator.py` | Add AI-control CBOM mode (currently crypto-only) | Brian's "CBOM-equivalent" is for AI controls, not crypto |
| `runtime/compliance/evidence_manifest/manifest.py` | Add export serializer (PDF/JSON bundle) | Evidence packaging wraps manifest data |
| `runtime/reporting/executive_summary.py` | Expose data feed for dashboard consumption | Board dashboard needs structured data, not narrative text |
| `runtime/compliance/vendor_risk/schema.py` | Add AI model vendor assessment fields | Current schema is SOC 2 / general vendor risk |
| `runtime/compliance/vendor_risk/engine.py` | Add AI governance assessment engine | Questionnaire+evidence+scoring for AI model vendors |
| `runtime/compliance/compliance_monitor.py` | Expose effectiveness trend data to residual risk engine | Continuous assurance needs monitor output as risk input |

---

## 3. Architecture Impacts

### New Modules Required

1. **`runtime/reporting/evidence_packager/`** -- Evidence export layer
   - `__init__.py`, `packager.py`, `bundle_schema.py`, `export_formats.py`
   - Consumes: `evidence_manifest/`, `control_inventory.py`, `compliance_monitor.py`
   - Produces: audit-ready bundles (risk register, control attestations, enforcement records, compliance snapshots)
   - Integration point: `runtime/reporting/` (sibling to `executive_summary.py`)

2. **`runtime/compliance/residual_risk/`** -- Residual risk measurement engine
   - `__init__.py`, `engine.py`, `schema.py`, `drift_monitor.py`
   - Consumes: `compliance_monitor.py` (violation events), `risk_mgmt/` (risk register), `regulatory_drift.py` (drift events), `regulatory_intelligence.py` (regulatory changes)
   - Produces: risk scores, effectiveness metrics, drift alerts
   - Integration point: `runtime/compliance/` (sibling to `risk_mgmt/` and `compliance_monitor.py`)

3. **`dashboard/`** -- Board-level governance dashboard (new product surface)
   - Standard Vite/React project (per project convention)
   - Data sources: `runtime/reporting/` (executive summaries + evidence packager), `runtime/compliance/residual_risk/` (risk scores), `runtime/compliance/control_inventory.py` (CBOM coverage)
   - Authentication: reuse `runtime/auth/` patterns
   - Not the same as `ui/` (which is InnerLight service prototype)

### Existing Module Extensions

4. **`runtime/compliance/control_inventory.py`** -- Add AI-CBOM fields
   - New dataclass: `ControlCBOMEntry` extending `ControlEntry` with `framework_mappings: List[str]`, `gap_score: Optional[float]`, `excluded: bool`, `exclusion_rationale: Optional[str]`
   - New method: `generate_ai_cbom() -> List[ControlCBOMEntry]`

5. **`runtime/compliance/cbom_generator.py`** -- Add AI CBOM mode
   - New function: `generate_ai_control_cbom() -> dict` separate from `generate_crypto_cbom()`
   - Output format: aligned with CycloneDX extension model for AI controls (or custom JSON pending standards)

6. **`runtime/compliance/evidence_manifest/manifest.py`** -- Add export serializer
   - New class: `EvidenceBundleExporter` -- assembles manifests + enforcement records + timestamps into export bundles
   - Output formats: JSON (internal), PDF (auditor-ready)

7. **`runtime/compliance/vendor_risk/schema.py`** + **`engine.py`**
   - New schema: `AIModelVendorProfile`, `VendorGovernanceScore`, `VendorEvidenceCollection`
   - New engine methods: `assess_ai_governance()`, `collect_vendor_evidence()`, `score_vendor_governance()`

8. **`runtime/compliance/compliance_monitor.py`**
   - New method: `get_effectiveness_trend(window_days: int) -> List[EffectivenessSnapshot]`
   - Expose violation event stream to `residual_risk/` engine

### No New Modules Needed For

| Ticket | Decision | Rationale |
|--------|----------|-----------|
| 006 Maturity Model | `knowledge/wiki/canonical/maturity_model.md` | Document, not code. The Observer/Enforce modes map to levels within this model at the documentation level. No runtime changes. |
| 007 Practitioner Playbook | `knowledge/wiki/canonical/practitioner_playbook.md` | Document, not code. References runtime capabilities but does not change them. |
| 008 Crypto Governance Scoping | `knowledge/reviews/brianc_mockreview.md` extension | Assessment output. If scope confirms integration needed, a future ticket handles it. |

---

## 4. Phased Implementation Plan

### Phase 1: Foundation (Cluster A + Quick Wins)

**Scope:** CBOM extension, control inventory enrichment, evidence packaging layer
**Dependencies:** None (these are prerequisites for everything else)
**Risk:** Low -- additive changes to existing modules, no new infrastructure
**Duration estimate:** ~3 engineering tickets

| Order | Ticket | Work | Delivers |
|-------|--------|------|----------|
| 1 | MOCK-BR-001 | Extend `control_inventory.py` with AI-CBOM fields; add `generate_ai_cbom()`; extend `cbom_generator.py` with AI control mode | AI Control Bill of Materials -- register of all controls with framework mappings, gap scores, exclusions |
| 2 | MOCK-BR-002 | New `runtime/reporting/evidence_packager/` module; export serializer on `evidence_manifest/manifest.py`; JSON + PDF export formats | Audit-ready evidence bundles consumed directly by SOC 2 auditors and regulators |
| 3 | MOCK-BR-003 | New `dashboard/` root-level directory; Vite/React project; data feed from `executive_summary.py` and evidence packager | Board-level governance posture dashboard (risk overview, coverage map, attestation status) |

Phase 1 stop condition: AI CBOM generates a complete control inventory, evidence packager produces an exportable audit bundle, and dashboard renders governance posture from live data.

### Phase 2: Assurance (Cluster C Core)

**Scope:** Residual risk engine, vendor AI assessment, maturity model
**Dependencies:** 001 (CBOM) provides the control baseline for risk scoring; 002 (evidence) provides the data stream for effectiveness measurement
**Risk:** Medium -- new `residual_risk/` module integrates with multiple upstream modules
**Duration estimate:** ~4 engineering tickets + 1 documentation ticket

| Order | Ticket | Work | Delivers |
|-------|--------|------|----------|
| 4 | MOCK-BR-004 | New `runtime/compliance/residual_risk/` module; effectiveness trend monitoring; regulatory drift integration; risk scoring methodology | Residual risk scores, control effectiveness metrics, compliance-to-protection gap analysis |
| 5 | MOCK-BR-005 | Extend `vendor_risk/` with AI model governance assessment fields, questionnaire engine, evidence collection, scoring | AI model vendor governance assessment -- questionnaire, evidence, scoring, contract tracking |
| 6 | MOCK-BR-006 | Write `knowledge/wiki/canonical/maturity_model.md` | Levels 0-5 maturity framework with Observer/Enforce mapped in, readiness criteria per level |
| 7 | --(integrate 004+006) | Dashboard Phase 2: add risk trends, control effectiveness charts, maturity level indicator | Enhanced board dashboard with assurance data |

Phase 2 stop condition: Residual risk engine produces scores from monitor data, vendor assessment can evaluate an AI model vendor, maturity model is documented and referenced from the dashboard.

### Phase 3: Operationalization (Cluster C Remainder + Ecosystem)

**Scope:** Practitioner playbook, crypto governance scoping, dashboard maturity
**Dependencies:** 002 (evidence) and 003 (dashboard) for playbook content; 004 (risk) for playbook risk procedures
**Risk:** Low -- documentation and assessment, not runtime changes
**Duration estimate:** ~2 documentation tickets + 1 assessment ticket

| Order | Ticket | Work | Delivers |
|-------|--------|------|----------|
| 8 | MOCK-BR-007 | Write `knowledge/wiki/canonical/practitioner_playbook.md` | RACI, ops procedures, incident response, evidence cadence, board reporting rhythm, regulator engagement protocol |
| 9 | MOCK-BR-008 | Extend `knowledge/reviews/brianc_mockreview.md` with crypto governance scoping section | Scope decision: what crypto governance OBEXGATE should cover, eIDAS/EU AI Act Art 50 overlap map, PKI/PQC integration roadmap |
| 10 | --(playbook integration) | Dashboard Phase 3: add attestation workflow, board report generation, regulator report packs | Full governance operating model support in dashboard |

Phase 3 stop condition: Practitioner playbook exists as a standalone document a CAIO can follow, crypto governance scope is decided and documented, dashboard supports board reporting workflows.

### Sequencing Diagram

```
Phase 1 (Foundation)
  +------+   +------+   +------+
  | 001  |-->| 002  |-->| 003  |
  | CBOM |   | Evid |   | Board|
  +------+   +------+   +------+
                              |
Phase 2 (Assurance)           |
  +------+   +------+        |
  | 004  |-->| 005  |        |
  | Risk |   | Vend |        |
  +------+   +------+        |
                              v
                    +---------------------+
                    | Dashboard Phase 2   |
                    | (risk+maturity)     |
                    +---------------------+
                              |
Phase 3 (Operationalization) |
  +------+   +------+        |
  | 007  |   | 008  |        |
  | Play |   | Crypto|       |
  +------+   +------+        |
                              v
                    +---------------------+
                    | Dashboard Phase 3   |
                    | (workflows+reports) |
                    +---------------------+
```

---

## 5. Risk Assessment

### Gap Risk (if unaddressed)

| Gap | Risk Level | Rationale |
|-----|------------|-----------|
| 001 CBOM | **Critical** | Brian: "Gate 2 prerequisite." Cannot enforce what you cannot inventory. Undermines every downstream governance claim. |
| 004 Residual Risk | **High** | "Compliance is static. Risk moves." Without risk measurement, OBEXGATE cannot distinguish "rules passed" from "actually protected." Undermines the continuous assurance thesis. |
| 002 Evidence Packaging | **High** | SOC 2 auditor cannot consume runtime logs directly. Without audit-ready packs, the SOC 2 attestation target is unreachable. |
| 003 Board Dashboard | **High** | Board cannot govern what it cannot see. Without executive visibility, OBEXGATE remains an IT tool, not a governance platform. |
| 007 Practitioner Playbook | **Medium** | Without a playbook, first-time adopters have no operational model. Shelfware risk. |
| 005 Vendor Assessment | **Medium** | Current vendor/supply chain coverage is per-framework (SOC 2, NIS2). AI-model-specific gap is real but narrower than the other risks. |
| 006 Maturity Model | **Medium** | Binary Observer/Enforce is adequate for MVP. Maturity model becomes important for enterprise sales cycles and multi-year adoption. |
| 008 Crypto Governance | **Low** | Orthogonal to AI governance. Important for customers with HNDL concerns but does not affect OBEXGATE's core value proposition. Scoping is the right first step. |

### Sequencing Risk

| Risk | Mitigation |
|------|-----------|
| Phase 1 scope creep (dashboard becomes a full product) | Dashboard Phase 1 is read-only posture display. No attestation workflows, no report generation. Those come in Phase 3. |
| Phase 2 risk engine integration complexity | Residual risk engine consumes existing monitor output. No new data pipelines required. Additive to, not replacement for, `risk_mgmt/`. |
| Phase 3 playbook staleness | Playbook references runtime capabilities. Must be reviewed when any Phase 1/2 module changes. Document a review cadence in the playbook itself. |
| 008 scope decision delays integration | Crypto scoping produces either "in scope" (new ticket) or "out of scope" (documented exclusion). Either is a valid structural outcome. No integration is pre-committed. |

### OBEXGATE Core Risk

The most important structural risk is that Phase 1 extends `runtime/compliance/` with CBOM and evidence capabilities that must remain accurate as new compliance engines are added. The control inventory must be auto-populated from the framework registry, not manually maintained. If it drifts from reality, the entire governance model built on top (dashboard, risk scores, maturity level) is built on an incorrect foundation.

**Mitigation:** CBOM generation must derive from `regulatory_framework.py` framework registry and `evidence_manifest/frameworks.py` framework registry. Manual override fields (exclusion, gap score) must be explicitly flagged as manual so the dashboard can distinguish "automatically derived" from "manually asserted."

---

## 6. Quick Wins

### Quick Win 1: AI-CBOM from Existing Data (MOCK-BR-001, 1-2 tickets)

The `control_inventory.py` already tracks controls with status (active/needs_review/deprecated). The `evidence_manifest/frameworks.py` has a `FRAMEWORK_REGISTRY` with per-framework requirements. The CBOM extension is adding cross-mapping fields and a generation function.

**Minimal change:** Add `framework_mappings` and `gap_score` fields to `ControlEntry` (or a new `ControlCBOMEntry` subclass). Write `generate_ai_cbom()` that joins control inventory with framework registry. No new persistence -- reuse `ControlInventoryStore`.

### Quick Win 2: Evidence Bundle Export (MOCK-BR-002, 1 ticket)

The `evidence_manifest/manifest.py` already produces `EvidenceManifest` objects with `ArtifactRecord` lists. The quick win is an `EvidenceBundleExporter` that serializes manifests + timestamps + compliance snapshots into a JSON bundle.

**Minimal change:** Single new file `evidence_packager/packager.py` (within `runtime/reporting/`). No new schema -- reuse existing `EvidenceManifest`. PDF export can be Phase 2 if JSON is sufficient for initial auditor review.

### Quick Win 3: Existing Executive Summary Reformatting (MOCK-BR-003, 1 ticket)

The `executive_summary.py` already produces narrative reports with posture score, risk trend, top violations, remediation status, and regulatory coverage. The quick win is exposing this data as a structured JSON feed that a dashboard can consume, rather than only as a rendered narrative.

**Minimal change:** Add a `to_feed()` method to `ExecutiveSummaryReport` that returns structured JSON. Dashboard Phase 1 can then render this feed with minimal backend work.

### Quick Win 4: Maturity Model Document (MOCK-BR-006, 1 documentation ticket)

No code changes. Write a reference document defining Levels 0-5, mapping Observer mode to Levels 0-1 and Enforce mode to Levels 2-3, with Levels 4-5 as aspirational continuous assurance targets that Phase 2 enables.

**Minimal change:** Single document in `knowledge/wiki/canonical/maturity_model.md`. References existing capabilities. Changes only when runtime capabilities change.

---

## Requirements

| ID | Description | Verification |
|----|-------------|-------------|
| REQ-BR-001 | AI CBOM enumerates every compliance control with framework mappings, gap scores, and exclusion status | `generate_ai_cbom()` returns complete list; each entry has framework_mappings populated |
| REQ-BR-002 | AI CBOM derives its baseline from the framework registry, not manual enumeration | CBOM entries are auto-generated from `FRAMEWORK_REGISTRY`; manual overrides are flagged |
| REQ-BR-003 | Evidence packager produces JSON export bundles containing manifests, enforcement records, and timestamps | `EvidenceBundleExporter.export()` produces valid JSON with all required sections |
| REQ-BR-004 | Board dashboard renders governance posture from live runtime data | Dashboard shows posture score, coverage map, top violations, attestation status from `to_feed()` |
| REQ-BR-005 | Residual risk engine scores control effectiveness from compliance monitor data | `residual_risk.engine.score_effectiveness()` returns scores for each monitored control |
| REQ-BR-006 | Vendor assessment evaluates AI model governance as distinct from general vendor risk | `vendor_risk.engine.assess_ai_governance()` returns structured assessment with evidence references |
| REQ-BR-007 | Maturity model defines Levels 0-5 with readiness criteria per level | Document exists at `knowledge/wiki/canonical/maturity_model.md`; each level has defined capabilities and gates |
| REQ-BR-008 | Practitioner playbook covers RACI, incident response, evidence cadence, board rhythm, regulator protocol | Document exists at `knowledge/wiki/canonical/practitioner_playbook.md`; all five sections populated |
| REQ-BR-009 | Crypto governance scoping produces a documented scope decision | `knowledge/reviews/brianc_mockreview.md` extended with crypto scoping section; decision recorded |
| REQ-BR-010 | Dashboard Phase 1 is read-only -- no attestation or report generation workflows | Phase 1 dashboard has no mutation endpoints; all data is display-only |

---

## Excluded Scope

- No changes to `context/governance/` -- governance documents remain read-only per project rules
- No changes to `ui/` -- the InnerLight prototype is not extended for dashboard purposes
- No new persistence infrastructure -- all new modules reuse existing stores (ControlInventoryStore, OutcomeStore, ComplianceStore)
- No PDF engine dependency -- initial evidence export uses JSON; PDF is a future format if required
- No changes to EVF or PRISM -- these are Niti Logic packages per IP boundary agreements
- No changes to the Witness tetrad or enforcement pipeline -- risk measurement is advisory, not blocking
- No changes to `runtime/compliance/invariant/` -- the OBEXGATE enforcement system is not restructured
- No maturity model enforcement at runtime -- the maturity model is a reference framework, not a gate

---

## Handoff

```
signal: structural_design
primary_owner: engineering
supporting_roles:
- product-steward
task_goal: Implement Phase 1 (Foundation) of the Brian Couzens review structural plan:
  MOCK-BR-001: Extend control_inventory.py and cbom_generator.py for AI CBOM
  MOCK-BR-002: Create runtime/reporting/evidence_packager/ for evidence export
  MOCK-BR-003: Create dashboard/ root-level project for board governance dashboard
inputs:
- knowledge/reviews/brianc_mockreview.md
- knowledge/reviews/brianc_mockreview_plan.md
- runtime/compliance/control_inventory.py
- runtime/compliance/cbom_generator.py
- runtime/compliance/evidence_manifest/manifest.py
- runtime/compliance/evidence_manifest/frameworks.py
- runtime/reporting/executive_summary.py
- runtime/compliance/compliance_monitor.py
constraints:
- CBOM must derive from framework registry, not manual enumeration
- Evidence packager must reuse existing EvidenceManifest schema
- Dashboard must be a new root-level directory, not ui/
- Dashboard Phase 1 is read-only (no attestation or report workflows)
- All new modules use existing persistence stores (no new infrastructure)
- No changes to EVF, PRISM, Witness, or invariant modules
- Coverage policy: 100% coverage on all new code per project policy
excluded_scope:
  - No changes to context/governance/
  - No changes to ui/ (InnerLight prototype)
  - No new persistence infrastructure
  - No PDF engine dependency (JSON export only)
  - No maturity model enforcement
  - No EVF/PRISM/Witness/invariant changes
  - Phase 2 and Phase 3 gaps (004, 005, 006, 007, 008) deferred
stop_condition:
- AI CBOM generates complete control inventory with framework mappings and gap scores
- Evidence packager produces JSON audit bundles from manifests and enforcement records
- Dashboard renders governance posture (CBOM coverage, executive summary feed, compliance status) from live data
- All REQ-BR-001 through REQ-BR-004 and REQ-BR-010 verified
handoff_to: engineering
```
