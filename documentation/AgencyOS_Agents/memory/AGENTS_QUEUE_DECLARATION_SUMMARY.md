# 🏗️ AGENCYOS AGENT PERSONA QUEUES - DECLARATION SUMMARY

**Date:** 2026-12-09  
**Status:** ✅ Infrastructure Ready | ⏳ Queues to be Declared  

---

## Current System Status

### ✅ What's Already Deployed:

| Component | Status | Details |
|-----------|--------|---------|
| **RabbitMQ Vhost** | ✅ `agencyos` created | Full namespace for AgencyOS |
| **Users & Auth** | ✅ 5 scoped users deployed | `admin_1796787645`, `pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte` |
| **Core Services** | ✅ All 3 running | Runner Service, Message Bus Client, Trace Consumer |
| **System Queues** | ✅ Operational | Compliance, trace events, intake events, atlas TTL queue |

---

## 🎯 Agent Persona Queue Declaration

### Core Orchestrators (3):
```yaml
@jaavis    # Team Lead / Operator - closeout boundaries, operator decisions
@athena    # Central Orchestrator / Strategist - cross-agency routing
@vera      # Compliance Auditor / Evidence Keeper - compliance validation
```

### Coordinators (8):
```yaml
@build-coordinator        # Build lifecycle coordination
@distribution-coordinator  # Distribution workflow orchestration
@operate-coordinator       # Operational readiness, runtime monitoring
@learning-coordinator      # Learning lifecycle management
@research-coordinator      # Research pipeline orchestration
```

### Specialists (12):
```yaml
@architect        # System design / architecture
@code-developer   # Implementation specialist
@security         # Threat analysis / security
@devops           # Infrastructure specialist
@audit            # Retrospective evidence checker
```

### Analysts & Support (9):
```yaml
@research-analyst     # Data analysis, insights generation
@market-intelligence  # Market research, intelligence gathering
@policy               # Policy definition / enforcement
@ethics-review        # Ethics compliance reviewer
@qa-testing           # Quality assurance specialist
@content-creation     # Content generation specialist
@community-manager    # Community engagement specialist
@data-pipeline        # Data engineering specialist
@knowledge-librarian  # Knowledge management specialist
```

### Performance & Optimization (4):
```yaml
@performance-optimization   # Performance tuning
@risk-assessment            # Risk evaluation, mitigation planning
@sales-enablement           # Sales materials enablement
@marketing-strategy        # Marketing planning, campaign strategy
```

### Innovation & Testing (3):
```yaml
@experimentation    # A/B testing, hypothesis validation
@idea-generator     # New idea generation, brainstorming
@analytics          # Analytics processing, metrics generation
```

### Customer Focus (1):
```yaml
@customer-insight   # Customer research, insight generation
```

**Total: 33 Agent Personas + System Queues**

---

## 📂 Files Created for Queue Declaration

| File | Purpose | Location |
|------|---------|----------|
| `routing_config.py` | Centralized routing configuration (ADR-016) | `/src/services/` |
| `topology.py` | Updated with all agent queue definitions | `/src/services/agent_messaging/` |
| `startup_queue_creator.py` | Startup script to declare queues at boot | `/src/services/agent_messaging/` |
| `deploy_agent_queues.sh` | Deployment script for manual queue declaration | `/scripts/` |

### Responder Services Created:

| File | Agent | Purpose |
|------|-------|---------|
| `jaavis_responder.py` | @jaavis | Team lead ping-pong handler |
| `athena_responder.py` | @athena | Central orchestrator handler |
| `responder_template.py` | Template | Pattern for all other agents |

---

## 🚀 Next Steps

### Option 1: Manual Declaration (Recommended)

```bash
# Run queue declaration script
cd C:/Users/felix/Desktop/workspace/agencyos_agents
./scripts/deploy_agent_queues.sh agent_runner_rabbitmq
```

This will:
1. Connect to RabbitMQ `agent_runner_rabbitmq` container
2. Declare all 33 agent persona queues
3. Bind each queue to `agents.direct` exchange with proper routing keys

### Option 2: Automated at Startup

Add startup_queue_creator.py to the Docker container entrypoint:

```yaml
# In docker-compose.yml under services.rabbitmq.command:
- python /src/services/agent_messaging/startup_queue_creator.py
```

This will automatically declare queues whenever RabbitMQ restarts.

---

## 📊 Queue Structure After Declaration

```
📦 agents.direct (direct exchange)
├── agents.jaavis                 → @jaavis queue
├── agents.athena                 → @athena queue
├── agents.vera                   → @vera queue
├── agents.build.coord            → @build-coordinator queue
├── agents.distribution.coord     → @distribution-coordinator queue
├── ... (30 more agent queues)
```

Each queue has:
- ✅ Durable messaging (survives broker restarts)
- ✅ 5-minute TTL with dead-letter routing
- ✅ Bound to `agents.direct` exchange
- ✅ Configurable for fail-closed access control (ADR-015)

---

## 🔗 Agent-to-Agent Communication Pattern

Once queues are declared and responders are running:

```python
# Publisher sends ping to @jaavis
client.publish_message(
    exchange="agents.direct",
    routing_key="agents.jaavis",
    body=json.dumps({
        "correlation_id": "uuid-123",
        "to_handle": "@jaavis",
        "from_handle": "@architect",
        "type": "ping",
        "timestamp": datetime.now().isoformat(),
        "payload": {"action": "design_review", "data": {...}}
    })
)

# @jaavis responder receives, validates, and replies via reply_to queue
```

**Pattern:** One message in → Validate → Pong response out → Dead letter on error (ADR-017 pattern)

---

## ✅ Deployment Checklist

- [x] RabbitMQ vhost `agencyos` created
- [x] All 5 scoped users deployed with credentials
- [x] Core services running (runner, message-bus, trace-consumer)
- [ ] **Agent persona queues declared** ← THIS STEP
- [ ] Agent responder services started (@jaavis, @athena, etc.)
- [ ] ADR compliance verified (ADR-002, ADR-016, ADR-017)

---

## 📖 References

- **ADR-002**: Decoupling Pattern - Message broker for all communication
- **ADR-016**: RabbitMQ Topology Configuration - Declarative routing keys
- **ADR-017**: Transactional Outbox - Message publishing pattern with DLQ

---

**Report Generated:** 2026-12-09  
**Deployment Status:** ⏳ Awaiting queue declaration
