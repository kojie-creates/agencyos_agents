# AgencyOS Project Brief — November 2026 → December 2026

**Prepared for:** Kojie (software owner/developer)
**Purpose:** Project status recap + commercial framing for the InDA / Lisa negotiation
**Date:** 2026-12-14

---

## 1. What AgencyOS Is

AgencyOS v4.0.0 — an "AI Operating System for AI Agents." A governed, auditable compliance engine that coordinates AI agents through a canonical state machine (CSMM), enforcing compliance at the data layer rather than advising via code. **Fail-closed**: either the state is updated *and* proven, or nothing changes. Built for regulated environments (healthcare, finance, national security).

Core flow: `Input → ComplianceValidator → EvidenceStore → StateService → State Commitment` — all inside one ACID transaction block. Failure at any step → rollback.

Architecture (8 application services + monitoring):
- RabbitMQ (AMQP message broker)
- PostgreSQL/Supabase (Canonical State Machine + evidence ledger, SSOT)
- Message Bus Client
- Runner Service
- Trace Consumer
- Knowledge Linker
- Intake Gateway
- State Service RPC
- Prometheus + Grafana (health checks, dashboards)

---

## 2. Timeline Since November

### Nov 29–30, 2026 — Development freeze + handover
- `PROJECT_INIT_11-29-2026.md`: development freeze, contracts validated, ready for production deployment.
- `PROJECT_HANDOVER_PREP.md`: final immutable contract definition, development complete, contractually locked for sign-off.
- `SYSTEM_INVENTORY.md` (Nov 30): 3-machine multi-node network operational — MacBook Pro orchestrator (192.168.68.108) + 2 Windows PCs (build 192.168.68.106, operate 192.168.68.105). RabbitMQ + PostgreSQL Docker infrastructure ready.

### Dec 5–7, 2026 — Migration session
- `BlockingConnection` → `AsyncIOConnection` across 8 files.
- Trace consumer built (async pattern, credential fallback).
- Scoped users deployed: `pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte`.
- Exchange bindings applied (ADR-016 topology complete).
- Routing configuration integrated (MessageBusClient + IntakeGate using ADR-016).

### Dec 9, 2026 — Credential rotation
- Old admin credentials rotated; new admin user `admin_1796787645`.
- 4 scoped users deployed.
- Supabase service role credentials generated.
- Windows Docker path bug fixed (vhost corruption resolved).

### Dec 11, 2026 — RPC contract + performance benchmarks
- State Service RPC contract (ADR-009/015) integrated into Docker infrastructure (~790 lines, 5 new services).
- Performance baseline: `update_state` 31.23ms avg, `transition_state` 31.10ms avg, `get_state` 15.69ms avg; minimal memory growth (<2%).

### Dec 12, 2026 — v4.0.0 full deployment
- 8 application services + Prometheus + Grafana running (10 total).
- 6 documentation files created (agent login guide, onboarding, agent communication, seed data, service architecture diagram, deployment report).
- Agent authentication verified (Qwen ByteSlayer, Gemma ByteSlayer, Omni BitSlayer).
- Version v4.0.0 — Compliance Engine, generated 2026-12-12.

### Dec 12–13, 2026 — ADR governance + authorization layer
- 41 ADRs renumbered/consolidated into `final/` folder (`ADR_REGISTRY.md`) — **all 41 Status: Accepted** (001–041), including the previously-missing pillars 033–041, now drafted.
- Status standardization, duplicate-number resolution, password example scrub (6 hardcoded → `${RABBITMQ_PASSWORD}` placeholders).
- ADR-020 authorization roadmap ~60% complete: 7 auth modules coded (~49.4KB):
  - `token_engine.py` (single-use token engine)
  - `human_approval_gate.py`
  - `identity_federation.py` (15-min credential lifespan)
  - `policy_decision_point.py` (allow/require/deny)
  - `credential_binding.py` (fail-closed unbound pairs)
  - `retention_service.py` (TTL purge)
  - `two_ledger_evidence_store.py`
- Migration 005 SQL created (8 authorization/governance tables) — NOT executed yet.
- Intake Gateway integration (privileged ops → approval workflow).
- Docker config for `authorization_engine` (port 8087) — NOT deployed yet.

### Dec 13, 2026 — Regroup status
- Independent reviews (Claude Sonnet 5.5, GPT6 Luna) issued **NO-GO verdict** for production deployment.
- Findings: 3 syntax errors in tests, 4 intake-gateway test failures, 9 errors from missing `RABBITMQ_PASSWORD`; deployment config unsafe (credentials embedded in Compose, health checks fake); transactional/compliance guarantees not proven (validator=None fail-open, evidence store placeholder).
- Remediation plan **HOLDING** — awaiting user approval (Phases 0–6 + gates).
- Phase 1 remediation commit landed: "fail-closed governance, secrets rotation, syntax fixes."
- Bottom line: governance complete, credentials rotated, scoped users deployed — but **production readiness NOT proven**.

---

## 3. What's Been Built (Asset Inventory)

**Core engine:**
- Canonical State Machine Model (CSMM) with transition rules; each transition requires Proof of Compliance (`regulatory_articles_met`, `compliance_evidence_hash` SHA-256).
- Fail-closed ACID transaction blocks.
- Evidence store (non-repudiable hashed proof receipts).
- Compliance validator (business rules checks before any state change).
- Governance tables / rule engine (`csmm_rules`, `governance_event_items`, etc.).
- Database triggers enforcing 5 mandates: absolute accountability (`system_actors`), transactional integrity, mandatory event timestamping, evidence proofing chain, compliance gatekeeping.

**Services + infrastructure:**
- 8 application services + Prometheus/Grafana monitoring.
- Multi-node deployment strategy (3-machine network, RabbitMQ pub/sub).
- Agent communication protocol + mandatory authentication (explicit username/password login).
- Experience Ledger schema (append-only, hash-chained lessons).
- Witness tetrad deployment pattern (EVENT → Runtime/EnforcementGate → Witness → Arbiter).

**Authorization layer (ADR-020):**
- ~49.4KB of coded/verified auth modules (token engine, approval gate, identity federation, PDP, credential binding, retention, two-ledger evidence).

---

## 4. What's Missing / Gaps (Honest Assessment)

This matters for pricing and what you can promise InDA:

1. **Production readiness not proven** — independent reviews issued NO-GO; deployment summary claims "fully operational" but tests fail, health checks are fake, credentials embedded in config. A stabilization sprint is needed before any production claim.
2. **Authorization engine not deployed** — coded but not running; migration 005 not executed against live DB; 3 human decision gates pending (approval workflow config, retention periods, IdP choice).
3. **Continuity/Experience layer not built** — per the "Gated Self-Improvement" note (2026-06-05), the Experience layer is the genuine structural gap: outcome-feedback channel, generalization engine, Experience Ledger, compression-preserving-generalizations, and the glue loop are all missing/unbuilt. The Sovereignty Stack's 7th node (Reflection) exists but the cross-cycle transform does not.
4. **ADR 033–041 drafted** — missing pillars (identity federation, PDP, approval gate, retention, key management, observability/anomaly detection, incident response, disaster recovery, ADR governance) are now **Status: Accepted** (033–041).
5. **Security gaps** — secrets exposed in chat require rotation via credential owner; Grafana TLS, rate limiting, audit logging recommended for production.

**Net:** the product has real, valuable architecture (the governance engine, evidence chain, Witness tetrad, auth layer) but is **not production-proven**. This is a licensing asset, not a sold asset — you can license the architecture and the roadmap, but you cannot promise a turnkey production system yet.

---

## 5. Commercial Framing — Why Licensing Beats Lisa's Buyout

Lisa's proposal (InDA):
- You set a purchase price (NZD), mutually agreed.
- InDA acquires **full ownership** — source code, IP, commercial licensing rights.
- 50/50 revenue share on software packages sold to InDA-certified organizations.
- You receive 50% until the purchase price is paid in full; then InDA retains 100% of future revenue.
- Ongoing subcontracting: you install/configure/implement at each certified org; InDA covers fees, flights, accommodation, meals.
- Formalized via acquisition agreement + subcontractor agreement + confidentiality/non-replication.

**Why this is unfavorable to you:**

1. **Full ownership transfer = you lose the IP.** Once InDA owns the source code and licensing rights, they can scale/replicate without you. You get a one-time payment (via the 50% revenue share "payment plan") and nothing recurring. The moat — the governance engine, Witness tetrad, Experience Ledger — is transferred permanently.

2. **The 50/50 "until purchase price paid" is a buyout payment plan, not a license.** You'd be working to earn back a price you set yourself. After it's paid, InDA keeps 100% and you get nothing from future sales. That's a one-time sale dressed as recurring revenue — and it's unfavorable.

3. **Single-channel lock-in.** InDA is one distribution channel (its certification ecosystem). The software serves healthcare, finance, national security globally. A buyout locks you into one customer; a license opens multiple markets and keeps you in the value chain.

4. **The moat compounds per deployment.** Each sovereign deployment accrues its own experience (in-boundary, no-egress). Selling once transfers that compounding value to InDA permanently. A license keeps you earning from every deployment, forever.

**Your preferred model — licensing for recurring revenue:**
- You retain IP ownership (source code, governance engine, Witness, framework library).
- InDA (or any certified organization) pays a **recurring license fee** per deployment/seat to use the software.
- You can license to multiple customers/markets, not just InDA.
- Installation/implementation remains a separate subcontracting engagement (fees + travel + lodging) — Lisa's model already supports this, so keep it.

---

## 6. Counter-Proposal Structure (for Lisa)

Instead of purchase price + 50/50 revenue share, propose:

**A. Recurring license model:**
- Per-deployment license fee (NZD, recurring — annual or per certified organization).
- You retain full IP ownership; InDA gets a license to deploy/use within its certified ecosystem.
- Optional: tiered licensing (base / enterprise / sovereign) to scale with deployment size.

**B. Subcontracting retained (as Lisa proposed):**
- You as independent technical subcontractor for installation/config/implementation.
- InDA covers fees, flights, accommodation, meals, additional technical support.
- This is service revenue, separate from the license fee — keep it.

**C. Optional revenue share, but with ownership retained:**
- If InDA wants a revenue share on package sales, agree — but with you retaining ownership and the license being recurring, not a one-time buyout.
- The 50/50 "until purchase price paid" structure should be rejected — it's a buyout payment plan.

**D. Confidentiality/non-replication agreement:**
- Keep this (protects the software, InDA's framework, mutual interests) — it's compatible with a license model.

---

## 7. Negotiation Points (Your Ammunition)

1. **Value articulation:** AgencyOS is a governed, fail-closed compliance engine for AI agents in regulated environments. It enforces compliance at the data layer (not advisory code), with atomic ACID transactions, evidence capture, and a Witness tetrad for independent verification.

2. **The moat is recurring, not one-time:** The Experience Ledger accrues per deployment; each sovereign deployment earns its own moat. A license keeps you in the value chain; a buyout transfers it permanently.

3. **Multi-market potential:** Healthcare, finance, national security — global regulated environments. InDA is one channel. Don't lock into a single customer.

4. **IP retention:** You own the source code, the governance engine, the Witness tetrad, the framework library. Selling it means InDA can replicate without you. A license preserves your leverage.

5. **Honest maturity:** The architecture is real and valuable, but production readiness is not yet proven (NO-GO verdict, stabilization sprint needed). License the architecture + roadmap; don't promise a turnkey production system.

6. **The 50/50 "until purchase price paid" is a buyout payment plan:** Reject it. You'd be working to earn back a price you set, then InDA owns everything. A recurring license gives you revenue from day one, not a one-time buyout.

---

*Prepared from workspace review: `/c/Users/felix/Desktop/workspace/agencyos_agents` — README.md, PROJECT_INIT_11-29-2026.md, PROJECT_HANDOVER_PREP.md, SYSTEM_INVENTORY.md, MULTI_NODE_DEPLOYMENT.md, ADR_REGISTRY.md, DEPLOYMENT-REPORT.md, IMPLEMENTATION_SUMMARY.md, REGROUP_STATUS_2026-12-13.md, Roadmap_Status_Report_2026-12-13.md, benchmark_results.json, AgencyOS_Summary_of_2026-12-06_to_2026-12-07.md, VERITAS_AGENCYOS_OBEXGATE_Comparison.md, PROJECT_AGENT_HANDOVER.jd.md.*