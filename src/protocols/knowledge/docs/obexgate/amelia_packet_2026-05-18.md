# Amelia Packet - OBEXGATE Productization Snapshot

Prepared: 2026-05-18

Purpose: provide a sendable productization snapshot covering the current
capability map, live open work, and latest vault notes after the sovereignty
structure framework discussion.

## 1. Productized Capability Map

OBEXGATE should be presented as runtime AI governance infrastructure: it
governs AI at the point of action, not only at the level of policy, reporting,
or advisory review.

Core product line:

> OBEXGATE discovers unmanaged AI, assesses admissibility, enforces runtime
> boundaries, records evidence, assigns accountability, and preserves sovereign
> governance memory across jurisdictions.

| Product capability | Productized meaning | Current maturity signal |
|---|---|---|
| Shadow AI Discovery | Finds unregistered or unmanaged AI agents, tools, model endpoints, and infrastructure traces before they become ungoverned risk. | Shipped lane with runtime and dashboard surfaces. |
| Governance Admission / EVF Intake | Assesses whether a system or workflow should be allowed, constrained, or blocked before use. | Shipped expert-facing intake pattern; self-service polish remains productization work. |
| Runtime Enforcement Gate | Blocks, warns, holds, or allows AI actions before execution. This is the central difference from dashboard-only governance tools. | Core shipped capability. |
| Witness Chain / Trust Receipts | Produces tamper-evident records of governed decisions, actors, evidence, and outcomes. | Core shipped pattern; local persistence and sync work remains open. |
| Named Authority and Accountability | Links actions, overrides, reviewers, and consequences to responsible humans or roles. | Partly shipped; exception authority and emergency halt propagation remain high-priority open work. |
| Sovereign Deployment Topology | Supports Local, LAN, Enterprise, sovereign-cloud, and future federated/cross-jurisdiction deployment patterns. | Local/LAN/Enterprise architecture is strong; cross-jurisdiction roaming is research/productization work. |
| Framework Library / Regulatory Mapping | Maps governed actions against regulatory frameworks and internal control vocabularies. | Existing regulatory library and dashboard surfaces; product packaging continues. |
| Evidence Packaging / PRISM Reporting | Turns governance events into auditor, regulator, board, and operational evidence packs. | Shipped pattern; recent coverage backfill exists locally but still awaits Product Steward closure. |
| Governance Memory / Continuity Layer | Connects assessments, decisions, exceptions, remediation, drift, and learning into institutional memory. | Newly named product layer; WQ-UNI-3412 is the package/scaffold ticket. |
| Reflection and Monitor Verification | Checks whether governance assumptions, monitors, and post-execution signals remain reliable over time. | Runtime pieces exist; reflection gate wiring and monitor status propagation remain open. |
| Launch Observability | Tracks launch-day health, usage, enforcement behavior, and operational confidence. | Report-only pass completed locally; formal product monitoring baseline remains open in ticket state. |
| Governance Lifecycle Discipline | Uses a six-stage lifecycle internally: Product Steward, Architect, Engineering, QA, Runtime Truth Keeper, Product Steward closure. | Strong internal operating model and useful credibility signal, but not a customer-facing feature by itself. |

Sovereignty Stack framing:

| Node | Product interpretation | What to say externally |
|---|---|---|
| Governance | What actions are allowed, blocked, warned, or held. | "Policy becomes executable at runtime." |
| Sovereignty | Where data lives and which authority controls it. | "Governance can run where jurisdiction requires it." |
| Agency | Who is authorized to act across boundaries. | "Delegated authority becomes explicit, bounded, and auditable." |
| Liability | Who owns consequence when governed actions cause harm. | "Accountability is attached to execution, not reconstructed later." |
| Negotiation | Pre-action coordination across authorities or jurisdictions. | "Cross-boundary governance can become a protocol, not an email chain." |
| Memory | Institutional learning without silent drift. | "Governance decisions become durable precedent." |
| Reflection | Loop closure from memory back to governance. | "The system checks whether its own governance assumptions remain valid." |

Productization note: the strongest near-term packaging move is to name the
"Governance Memory / Continuity Layer" as a visible product capability. It
connects existing fragments without pretending it is a separate new product.

## 2. Open Work by Product Area

Live ticket pull on 2026-05-18 returned 54 open or deferred tickets.

Important state note: some work has local evidence but remains open in the
ticket system until Product Steward closure. Do not describe those tickets as
closed in external-facing materials.

### A. Core Runtime Governance, Trust, and Sovereignty

| Ticket | Priority | Status | Stage | Focus |
|---|---|---|---|---|
| WQ-UNI-3278 | high | open | product_steward | Scope exception authority and emergency halt propagation |
| WQ-UNI-3296 | high | open | product_steward | Implement local SQLite and JSONL trust receipt bridge |
| WQ-UNI-3382 | P1 | open | product_steward | Handoff persistence drift - Supabase rows not reliably recorded |
| WQ-UNI-3410 | P1 | open | product_steward | Wire reflection gate to MonitorRegistry verification |
| WQ-UNI-3412 | P1 | open | product_steward | Name and scaffold the Memory Continuity Layer package |
| WQ-UNI-3413 | P1 | open | product_steward | Promote one Liability node ticket from architect to engineering |
| WQ-UNI-3376 | P2 | open | open | System Integrity Assurance / Second-Order Monitor Verification |
| WQ-UNI-3400 | P2 | open | product_steward | DriftAlert receipt-archival hookup |
| WQ-UNI-3402 | P2 | open | product_steward | SQLCipher integration and OS keychain key handling for LocalReceiptStore |
| WQ-UNI-3405 | P2 | open | product_steward | Sync relay reader for JsonlSyncBridge |
| WQ-UNI-3406 | P2 | open | product_steward | Wire LocalReceiptStore into action pipeline |
| WQ-UNI-3407 | P2 | open | product_steward | Add monitor_verification_status field to TrustReceipt schema |
| WQ-UNI-3414 | P2 | open | product_steward | Wire handoff_persistence_gate into automated closure pipeline |
| WQ-UNI-3385 | P3 | open | engineering | Sovereignty Stack product maturity assessment |
| WQ-UNI-3403 | P3 | open | product_steward | Full 5-tier storage exhaustion ladder |
| WQ-UNI-3404 | P3 | open | product_steward | Status transition audit-journal pattern for trust_receipts |
| WQ-UNI-3408 | P3 | open | product_steward | Persist MonitorRegistry to durable store |
| WQ-UNI-3409 | P3 | open | product_steward | Per-monitor freshness window policy for AssuranceStatus.stale |
| WQ-UNI-3411 | P3 | open | product_steward | Saturation backpressure design for monitor signal loss |
| WQ-UNI-3188 | P4 | open | engineering | Multi-jurisdiction sovereign LLM architecture research |
| WQ-UNI-3200 | P4 | deferred | architect | Witness chain rotation policy |

### B. Launch Readiness, Infrastructure, and Resilience

| Ticket | Priority | Status | Stage | Focus |
|---|---|---|---|---|
| WQ-AGENCY-022 | high | open | architect | Analytics: Launch-Day Monitoring Baseline Setup |
| MOCK-JW-001 | P1 | deferred | product_steward | No Deployment Pipeline - CI stops at tests |
| MOCK-JW-007 | P1 | deferred | product_steward | No Resilience Testing - fail-safe unproven under load or partition |
| MOCK-JW-010 | P1 | deferred | product_steward | No Canary/Rollback Strategy |
| MOCK-JW-006 | P3 | deferred | product_steward | Monolithic Dashboard Server |
| MOCK-JW-008 | P3 | deferred | product_steward | Custom Runpack System vs ecosystem standard |
| WQ-UNI-3399 | P3 | open | product_steward | Evidence Packager 100% coverage backfill |
| WQ-UNI-3401 | P3 | open | product_steward | Governance tab components 100% coverage backfill |

### C. Partnership, Certification, Funding, and Research

| Ticket | Priority | Status | Stage | Focus |
|---|---|---|---|---|
| WQ-UNI-3109 | P2 | open | product_steward | Roopa Patel medical app integration and Indigenous data authority certification |
| WQ-UNI-3218 | P2 | open | review | Research 25 AI governance investor/community targets |
| WQ-UNI-3219 | P2 | open | review | SBIR/grant paths for runtime AI governance |

Partner-product note: the InDA/Lisa thread is currently best framed as a
sovereign-cloud pilot path: synthetic data first, New Zealand jurisdictional
deployment, certification pathway, then full deployment when funding exists.

### D. Productization, Positioning, and Buyer Materials

| Ticket | Priority | Status | Stage | Focus |
|---|---|---|---|---|
| WQ-UNI-3280 | medium | open | product_steward | OBEXGATE operator mental model marketing note |
| WQ-UNI-3281 | medium | open | product_steward | Buyer-facing high-risk AI action use cases |
| WQ-UNI-3282 | medium | open | product_steward | Dashboard state marketing and product spec |
| WQ-UNI-3283 | medium | open | product_steward | OBEXGATE adoption tiers positioning |
| WQ-UNI-3284 | medium | open | product_steward | Competitive positioning note for runtime admissibility |
| WQ-UNI-3285 | medium | open | product_steward | Example trust receipts for marketing and education |
| WQ-UNI-3189 | P3 | open | product_steward | OBEXGATE GBP mirror pricing and tier descriptions |
| WQ-UNI-3240 | P3 | open | product_steward | OBEXGATE positioning copy - "evidence + authority" line |

### E. AI Group / Content / Outreach Campaign

| Ticket | Priority | Status | Stage | Focus |
|---|---|---|---|---|
| WQ-UNI-3223 | P0 | open | review | Rewrite 5-slide AI group deck punch-first |
| WQ-UNI-3225 | P0 | open | approved | Day 2 posts in new voice |
| WQ-UNI-3214 | P1 | open | review | Click-by-click live demo script |
| WQ-UNI-3215 | P1 | open | review | Backup screenshot and screen-recording checklist |
| WQ-UNI-3216 | P1 | open | review | Supabase ai_group_leads capture table |
| WQ-UNI-3217 | P1 | open | review | Same-day and 48-hour follow-up templates |
| WQ-UNI-3224 | P1 | open | review | Patch follow-up templates with shutdown policy |
| WQ-UNI-3227 | P1 | open | review | Comment strategy SOP and 30-account target list |
| WQ-UNI-3228 | P1 | open | review | Measurement framework: inbound DMs by persona |
| WQ-UNI-3229 | P1 | open | review | Persona post library - CFO/CISO/GC starter |
| WQ-UNI-3230 | P1 | open | review | Proof post library |
| WQ-UNI-3234 | P1 | open | review | Matthew Hakin content calendar v2 |
| WQ-UNI-3231 | P2 | open | review | YouTube scripts - Tuesday cadence |
| WQ-UNI-3233 | P2 | open | review | Image asset queue per canonical prompts |

Product-area takeaway:

1. The core product work now clusters around trust receipt persistence,
   monitor verification, Memory Continuity, liability, and emergency authority.
2. The launch-risk work clusters around observability, deployment pipeline,
   resilience testing, rollback/canary, and dashboard/server modularity.
3. The external-facing work clusters around buyer language, proof artifacts,
   pricing, adoption tiers, and AI group outreach.

## 3. Latest Vault Notes

Latest high-signal vault contents as of the 2026-05-18 scan:

| File | Last modified | Why it matters |
|---|---|---|
| `knowledge/memory/inda_partnership_sovereign_cloud_pilot.md` | 2026-05-17 | Current Lisa/InDA sovereign-cloud pilot model. Captures synthetic-data-first, NZ jurisdiction, certification pathway, and staged partnership logic. |
| `knowledge/memory/sovereignty_stack_framework.md` | 2026-05-17 | Current Sovereignty Stack framework, including Amelia/Amelie recursive completion and packaging insight. |
| `knowledge/docs/designs/wq_uni_3279_regulatory_discovery_runtime_path.md` | 2026-05-17 | Regulatory Discovery runtime implementation path. |
| `knowledge/docs/designs/wq_uni_3277_executed_against_policy_incident.md` | 2026-05-17 | Executed-against-policy incident design, important for liability and consequence records. |
| `knowledge/docs/designs/wq_uni_3274_cross_layer_evidence_sync.md` | 2026-05-17 | Cross-layer evidence sync design, important for sovereignty and memory continuity. |
| `knowledge/docs/architecture/innerlight_html/niti_logic_delivery_workflow.html` | 2026-05-16 | Niti Logic delivery workflow reference. |
| `knowledge/wiki/wiki/concepts/ai-failure-modes-discourse-memory.md` | 2026-05-11 | Conceptual memory around AI failure modes and discourse memory. |
| `knowledge/docs/marketing/obexgate_founder_ai_operating_team_handoff_2026-05-09.md` | 2026-05-09 | Marketing/operating-team handoff context. |
| `knowledge/docs/marketing/ai_group_speaker_pack_2026-05-09.md` | 2026-05-09 | AI group speaker pack. |
| `knowledge/docs/marketing/ai_group_demo_runbook_2026-05-09.md` | 2026-05-09 | AI group demo runbook. |
| `knowledge/2026-05-05_summary_for_amelie.md` | 2026-05-06 | Earlier summary for Amelie, useful historical baseline. |
| `knowledge/docs/obexgate/product_features.md` | 2026-05-03 | Older but still useful full product feature inventory. Needs reconciliation with current Sovereignty Stack language before reuse as external copy. |

Most important notes to send or discuss:

1. `sovereignty_stack_framework.md` - the strategic frame.
2. `inda_partnership_sovereign_cloud_pilot.md` - the live partnership/pilot path.
3. `product_features.md` - the broad product inventory, rewritten through the newer productization lens.
4. `docs/sovereignty_stack_maturity.md` - the maturity/ticket mapping reference; useful internally, not ideal as raw external material.

Recommended Amelia next-step:

Use this packet as the working productization snapshot, then separately prepare:

1. A one-page product capability brief.
2. A clean open-work roadmap by product area.
3. A short sovereignty-stack narrative that explains why Memory/Reflection make
   OBEXGATE more than enforcement.
