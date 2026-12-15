# AgencyOS Agent Communication & Usage Documentation

## Overview
This document describes how agents communicate with each other, what the user interface looks like, and usage patterns for interacting with the system. Authentication uses scoped users in RabbitMQ vhost `agencyos`: `isig_admin` (administrator), `pi.gemma`, `hobo.omni`, `bio.qwen-bit`, `bio.qwen-byte` (scoped, `.*` permissions).

---

## Table of Contents
1. [Agent-to-Agent Communication Protocol](#agent-to-agent-communication-protocol)
2. [User Interface Specification](#user-interface-specification)
3. [Usage Patterns & Workflows](#usage-patterns--workflows)
4. [System Architecture Summary](#system-architecture-summary)

---

## Agent-to-Agent Communication Protocol

### Execution Flow
The 7 InnerLight agents follow a defined execution sequence:

```
Product Steward → Architect (if structural) → Engineering → QA Tester → Runtime Truth Keeper → Distribution Packager (if packaging required)
```

### Execution Modes

| Mode | Description | When to Use |
|------|-------------|-------------|
| `full` | Run full role chain to closure | Complete task from start to finish |
| `lightweight` | Continue through downstream handoffs, stop after first decisive role completion | Partial work or incremental progress |
| `silent` | Follow lifecycle but suppress non-essential narration | Background processing or minimal output |

### Handoff Contract Schema

All inter-agent handoffs use the `role_handoff_schema`:

```yaml
signal: <type>
primary_owner: <role>
supporting_roles:
  - <role>
task_goal: <objective>
inputs:
  - <files / context>
constraints:
  - <rules>
stop_condition:
  - <completion condition>
handoff_to: <next role>
```

**Rule:** On the initial routing packet, `handoff_to` must exactly equal `primary_owner`.  
After a packet is created, execute the role named in `handoff_to` immediately in the same response.

### Canonical Signal Names
Use only these four signal types:
- `resolution` — Task completion or problem solved
- `implementation` — Code changes or configuration updates
- `structural_design` — Architecture or system design work
- `validation` — Testing, verification, or quality assurance

**Do not invent, derive, subclass, or vary signal names.**

---

## User Interface Specification

### Docker-Based Access (Current Deployment)

The current AgencyOS v4.0.0 deployment uses Docker containers with the following interface endpoints:

| Service | Port | Functionality |
|---------|------|---------------|
| **Intake Gateway** | 8080 | External event ingestion API, health checks (`/health`, `/ready`), metrics (`/metrics`) |
| **Prometheus** | 9090 | Metrics collection and visualization configuration |
| **Grafana** | 3000 | Dashboard visualization for system monitoring |

### Grafana Dashboards (Available at http://localhost:3000)

When accessing Grafana, you can view:
- **Health Status**: All 8 application services with liveness/readiness probes
- **Metrics Overview**: Request counts, error rates, response times per service
- **System Health**: RabbitMQ queue depths, PostgreSQL connection pool status
- **Audit Trail**: Trace consumer logs showing compliance event processing

### Prometheus Metrics (Available at http://localhost:9090)

Each service exposes metrics on `/metrics`:
```promql
# Service health
up{service="intake_gateway"} == 1
up{service="runner_service"} == 1
up{service="trace_consumer"} == 1

# Request counts (example)
http_requests_total{service="*", method="GET"}
```

### API Endpoints for External Integration

#### Intake Gateway API (Port 8080)

**POST /events** — Accept external events for ingestion
```json
{
  "event_type": "document_classification",
  "payload": {
    "document_id": "doc-12345",
    "classification": "financial-report",
    "metadata": {...}
  },
  "correlation_id": "uuid-here"
}
```

**GET /health** — Service health check
**GET /ready** — Service readiness probe  
**GET /metrics** — Prometheus metrics endpoint

---

## Usage Patterns & Workflows

### Pattern 1: Initial System Setup

```bash
# 1. Deploy all services
cd C:\Users\felix\Desktop\workspace\agencyos_agents\scripts
./deploy-agencyos-system.sh

# 2. Verify all 8 services are running
docker-compose ps --services

# 3. Access monitoring UIs
# Grafana: http://localhost:3000 (admin/agenciesec)
# Prometheus: http://localhost:9090
```

### Pattern 2: Sending Events to the System

```bash
# Send an event to Intake Gateway
curl -X POST http://localhost:8080/events \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "new-compliance-record",
    "payload": {...}
  }'
```

### Pattern 3: Monitoring System Health

```bash
# Check service status
docker-compose ps --services

# View logs for specific service
docker-compose logs runner_service
docker-compose logs trace_consumer
```

### Pattern 4: Agent Handoff Example

When a task requires multiple roles, the handoff follows this pattern:

**Initial Signal → Product Steward:**
```yaml
signal: resolution
primary_owner: product-steward
supporting_roles:
  - architect
task_goal: Classify incoming signal and assign to appropriate role
inputs:
  - signal-content.md
constraints:
  - Do not modify signal content
stop_condition: Classification complete, handoff_to specified
handoff_to: architect
```

**Architect executes structural design if needed:**
```yaml
signal: structural_design
primary_owner: architect
supporting_roles:
  - engineering
task_goal: Define system boundaries and authority contracts
inputs:
  - classification-report.md
constraints:
  - Reference ADR-001 through ADR-015 for state machine rules
stop_condition: Architecture decision documented
handoff_to: engineering
```

**Engineering implements the work:**
```yaml
signal: implementation
primary_owner: engineering
supporting_roles:
  - qa-tester
task_goal: Implement technical solution per architectural design
inputs:
  - architecture-decision.md
constraints:
  - Follow coding standards in src/ folder
stop_condition: Code committed, tests passing
handoff_to: qa-tester
```

### Pattern 5: Validation & Closure

**QA Tester validates:**
```yaml
signal: validation
primary_owner: qa-tester
supporting_roles:
  - runtime-truth-keeper
task_goal: Validate implementation against requirements
inputs:
  - implemented-code/
  - test-results/
constraints:
  - All tests must pass
  - No security vulnerabilities
stop_condition: Validation complete or blockers identified
handoff_to: runtime-truth-keeper
```

**Runtime Truth Keeper verifies:**
```yaml
signal: resolution
primary_owner: runtime-truth-keeper
task_goal: Verify truth claims and delivery state
inputs:
  - validation-report.md
constraints:
  - Cross-reference with canonical sources in raw/
stop_condition: Truth validated or contradictions identified
handoff_to: distribution-packager (if packaging required)
```

---

## System Architecture Summary

### Docker Compose Services (8 Application + 2 Infrastructure)

| Service | Function | Port | Health Endpoint |
|---------|----------|------|-----------------|
| **rabbitmq** | Message broker for decoupled communication | 5672/15672 | - |
| **supabase** | PostgreSQL database (Supabase) | 5432 | - |
| **message_bus_client** | Routes messages to topic queues | 8080 | /health:8080 |
| **runner_service** | Main agent execution engine | 8080 | /health:8080 |
| **trace_consumer** | Audit trail processing | 8080 | /health:8080 |
| **knowledge_linker** | Knowledge base operations | 8080 | /health:8080 |
| **intake_gateway** | External event ingestion API | 8080 | /health:8080, /events:8080 |
| **state_service_rpc** | State machine RPC interface | 8080 | /health:8080 |

### Message Flow Diagram

```
External System → [Intake Gateway API] → RabbitMQ Queue → Runner Service
                                           ↓
                              [Message Bus Client Routes to Topics]
                                           ↓
                              [State Service RPC → PostgreSQL]
                                           ↓
                              [Trace Consumer → Audit Trail Log]
                                           ↓
                              [Knowledge Linker → Semantic Search]

All services publish metrics → Prometheus → Grafana Visualization
```

### Key Architectural Patterns

1. **Decoupling Pattern (ADR-002)**: All services publish to RabbitMQ queues for loose coupling
2. **Transactional State Contract (ADR-009)**: Supabase provides transactional persistence via RPC
3. **Fail-Closed Security (ADR-015)**: Trace consumer validates message identity before processing
4. **Agent Topology Enforcement (ADR-016)**: Intake Gateway is single entry point for external messages
5. **Authorization Governance (ADR-020)**: Fail-closed authorization config — `APPROVERS`, `APPROVAL_RISK_THRESHOLD=3`, retention policy (authority 2555 days, audit 365 days), IDP=supabase, JWT 15-minute lifetime
6. **Health Check Hardening (Phase 3)**: All services expose /health and /ready endpoints

---

## Quick Reference Commands

```bash
# Start all services
cd scripts && ./deploy-agencyos-system.sh

# Stop all services
docker-compose -f docker-compose.yml down

# Check status
docker-compose ps --services

# View logs
docker-compose logs -f runner_service
docker-compose logs -f intake_gateway

# Access monitoring UIs
# Grafana: http://localhost:3000
# Prometheus: http://localhost:9090
```

---

*Generated for AgencyOS v4.0.0 Compliance Engine Documentation*  
*Last Updated: December 15, 2026 @ 04:51 UTC (Fresh deployment completed)*
