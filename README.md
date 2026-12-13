# AgencyOS

**AI Operating System for AI Agents** — a governed, auditable compliance engine (v4.0.0) that coordinates AI agents through a canonical state machine, enforcing compliance at the data layer rather than merely advising via code.

---

## What it is

AgencyOS wraps every state mutation in a single atomic transaction, gated by mandatory compliance validation and evidence capture. **Fail-closed**: either the state is updated *and* proven, or nothing changes. Built for regulated environments (healthcare, finance, national security).

---

## Architecture — 8 application services + monitoring

| Service | Role |
|---|---|
| **RabbitMQ** | AMQP message broker / transport (exchanges, queues, routing keys) |
| **PostgreSQL / Supabase** | Canonical State Machine Model (CSMM) + evidence ledger (SSOT) |
| **Message Bus Client** | Publishes / consumes agent envelopes |
| **Runner Service** | Executes I/O (DB writes, external calls) via the message queue |
| **Trace Consumer** | Distributed tracing, correlation IDs, audit trail |
| **Knowledge Linker** | Rule/governance knowledge base + semantic search |
| **Intake Gateway** | Ingress gate (`message_type` → routing config) |
| **State Service RPC** | Atomic state mutation gate (`update_state`, `transition_state`, `get_state`) |

**Monitoring:** Prometheus + Grafana (health checks, dashboards).

---

## Core process flow

`Input → ComplianceValidator → EvidenceStore → StateService → State Commitment` — all inside one ACID transaction block. Failure at any step → rollback.

---

## Canonical State Machine (CSMM)

State transitions are governed by transition rules; each transition requires a Proof of Compliance artifact (`regulatory_articles_met`, `compliance_evidence_hash` SHA-256). See `documentation/ADR-001-state-machine-model.md`.

---

## Multi-node deployment

3-machine network on subnet `192.168.68.x`:

- **Machine #1** — MacBook Pro (primary orchestrator)
- **Machine #2 & #3** — compute PCs (agent models / inference)

Infrastructure: RabbitMQ + PostgreSQL via `docker-compose.yml`. Deploy script: `scripts/deploy-agencyos-system.sh`. Full strategy: `MULTI_NODE_DEPLOYMENT.md`; hardware inventory: `SYSTEM_INVENTORY.md`.

---

## Agent communication & authentication

- **Handoff protocol:** `docs/USAGE-AGENT-COMMUNICATION.md`
- **Authentication:** `docs/AI-AGENT-LOGIN-GUIDE.md` — agents require explicit username + password login (the "no login needed" assumption was wrong; auth is mandatory)
- **Onboarding:** `docs/ONBOARDING-GUIDE.md`

---

## Documentation map

- **`docs/`** — operational docs: onboarding, deployment report, login guide, agent-communication usage, seed data, service-architecture diagram (`.mmd`), ADRs (`docs/adrs/`), runbooks (`docs/runbooks/`), probes (`docs/tests/`), reports (`docs/reports/`)
- **`documentation/`** — canonical ADR set (001–010), `AgencyOS_Agents/` Obsidian vault (memory, onboarding, projects), `tools/` scripts
- **`documentation/AgencyOS_Agents/independent_review/`** — independent ADR reviews (incl. ADR-016 message routing configuration)

---

## ADRs

Canonical ADR numbering index: `documentation/ADR_REGISTRY.md`. ADR-001 = State Machine Model, ADR-002 = Service Runner, … ADR-010 = Universal Time / Migration Patterns. See the registry for collision resolution and canonical assignments.

---

## Version

**AgencyOS v4.0.0** — Compliance Engine. Generated 2026-12-12. Built on Qwen/local-LLM agent infrastructure.
