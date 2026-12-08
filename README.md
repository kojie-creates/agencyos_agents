# AgencyOS :: Agent Orchestration & Compliance System

**created_at:** 2026-12-06T18:35:00Z  # ISO 8601 timestamp for governance tracking
**Status:** 🟢 **Infrastructure Healthy.** All containers running with healthchecks. Core services built and verified.
**Last Updated:** December 6, 2026 (Afternoon Session)  
**Source of Truth:** [`documentation/AgencyOS Summary of 2026-12-05 to 12-06.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS%20Summary%20of%202026-12-05%20to%2012-06.md)  
**Onboarding:** [`documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md)

> ⚠️ **This README has been updated from the outdated React client prototype description.** The system is now a backend agent orchestration platform with transactional state management.

---

## 🎯 Purpose

AgencyOS is an **agent orchestration and compliance system** that manages multi-agent workflows, enforces governance rules, and maintains audit trails for regulatory compliance. It implements:
- **Transactional Atomicity** — All state changes within ACID-compliant database transactions
- **Fail-Closed Security** — Every failure forces rollback, never "fail open"
- **Strict Boundary Enforcement** — Clear ownership split between orchestrator and state guardian

---

## 📋 MANDATORY ONBOARDING (Read This First!)

Before executing ANY task or reviewing code:

1. **[Read AGENT_ONBOARDING.md](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md)** — Mandatory pre-task checklist and verification steps
2. **Review the [Agent Skills Lifecycle Sequence](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/using_skills.md)** — Follow interview-me → spec-driven-development → planning → implementation → testing sequence
3. **Verify current project state** — Read Tier 1 docs in `documentation/AgencyOS_Agents/memory/`

> ❗ **Do not proceed with tasks until the AGENT_ONBOARDING.md checklist passes.**

---

## 🏗️ Architecture Overview

### Core Principles (Per ADR-015)
```
┌─────────────────────────────────────────────────────────────┐
│                    AGENCYOS ARCHITECTURE                      │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  [Agent Messaging] ───→ [RabbitMQ Broker] ───→ [State Service] │
│        (@atlas)                 (ISIG_AgentGateway_v4)       (ACID DB) │
│         ↓                                                       │
│  [Compliance Validator] ──→ [Evidence Store] ──→ [Audit Trail] │
│                                                               │
└─────────────────────────────────────────────────────────────┘

Rules: Transactional Atomicity | Fail-Closed Security | Strict Boundary Enforcement
```

---

## 📂 Project Structure

### Core Services (`src/services/`)
| Directory | Purpose | Status |
|-----------|---------|--------|
| `agent_messaging/` | `@atlas` path: responder, ping client, topology, unbound-key test | ✅ Built |
| `compliance_engine/` | Compliance validation with schema enforcement | ✅ Built |
| `evidence_store_service.py` | Proof chain storage and justification | ✅ Built |
| `knowledge_linker_entry.py` | Supabase connection for knowledge data | ✅ Built |
| `message_bus_client_entry.py` | RabbitMQ integration with retry logic | ✅ Built |
| `runner_service/` | Orchestrator logic | ✅ Built |

### Core Interfaces (`src/core/`)
- Abstract data-access interfaces (DB gateway with transactional contract)

### Contracts (`src/contracts/`)
- **Single Source of Truth:** [`agencyos_contracts.py`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/src/contracts/agencyos_contracts.py)
- Contains `AgencyOSMessageEnvelope` and other message schemas used by all services

### Tests (`tests/`)
| Directory | Purpose |
|-----------|---------|
| `unit/` | Unit tests for individual services |
| `integration/` | End-to-end service integration tests |
| `performance/` | Load and stress testing |
| Top-level: | Atlas TTL, audit trail, unbound-key routing tests |

### Scripts (`scripts/`)
- Health check runner
- Ping test tool
- Deploy-scoped-users script
- Verify-deployment checker
- Rollback utility

---

## 🔍 Infrastructure Status

All 5 containers healthy with real healthchecks:

| Component | Status | Healthcheck |
|-----------|--------|-------------|
| RabbitMQ / AMQP | ✅ Running | Login check for runner and bus client |
| Knowledge Linker / Supabase | ✅ Connected | TCP reachability check |
| Runner Service | ✅ Healthy | AMQP login verification |
| Message Bus Client | ✅ Healthy | AMQP login verification |
| Orchestrator | ✅ Healthy | Standard HTTP healthcheck |

**Vhost:** `ISIG_AgentGateway_v4` (recovered from earlier wipe)  
**Config:** `.env.example` contains placeholders only; live secrets need rotation before commit

---

## 🔴 Critical Open Items (Priority Order)

### ✅ RESOLVED
- **Option D audit decision** — Accepted and approved by Kojie @ 6:24PM Los Angeles 12/6/2026. ADR amendment recorded.

### 🟠 HIGH — SHOULD COMPLETE SOON
| Item | Impact | Action Required |
|------|--------|-----------------|
| Trace consumer and intake gate not built | High | Build these architectural components before production |
| Secrets exposed in chat need rotation | 🔴 Security | Generate new credentials before ANY commit |
| TTL change deployment has no record of running | Medium | Check logs/metrics; run deployment if not done |
| Services still use `isig_admin` instead of scoped users | Medium | Update all services currently using admin user |
| Migrate off deprecated `BlockingConnection` | Medium | Modernize connection handling |

### 🟢 NORMAL — GOOD TO COMPLETE
- Run independent review (different model family for pending approvals)
- Resolve duplicate ADR numbers and clarify drafts vs final
- Fix broken documentation links

### 🟠 HIGH — SHOULD COMPLETE SOON
- Verify TTL change deployment (check logs/metrics, not shell output)
- Services still use `isig_admin` instead of scoped users
- Migrate off deprecated `BlockingConnection`

### 🟢 NORMAL — GOOD TO COMPLETE
- Resolve duplicate ADR numbers and clarify drafts vs final
- Fix broken documentation links
- Run independent review (different model family for pending approvals)

> Re-check this list against the Dec 5-6 summary. It may be out of date.

---

## 📖 Documentation Links

| Document | Purpose |
|----------|---------|
| [`AGENT_ONBOARDING.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md) | **Mandatory pre-task checklist** — read before ANY task |
| [`documentation/AgencyOS Summary of 2026-12-05 to 12-06.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS%20Summary%20of%202026-12-05%20to%2012-06.md) | Current status source of truth |
| [`ADR-015`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/memory/ADR_DESIGN/ADR-015_pi.gemma_LessonsLearned_Survey.md) | Mandatory ruleset (transactional atomicity, fail-closed, dependency injection) |
| [`using_skills.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/using_skills.md) | Agent Skills lifecycle sequence |
| [`src/contracts/agencyos_contracts.py`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/src/contracts/agencyos_contracts.py) | Message schemas (single source of truth) |

---

## 🔒 Security Rules (DON'T TOUCH Without Permission)

```
.env                    # Secrets — exposed earlier, needs rotation
node_modules/          # Dependencies
.agencyos_virtenv/     # Virtual environment  
__pycache__/           # Python bytecode
.pycache/              # Python bytecode
src/services/deprecated/ # Legacy code
jan-app-data/          # Local model data
llamacpp/              # Local model tooling
assistants/            # Local assistant configs
threads/               # Conversation state
agent-workspace/threads/  # Workspace conversation state
```

---

## 🧪 Verification Commands (Ready-to-Run)

```bash
# Check container health
docker-compose ps

# List RabbitMQ queues (verify TTL change deployment)
docker exec bunny_rabbit rabbitmqctl list_queues name messages consumers

# Verify scoped users exist
docker exec bunny_rabbit rabbitmqctl list_users | grep AGENT_

# Test @atlas TTL handling
pytest tests/test_agents_atlas_ttl.py -v

# Run unit tests (recommended first)
pytest tests/unit/ -v

# Check integration tests
pytest tests/integration/ -v
```

---

## ⚠️ Known Documentation Issues

- **`README.md` (this file)**: This description was outdated — updated December 6, 2026 to reflect current backend architecture
- **Stale documents**: See `AGENT_ONBOARDING.md` → "Treat as Stale or Unverified" section for full list

---

## 🚀 Quick Start (For Developers)

### Prerequisites
- Git Bash on Windows
- Python venv at `.agencyos_virtenv`
- RabbitMQ broker running in Docker

### Local Development
```bash
# Activate virtual environment
source .agencyos_virtenv/Scripts/activate

# Install dependencies (if needed)
pip install -r requirements.txt

# Run tests first (recommended)
pytest tests/unit/ -v

# Start services with Docker Compose
docker-compose up -d
```

---

## 📊 Cross-Model Insights

This project has been reviewed by multiple model families. Analysis showed:
- **Qwen reports** are more actionable for execution (include verification commands, security rules)
- **Gemma reports** provide good high-level summaries for stakeholders
- **Best practice**: Use Qwen's structured format for day-to-day work; Gemma's bullets for stakeholder updates

See [`documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md`](file:///C:/Users/felix/Desktop/workspace/agencyos_agents/documentation/AgencyOS_Agents/onboarding/AGENT_ONBOARDING.md) → "Cross-Model Insights" section for full comparison.

---

**Last Updated:** December 6, 2026  
**Maintained By:** pi harness agent (cross-model verified with Gemma analysis)  
**Next Review:** When any open item is resolved or architecture changes significantly
