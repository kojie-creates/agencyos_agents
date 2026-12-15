# OBEXGATE — Full Feature Set for Productization

Compiled from canonical memories (six-dimensions frame, competitive moat, pricing architecture, Hood lifecycle coverage map, Witness tetrad, deployment topology) and shipping commits through 2026-04-26.

---

## 1. The Six Dimensions of Governance (locked frame)

| Dimension | What it does | Shipping primitives | Status |
|---|---|---|---|
| **Assess** | Pre-deployment evaluation; bounded scope per agent | EVF 10-domain intake instrument; reversibility-classified risk signals; behavioral envelope schema | Shipped |
| **Enforce** | Runtime blocking gate; mechanical halt before irreversible actions | InnerLight policy engine; deterministic-policy evaluation; 5-min interrupt authority | Shipped |
| **Witness** | Author-cannot-be-final-verifier audit trail | Witness tetrad (Deed → Witness → Testimony → Arbiter); immutable event log; cryptographic identity registration | Shipped |
| **Own** | Named human accountability per agent | Per-agent ownership binding; SMCR-grade liability map; non-transferable on delegation | Shipped |
| **Explain** | Multi-mode compliance reporting | PRISM with 4 renderers: Governance / Auditor / Regulatory / C-suite Executive | Shipped |
| **Sovereign** | Jurisdictional residency + cross-border governance | `region` / `jurisdiction` fields on every Witness event; on-prem / sovereign-cloud / partner-cloud / federated topology options | Shipped |

---

## 2. Five Lead Differentiators (competitive moat)

No searchable competitor combines all five:

1. **Consequence ownership at runtime** — Every action carries a named human owner; ownership doesn't transfer with delegation (Witness tetrad enforces this structurally, not by convention).
2. **Author-cannot-be-final-verifier** — Hash-chained ledger plus tetrad invariant; regulators don't have to trust the agent's self-report.
3. **Mechanical halt** — Enforce blocks irreversible actions before execution. Not advisory. Not a flag for human review. A code-level stop.
4. **Cross-border jurisdictional binding** — `region` + `jurisdiction` + `data_sovereignty` are first-class event fields, not afterthoughts. Federated and sovereign-cloud topology options are real, not roadmap.
5. **Behavioral envelope as code** — Behavioral contracts are runtime-executable rules, not PDF policies. Policies that aren't enforced are just documentation.

Per competitive landscape: Lakera, CalypsoAI, Credo, Holistic, Monitaur each ship one or two of these. No one ships all five.

---

## 3. Trust Architecture — Witness Tetrad

The four-primitive pattern that makes OBEXGATE's audit trail load-bearing:

| Primitive | Role | Enforced invariant |
|---|---|---|
| **Deed** | The action being attempted | Cannot be re-classified after the fact |
| **Witness** | Records the deed to immutable event log | Records every attempt, including refused actions |
| **Testimony** | Produces interpretable artifacts (e.g., PRISM reports) | Cannot be the same actor as the Deed |
| **Arbiter** | Validates Testimony against policy | Cannot be the same actor as Deed or Witness; planned shipping primitive |

The "author cannot be its own verifier" invariant is in code, not convention. A regulator's confidence is independent of OBEXGATE's word.

---

## 4. Deployment Topology

Four options, customer-selected:

| Topology | When | Status |
|---|---|---|
| **On-prem** | Highest-sovereignty customers (e.g., IDA's preferred MVP shape per Lisa Q4) | Shipping |
| **Sovereign cloud** | Customer's cloud account, cross-region replication disabled, dedicated keys | Shipping |
| **Partner cloud** | OBEXGATE-managed but in customer's chosen jurisdiction | Roadmap |
| **Federated** | Multi-instance with cross-instance Witness tetrad; maps directly to the tetrad's "Self cannot self-ground" principle | Architectural; productization roadmap |

Codebase-multi-tenant required; deployment-multi-tenant deferred; MVP is one customer (IDA) as trusted governance appliance.

**Per-customer admission policy template** — each deployment fills in a non-technical onboarding form that captures:
- Which decision types the deployment supports (reversible/partially/irreversible × instant/fast/slow)
- How many reviewers are available per speed category
- Who can override a blocked decision and their daily limit
- Service-level commitments for review turnaround

Template at `knowledge/docs/obexgate/operational_reachability_customer_template.md`. Designed for non-technical decision-makers (printable, pen-fillable). Becomes the source of truth for OBEXGATE's admission policy configuration in that deployment.

---

## 5. Practitioner Workflow — EVF Intake + PRISM Reporting

Shipped end-to-end as of 2026-04-26:

| Phase | Capability | Implementation |
|---|---|---|
| **Mode Selection** | Practitioner chooses "start fresh" or "upload existing EVF form" | `ModeSelector` component on `/evf/intake` |
| **Upload (PDF)** | 10MB cap, multipart streaming, hardened-PDF sanitiser, R2 at-rest encryption, auto-purge retention | `runtime/storage/uploads/` + `runtime/evf/upload_endpoint.py` |
| **Parse** | Heuristic field extraction from Niti-issued DOCX (template) or arbitrary PDF | `runtime/evf/upload_parser.py`; deterministic with field IDs once Amelia's form is updated |
| **Review** | Practitioner-confirmation gate; can edit extracted values | `ReviewScreen` component with Confirm + Discard CTAs |
| **Phase 1 — Session Info** | Org / contact / role / date / reference / instrument / assessment-type / prequal-gate | `SessionMetadata` schema |
| **Phase 2 — 10-Domain Assessment** | Each domain: questions + risk signal + session notes | 10 EVF domains per Niti methodology |
| **Phase 2.5 — Diagnostic Summary** | Cross-domain priority-action table + practitioner notes + recommended next steps | New as of 3034 (Option A: separate phase per Niti form structure) |
| **Phase 3 — Review** | Read-only display of full intake | `ReviewPhase` |
| **Submit** | POST to runtime governance engine; produces Witness `evf_intake.submitted` event | `/api/evf/sessions/{id}/submit` |

Confirm-commit invariant: `confirmed_by_practitioner: bool` is a function-signature parameter, not a UI convention. Cannot be bypassed.

---

## 6. Workflow Governance (shipped 2026-04-26)

Same shape as EVF, different schema. Workflow PDFs are governance audit inputs:

- **Upload** — `/api/workflow/upload` with same R2 + sanitiser foundation
- **Parse** — extracts `WorkflowAuditInput` shape: workflow_name, description, ordered `WorkflowStep[]` with typed governance fields per step (input_source, transformation, verification_method, **handoff_type**, **authority_binding**)
- **Review** — practitioner confirms parsed structure
- **Witness events** — 6 `workflow_upload.*` event types in EventType enum

Critical product property: workflow steps carry **governance commitments** at the step level (`handoff_type`, `authority_binding`), not just operational metadata. The parser surfaces governance commitments from human-readable workflow docs.

---

## 7. Regulatory Framework Coverage

`Framework Library` is OBEXGATE's wedge product — cross-mapping between regulatory frameworks and OBEXGATE's internal control vocabulary.

| Framework | Module | Status |
|---|---|---|
| EU AI Act | `runtime/compliance/eu_ai_act/` | Shipped (modules landing) |
| eIDAS | `runtime/compliance/eidas/` | Shipped |
| FTC | `runtime/compliance/ftc/` | Shipped |
| FDA | `runtime/compliance/fda/` | Shipped |
| GDPR Art. 17 (RTBF) | `runtime/compliance/gdpr/art17/` | Shipped (org-scoped erasure plumbed via 3030) |
| SOC 2 | (internal scope declaration) | Scoped (`context/governance/soc2_scope_declaration.md`) |
| CCPA | Roadmap |  |
| NIST AI RMF | Roadmap |  |
| LGPD | Roadmap |  |
| UK DUAA Section 80 (ADM) | Open ticket WQ-UNI-454 | Roadmap |

Sellable standalone as a GRC wedge before OBEXGATE-the-platform.

---

## 8. EU AI Act Positioning (Article 25 alignment)

- **"Bounded legal envelope"** — Enforce dimension is a code property, not a process commitment
- **Article 25 substantial-modification doctrine** — Witness immutable log + tetrad gives auditable trail to demonstrate "no substantial modification occurred"
- **Authority gap closed** — Own dimension provides named human accountability per agent
- **Drift detection** (Hood lifecycle steps 30/31/34) — EU-AI-Act-driven roadmap; promote on first EU high-risk-scope customer

---

## 9. Pricing Architecture (high-level)

Canonical doc: `knowledge/docs/obexgate/pricing_architecture.md`.

- **OBEXGATE Discovery** — named on-ramp offering below the 4-tier ladder. Read-only scanner, single artefact (`ShadowAgentDiscoveryReport`), free or low-cost, no Niti dual-contract entanglement, EU AI Act Art 16(c) standalone value. Not a 5th tier; not bundled into Starter.
- **4-tier paid ladder** (Starter / Growth / Enterprise / Sovereign) with hard caps in GBP + FTE. Locked 2026-04-20 with Amelie / Niti Logic.
- **Observer Mode default** — paid-tier customers deploy in non-blocking mode initially, transition to Enforce when ready.
- **Category-creator anchor** — pricing is opinionated, not benchmarked against competitors.
- **Dual-contract model** with Niti Logic for EVF + PRISM (their IP) layered on Starter and above.
- **Framework Library** sellable as a standalone wedge.

Customer journey: Discovery → Starter (Observer) → Starter (Enforce) → higher tiers as footprint grows.

---

## 10. Process Discipline (meta-governance)

OBEXGATE applied to itself:

- **Six-stage ticket lifecycle** — Product Steward → Architect → Engineering → QA → Runtime Truth Keeper → Closure
- **Strict-coverage policy** — 100% line + branch on new code
- **§4.5 attestation** — engineering-attested artifacts include `feature_reachable_from_route`, `manual_verification_step`, `pending_coordinator_verification` flags
- **Plan-of-action gate** — diagnose-first discipline before any code change
- **Surgical staging** — never `git add -A`; named-file staging only
- **Reopen-after-closure-integrity-failure** — closed tickets get reopened, not papered over

This is a sales asset, not just a development practice. Customers buying OBEXGATE want to know we hold ourselves to the bar we sell to them.

---

## 10b. Observability & Feedback Loop — Reflect Layer (shipped)

The **Reflect** layer is OBEXGATE's continuous observation tier. It runs as a daemon thread (Jester loop) alongside the Witness daemon, observing every agent action and emitting `witness_drift.v1` events when behavior diverges from a registered baseline. Already wired in `runtime/entry/runtime_entrypoint_wired.py` (AgentRegistry + JesterLoop bound at boot).

| Module | Role |
|---|---|
| **drift_detector** | Five drift axes: action, target, temporal, outcome, semantic |
| **incident_review** | Review queue for blocked drift events; binds Witness → Arbiter |
| **intelligence** | Aggregate cohort behavior baselines, velocity-class shaping |
| **policy_feedback** | Feeds drift signal back into policy authoring loop |
| **model_refresh** | Governs model version churn against drift envelope |
| **trust_calibration** | Recalibrates per-agent trust posture as evidence accrues |
| **art25_bridge** | EU AI Act Article 25 substantial-modification trigger; reclassifies drift detection from "additional/future" to required-by-regulation on first EU high-risk customer |

This layer is the closed-loop feedback half of the Six Dimensions: post-decision **Witness** (continuous observation) feeding **Own** and **Sovereign** evidence back into the next Assess/Enforce cycle. Surfaced live in the dashboard at `/reflect`.

---

## 10c. Shadow AI Agent Discovery — Scanner (shipped)

The **Discovery** layer is OBEXGATE's read-only inventory scanner. It pairs with Witness registration: discovery finds ungoverned ("shadow") AI agents in customer environments so they can be brought under the Witness/Enforce regime, and prevents new ungoverned agents from going undetected. Wired in `runtime/entry/runtime_entrypoint_wired.py` (`/discover` CLI) and surfaced live via REST + dashboard.

| Module | Role |
|---|---|
| **scanner** (`ScannerEngine` + four `ScannerProvider` kinds) | Orchestrates discovery passes |
| **cloud_providers** | AWS, Azure, GCP — enumerate hosted agent surfaces (Bedrock, Azure OpenAI, Vertex, Lambda, Functions, Cloud Run, etc.) |
| **config_parsers** | Terraform, Helm, Ansible — static inventory from infrastructure-as-code |
| **fingerprints** | Signature catalogue (LLM SDK imports, model endpoints, agent framework markers) |
| **risk_classifier** | Per-finding `RiskClassification` (Critical/High/Medium/Low) over reversibility + blast radius |
| **witness_bridge** | Emits `shadow_agent.discovered` Witness events; produces `WitnessRegistrationRecommendation` per finding |
| **report_generator** | PRISM-format `ShadowAgentDiscoveryReport` for auditor / governance / regulatory consumption |

| Surface | Binding |
|---|---|
| CLI | `/discover scan <environment_id> [provider ...]` — `runtime/entry/runtime_entrypoint_wired.py:1436` |
| REST (POST) | `/api/discovery/scan` — `dashboard/server.py:1005` |
| REST (GET) | `/api/discovery/last` — `dashboard/server.py:1087` |
| Dashboard page | `/discovery` — `dashboard/src/pages/Discovery.tsx` |
| Witness event | `shadow_agent.discovered` — `runtime/witness/emitter.py:148` (`emit_discovery_finding`) |

This layer maps directly onto **EU AI Act Article 16**: the immutable Witness log of `shadow_agent.discovered` events constitutes Art 16(c) record-keeping, and the `ShadowAgentDiscoveryReport` populates Art 16(b) / Annex IV §1(b) technical-documentation system inventory. See `knowledge/docs/regulatory_coverage_map_partner_2026_04_29.md`.

---

## 11. Roadmap (publicly disclosable)

Surfaces with concrete architectural readiness sketches:

| Surface | What | Trigger |
|---|---|---|
| **Reflect** package | Drift detection (action/target/temporal/outcome/semantic), human reviewer drift, model refresh governance | First EU high-risk-scope customer |
| **Budgetary governance** | Cost-vs-value circuit breakers (Hood lifecycle steps 12, 21) | 6th competitive differentiator opportunity; no comp ships this |
| **Arbiter primitive** | The fourth tetrad node (planned, not shipped) | Required for mid-execution observation (step 23) |
| **Federated topology** | Multi-instance cross-Witness | Enterprise / regulatory-multi-jurisdiction customers |

---

## 12. Deliberate Out-of-Scope

Things OBEXGATE explicitly does NOT do (this discipline is itself a sales asset):

- Predecision strategy (what to build, what tool, what architecture) — customer's choice; OBEXGATE engages once that decision is made
- Human training / capability-building services — services-adjacent, not infrastructure
- General-purpose AI safety filtering (Lakera's lane)
- Application-level red-teaming as a service (CalypsoAI's lane)
- Enterprise GRC platform (Credo's lane — though Framework Library overlaps)

Drawing these boundaries clearly is what lets OBEXGATE stay a sharp infrastructure product instead of drifting into consultancy.
