# AgencyOS Project Onboarding Summary

**Generated:** 2026-12-06  
**Root Directory:** `~/Desktop/workspace/agencyos_agents`  
**Shell:** Git Bash on Windows (use forward slashes)  
**Python venv:** `.agencyos_virtenv`

---

## 📋 Executive Summary

AgencyOS is an agent orchestration and compliance system with a transactional state management model. The infrastructure is healthy, core services are built, but several critical open items remain before production readiness. The system enforces **Transactional Atomicity**, **Fail-Closed Security**, and **Strict Boundary Enforcement** per ADR-015.

---

## 🏗️ Current Project Status

### ✅ Built & Verified (Tier 1)

#### Infrastructure
- **All 5 containers healthy**: RabbitMQ, Runner Service, Bus Client, Knowledge Linker, Supabase-connected services
- **Healthchecks fixed**: AMQP login checks for runner/bus client, TCP reachability for Supabase
- **Vhost recovered**: `ISIG_AgentGateway_v4` exists (volume wipe at 09:36 UTC cause unexplained)
- **Config cleaned**: `.env.example` has placeholders; live secrets need rotation before commit

#### Agent Messaging (`@atlas` path)
- **Built components**:
  - Responder service
  - Ping client  
  - Shared topology
  - Unbound-key test
- **Defects fixed**:
  - TTL enforcement: 10s on requests, 15s on replies (Kojie accepted)
  - Item 4 wording corrected to match actual behavior
- **Verification status**: QA PASS on all 6 `done_when` items

#### Provisioning (WQ-AGENT-PING-001-USERPROV)
- **Users created**: 4 scoped users with empty tags
- **Permissions verified**: All 4 users pass 7 checks in env mode
  - Publish only to `agents.direct`
  - Read-only on own reply queue
- **Credentials rotated**: 40-char passwords, no `$` or `#`
- **Admin access**: Only `isig_admin` has root vhost access

#### Governance & Architecture
- **Intake gate**: INTAKE-001 held, INTAKE-002 passed (both manual runs)
- **Audit decision**: Option D (broker-side audit capture with `user_id` enforcement) - Kojie acceptance pending
- **Documents available**:
  - Interface draft for external beings (blocked on unbuilt pieces)
  - Architecture diagram (built vs designed vs manual parts separated)

#### ADR Records (15 decisions in `memory/ADR_DESIGN/`)
- **Key ADRs**:
  - ADR-001: Axiomatic Engine Theme / State Machine Model
  - ADR-002: Agent Runner Service (PROPOSED vs Approved status conflict)
  - ADR-006: Mandatory Interaction Logging Receipt
  - ADR-007: System Implementation Signoff
  - ADR-015: Lessons Learned (Finalized/Mandatory Ruleset)

---

### 📁 Code Structure

#### `src/services/`
| File | Purpose |
|------|---------|
| `MessageBusClient.py` | RabbitMQ integration with retry logic |
| `ComplianceValidator.py` | Compliance validation with schema enforcement |
| `StateService.py` | Transactional state management (ACID) |
| `EvidenceStore.py` | Proof chain storage and justification |
| `KnowledgeLinker.py` | Supabase connection for knowledge data |
| `runner_service/` | Orchestrator logic |
| `agent_messaging/` | `@atlas` path: responder, ping client, topology |

#### `src/core/`
- Abstract data-access interfaces (DB gateway with transactional contract)

#### `tests/`
- **unit/**: Unit tests for individual services
- **integration/**: End-to-end service integration tests
- **performance/**: Load and stress testing
- **Top-level**: atlas TTL, audit trail, unbound-key routing tests

#### `scripts/`
- Health check runner
- Ping test tool
- Deploy-scoped-users script
- Verify-deployment checker
- Rollback utility
- Test runner

---

### 🔧 Contracts & Interfaces

**Single Source of Truth:** `src/contracts/agencyos_contracts.py`

```python
@dataclass(frozen=True)
class AgencyOSMessageEnvelope:
    envelope_version: str = "v1.0"
    message_id: str                          # Unique per message
    correlation_id: str                       # Transaction tracking
    from_service: str                         # Sender identity
    to_service: str                           # Intended recipient
    created_at: str
```

**Other contracts:** `ValidationReport`, `ProofAttachment`, `ProofReceipt`

---

### 📊 Known Issues & Open Items

| # | Issue | Status | Impact |
|---|-------|--------|--------|
| 1 | **Option D audit decision** - Awaits Kojie's acceptance | Blocker | High |
| 2 | **TTL change deployment** - No record that queue deletions/deploy ran | Medium | Medium |
| 3 | **Trace consumer & intake gate** - Not built | Blocker | High |
| 4 | **Service users use `isig_admin`** - Should use scoped users | Medium | Medium |
| 5 | **Secrets rotated?** - Exposed in chat, need rotation before commit | Security | High |
| 6 | **BlockingConnection deprecated** - Migration needed | Medium | Medium |
| 7 | **Independent review pending** - Most approvals are manual runs from one model family | Governance | High |

---

## ⚠️ Stale/Unverified Documents

| Path | Issue | Action |
|------|-------|--------|
| `README.md` | Claims React client prod-ready; doesn't match backend work | Ignore |
| `documentation/agencyos_phase_status_review.md` | Dated 2026-12-02, older than Dec 5-6 summary | Treat as stale |
| ADR numbers in `memory/ADR_DESIGN/` | ADR-001, 003, 004, 009, 010, 013 appear multiple times (drafts? conflicts?) | Check Status headers before citing |
| `docs/adrs/adr-002_agent_runner_service.md` vs `integration-guide.md` | ADR-002 says PROPOSED, MQ guide says Approved; envelope schema differs | Treat as unresolved |
| `docs/contracts/message-envelope.md` | Linked but file doesn't exist; code uses `src/contracts/agencyos_contracts.py` | Use code contracts |
| `docs/mq/adr/` | Directory referenced but doesn't exist | Ignore broken links |
| Root Docker docs (`DOCKER_README.md`, etc.) | Unreviewed, may conflict with compose files | Verify against actual compose |

---

## 🛡️ Security & Rules (Don't Touch Without Being Asked)

```
.env                    # Secrets - exposed earlier, needs rotation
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

## 🎯 Next Steps (Prioritized)

### 🔴 Critical (Must Address Before Production)

1. **Option D Audit Decision** - Get Kojie's acceptance/rejection of broker-side audit capture with `user_id` enforcement; prepare ADR amendment if needed

2. **Build Trace Consumer & Intake Gate** - These are architectural components that haven't been implemented yet

3. **Rotate Exposed Secrets** - Generate new credentials for any secrets exposed in chat before committing anything

4. **Independent Review** - Assign a different model family to review and approve remaining open items

### 🟡 High Priority (Should Complete Soon)

5. **Verify TTL Change Deployment** - Check if Mira's routing was actually executed; run queue deletions and redeploy if not done

6. **Migrate from `isig_admin` to Scoped Users** - Update all services currently using admin user

7. **Replace Deprecated `BlockingConnection`** - Modernize connection handling

### 🟢 Normal Priority (Good to Complete)

8. **Review ADR Status Conflicts** - Resolve duplicate ADR numbers and verify current status for each

9. **Verify Docker Compose vs Documentation** - Ensure Docker docs match actual compose files

10. **Fix Broken Links in Documentation** - Remove or update references to non-existent files

---

## 🔍 Quick Verification Commands

```bash
# Check container health
docker-compose ps

# List RabbitMQ queues
docker exec bunny_rabbit rabbitmqctl list_queues name messages consumers

# Verify scoped users exist
docker exec bunny_rabbit rabbitmqctl list_users | grep AGENT_

# Test @atlas TTL handling
pytest tests/test_agents_atlas_ttl.py -v

# Run all unit tests first (recommended)
pytest tests/unit/ -v

# Check integration tests
pytest tests/integration/ -v

# View health endpoint
curl http://localhost:8080/health  # If service exposes it
```

---

## 📚 Key References

- **ADR-015** (`memory/ADR_DESIGN/ADR-015_pi.gemma_LessonsLearned_Survey.md`) - Mandatory ruleset for all future work
- **`src/contracts/agencyos_contracts.py`** - Single source of truth for message schemas
- **`docs/mq/integration-guide.md`** - RabbitMQ integration patterns
- **`documentation/AgencyOS Summary of 2026-12-05 to 12-06.md`** - Current status source of truth

---

## ✍️ Ready Checklist (Before Executing Tasks)

- [ ] Read Tier 1 documents in full (Tier 1 table in AGENTS.md)
- [ ] List `src/services/` and `tests/` yourself (done above)
- [ ] Name the task's problem space and folder it lives in
- [ ] Note which docs you're treating as stale
- [ ] State one open item that could block the task

**Then report back: pass/fail per item, with evidence. Stop and wait for task confirmation.**

---

*This summary reflects the state as of 2026-12-06. Re-check against the Dec 5-6 summary if making major changes.*
