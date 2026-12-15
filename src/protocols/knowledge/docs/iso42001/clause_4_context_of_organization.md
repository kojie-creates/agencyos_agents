# ISO 42001 Clause 4 -- Context of the Organization

Documented: 2026-05-22
Scope: OBEXGATE AI Management System (AIMS)
Tickets: WQ-UNI-3525
Status: DOCUMENTED (not certified)

## 4.1 Understanding the Organization and its Context

OBEXGATE is a governance enforcement system that operates at the boundary
between AI system operation and compliance verification. Its organizational
context is defined by the entities it governs and the regulatory environments
it operates within.

### External Issues

| Issue | Relevance to AIMS |
|-------|-------------------|
| EU AI Act (Regulation 2024/1689) | Article 25 substantial-modification doctrine; high-risk AI system obligations map to OBEXGATE enforcement surface |
| ISO/IEC 42001:2023 | The standard this AIMS is aligned to; OBEXGATE serves as the enforcement substrate |
| Indigenous data sovereignty (UNDRIP, CARE, OCAP) | Aku/Oku pre-gate enforces Indigenous data authority scope; pluggable pattern for additional sovereignty frameworks |
| UK SMCR / FCA / PRA | Senior Managers regime maps to Clause 5.3 roles and accountability |
| Multi-jurisdiction deployment | Sovereign cloud, on-prem, and federated topologies each carry distinct regulatory requirements |
| Competitive governance landscape | Quadzistor, Veritas Aegis, LIVINGAI OS -- external pressures do not change AIMS scope but inform differentiation |

### Internal Issues

| Issue | Relevance to AIMS |
|-------|-------------------|
| Six Dimensions of Governance | Assess / Enforce / Witness / Own / Explain / Sovereign -- canonical internal frame defining AIMS boundaries |
| Witness Tetrad architecture | Deed → Witness → Testimony → Arbiter -- structural constraint: author of any claim cannot be its final verifier |
| Product Steward lifecycle | Six-stage gate (PS → Architect → Engineering → QA → Truth Keeper → PS closure); no stage may be skipped |
| OBEXGATE three-layer model | Assess (EVF) / Enforce (InnerLight) / Explain (PRISM) -- EVF is a blocking gate, not advisory |
| Niti Logic partnership | EVF + PRISM are Niti Logic IP; Witness Core + OBEXGATE + InnerLight are Kojie's IP |
| Model-agnostic architecture | Seven AI providers supported; no single-provider lock-in |
| Runtime engine | `runtime/compliance/iso_42001/` -- scoped engine with sub-engines for risk, competence, lifecycle docs |

## 4.2 Understanding the Needs and Expectations of Interested Parties

### Interested Party Register

| Party | Category | Needs / Expectations | How OBEXGATE Addresses |
|-------|----------|---------------------|----------------------|
| Regulated entities (enterprise tenants) | Direct customer | AI decisions meet compliance obligations; audit-ready evidence | EVF intake → enforcement → PRISM explanation pipeline |
| Indigenous data authorities (InDA) | Direct customer | Data sovereignty enforced at runtime; Aku/Oku pre-gate | Aku/Oku gate validates Indigenous data scope before processing |
| End-users subject to AI decisions | Indirect beneficiary | Fair, explainable, contestable AI decisions | Governance Window + adversarial sufficiency framework |
| Internal OBEXGATE operators | Internal stakeholder | Lifecycle integrity; no bypass of governance gates | Six-stage lifecycle with deterministic gates at each transition |
| Niti Logic (Amelie) | IP partner | EVF + PRISM plug in as peer packages; clean IP boundary | Runtime package separation; Witness tetrad isolates authorship |
| Regulators / auditors | External authority | Verifiable compliance evidence; non-repudiable audit trail | Witness tetrad produces immutable testimony records |
| Open-source / academic community | External observer | Published architecture for review and critique | InnerLight OS paper (DOI 10.5281/zenodo.19483455) |

## 4.3 Determining the Scope of the AI Management System

### AIMS Scope Statement

OBEXGATE AIMS covers the governance enforcement layer for AI systems. It does
NOT cover the AI systems being governed -- those are external to AIMS scope.

**In scope:**
- AI governance policy enforcement at runtime
- Compliance evidence collection and verification (EVF intake)
- Authority drift detection (`runtime/governance/authority_drift.py`)
- ISO 42001 requirement matrix maintenance and coverage tracking
- Risk assessment for governed AI operations
- Personnel competence tracking for AIMS roles
- Lifecycle documentation for AIMS-controlled processes
- Witness tetrad: deed creation, witnessing, testimony generation, arbitration

**Out of scope (explicit exclusions):**
- The AI systems being governed (models, training pipelines, inference servers)
- Certification issuance (AIMS documents readiness; external bodies certify)
- Legal advice or regulatory interpretation
- Non-AI compliance frameworks (SOC 2, GDPR) except where cross-mapped
- UI/UX for governed systems (InnerLight companion is paused)
- Financial auditing or billing systems

### AIMS Boundaries and Interfaces

| Boundary | Interface | Description |
|----------|-----------|-------------|
| EVF → AIMS | `runtime/compliance/aku_oku/` | Intake forms feed compliance data into AIMS enforcement |
| AIMS → Witness | Witness tetrad | Enforcement decisions produce immutable deeds |
| AIMS → Dashboard | `dashboard/` | Governance UI surfaces AIMS coverage and status |
| AIMS → Supabase | `tickets`, `handoffs`, `ticket_notes` | Work queue and lifecycle evidence persistence |
| External → AIMS | `runtime/compliance/iso_42001/engine.py` | Coverage summary API for external reporting |

## 4.4 AI Management System

### AIMS Processes

1. **Policy enforcement loop:** Intake → classify → enforce → explain → witness
2. **Lifecycle governance:** Ticket creation → routing → implementation → QA → truth validation → closure (no stage may be skipped)
3. **Coverage tracking:** Requirement matrix (`requirement_matrix.py`) maintains clause-level status; `engine.coverage_summary()` provides aggregate view
4. **Drift detection:** `authority_drift.py` monitors expanding tool permissions, inherited credential expansion, and scope creep
5. **Competence tracking:** `personnel_competence.py` maps roles to required competencies
6. **Risk assessment:** `risk_assessment.py` evaluates operational risk for governed AI operations

### AIMS Interactions

- Intake (EVF) triggers enforcement pipeline
- Enforcement produces Witness deeds
- Deeds accumulate into Testimony (audit trail)
- Testimony feeds Arbiter (resolution)
- Coverage gaps detected by requirement matrix inform planning
- Lifecycle tickets track all changes through six-stage gate

### Current AIMS Status

Per the requirement matrix (`runtime/compliance/iso_42001/requirement_matrix.py`):
- Clause 4: DOCUMENTED (this artifact)
- Clause 5: DOCUMENTED (sibling artifact from WQ-UNI-3526)
- Clauses 6-10: scoped in matrix with honest status (GAP/PARTIAL/DOCUMENTED per entry)
- Annex A controls: enumerated in matrix; coverage varies

**Claim guardrail:** AIMS is scoped and partially established. Do not claim a
fully operational AIMS. Current scope covers documentation, policy, and
partial runtime enforcement. Certification readiness requires all clauses
at IMPLEMENTED or DOCUMENTED with verified evidence.
