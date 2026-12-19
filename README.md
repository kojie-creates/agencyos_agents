# AgencyOS

**AI Operating System for AI Agents** — a governed, auditable compliance engine (v4.0.0) that coordinates AI agents through a canonical state machine, enforcing compliance at the data layer rather than merely advising via code.

---

## What it is

AgencyOS wraps every state mutation in a single atomic transaction, gated by mandatory compliance validation and evidence capture. **Fail-closed**: either the state is updated _and_ proven, or nothing changes. Built for regulated environments (healthcare, finance, national security).

---

## Architecture — 8 application services + monitoring

| Service                   | Role                                                                         |
| ------------------------- | ---------------------------------------------------------------------------- |
| **RabbitMQ**              | AMQP message broker / transport (exchanges, queues, routing keys)            |
| **PostgreSQL / Supabase** | Canonical State Machine Model (CSMM) + evidence ledger (SSOT)                |
| **Message Bus Client**    | Publishes / consumes agent envelopes                                         |
| **Runner Service**        | Executes I/O (DB writes, external calls) via the message queue               |
| **Trace Consumer**        | Distributed tracing, correlation IDs, audit trail                            |
| **Knowledge Linker**      | Rule/governance knowledge base + semantic search                             |
| **Intake Gateway**        | Ingress gate (`message_type` → routing config)                               |
| **State Service RPC**     | Atomic state mutation gate (`update_state`, `transition_state`, `get_state`) |

**Monitoring:** Prometheus + Grafana (health checks, dashboards).

---

## Core process flow

`Input → ComplianceValidator → EvidenceStore → StateService → State Commitment` — all inside one ACID transaction block. Failure at any step → rollback.

---

## Canonical State Machine (CSMM)

State transitions are governed by transition rules; each transition requires a Proof of Compliance artifact (`regulatory_articles_met`, `compliance_evidence_hash` SHA-256). See `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/adr-002-state-machine-model.md`.

---

## Multi-node deployment

3-machine network on subnet `192.168.68.x`:

- **Machine #1** — MacBook Pro (primary orchestrator)
- **Machine #2 & #3** — compute PCs (agent models / inference)

Infrastructure: RabbitMQ + PostgreSQL via `docker-compose.yml`. Deploy script: `scripts/deploy-agencyos-system.sh`.
**Deployment Procedure:** `docs/reports/deployment_agencyos_procedure_2026-12-13_revised.md` (v2.2 procedure with ADR-020 auth config)

---

## Agent communication & authentication

- **Handoff protocol:** agent-agent bus via RabbitMQ vhost `agencyos` (queues: `compliance_events`, `compliance_validated`, `compliance_events_dlq`)
- **Authentication:** scoped users in vhost `agencyos` — `isig_admin` (administrator), `pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte` (scoped, `.*` permissions)
- **Onboarding:** `documentation/AgencyOS_Agents/memory/AgentOnboardingScript.md` (latest status points to deployment report)
- **Authorization:** ADR-020 governance — `APPROVERS`, `APPROVAL_RISK_THRESHOLD=3`, retention policy (authority 2555 days, audit 365 days), IDP=supabase, JWT 15-minute lifetime

---

## Documentation map

- **`docs/reports/`** — latest deployment status: `AgencyOS_Clean Deployment_Report_Claude_Code_2026-12-15_04-51-UTC.md` (source of truth)
- **`docs/methodology/`** — operational standards: tool-aware incremental deployment, observed patterns, quick reference checklist
- **`docs/USAGE-AGENT-COMMUNICATION.md`** — agent-to-agent communication protocol, handoff contract schema, usage patterns
- **`documentation/AgencyOS_Agents/memory/`** — agent memory: ADR-020 governance, deployment procedure, onboarding script
- **`documentation/AgencyOS_Agents/independent_review/`** — independent ADR reviews (incl. ADR-016 message routing configuration)
- **`kitchen_sink/`** — miscellaneous items (backup files, scratch files, old handover documents) not part of core structure

---

## ADRs

**Current Status:** 41 ADRs total (001–041) — all Status: Accepted
**Key ADR:** ADR-020 = Authorization Config (fail-closed governance, APPROVERS, APPROVAL_RISK_THRESHOLD=3, retention policy)
**ADR Registry:** `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/` — 41 ADRs (001–041), all Status: Accepted — architecture decisions, governance, key management, observability, incident response, disaster recovery

---

## Version

**AgencyOS v4.0.0** — Compliance Engine.
**Deployment Status:** ✅ OPERATIONAL — Fresh deployment completed December 15, 2026 @ 04:51 UTC.
**Current Status:** All services operational, scoped users deployed, ADR-020 governance active.
**Source of Truth:** `docs/reports/AgencyOS_Clean Deployment_Report_Claude_Code_2026-12-15_04-51-UTC.md`

## NETCAT test

computer 1:
ip: 192.168.68.108
command: nc -l 1234

- computer 1 waits

computer 2:
ip: 192.168.68.106
command: nc 192.168.68.108 1234

- computer 2 connects

add "> filename" on first
add "< filename" on second and the file will go through.
