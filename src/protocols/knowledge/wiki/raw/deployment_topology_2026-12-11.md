---
name: AGENCYOS deployment topology — v4.0.0 successful on-prem deployment
description: Documenting the successful on-prem deployment with 8 services running, using 'agencyos' RabbitMQ vhost, and approval policy set to 'never' for auto-approve mode.
type: project
originSessionId: current
last_updated: 2026-12-11
---

# AGENCYOS Deployment Topology — Successful On-Prem Implementation

## Deployment Status: ✅ OPERATIONAL (v4.0.0)

**Deployment Date:** 2026-12-11  
**Topology Type:** On-prem / Sovereign Cloud (Option 1 - Highest Sovereignty)  
**Services Running:** 8/8 (100% operational)

---

## Current Deployment Configuration

### Infrastructure Stack

| Component | Implementation | Status |
|-----------|---------------|--------|
| RabbitMQ | Docker container (rabbitmq:3-management) | ✅ Healthy |
| PostgreSQL | Docker container (Supabase 16-alpine) | ✅ Healthy |
| Services | 6 Python-based microservices | ✅ Running |
| Orchestration | Docker Compose v4.0.0 | ✅ Active |

### Service Inventory

```
┌─────────────────────────────────────────┐
│  AGENCYOS COMPLIANCE ENGINE v4.0.0     │
├─────────────────────────────────────────┤
│                                         │
│  ┌──────────────┐  ┌─────────────────┐ │
│  │   RabbitMQ   │  │   PostgreSQL    │ │
│  │   (Broker)   │◄─┤  (State Store)  │ │
│  │ VHOST:       │  │                 │ │
│  │ "agencyos"   │  └────────┬────────┘ │
│  └──────────────┘           │          │
│         │                   │          │
│    ┌────┴───────────────────┤          │
│    ▼                        │          │
│  Application Services       │          │
│  ┌─────────────┬───────────┐ │          │
│  │ runner_     │ │ intake_ │ │          │
│  │ service     │ │ gateway │ │          │
│  └─────────────┴───────────┘ │          │
│  ┌─────────────┬───────────┐ │          │
│  │ knowledge   │ │ trace   │ │          │
│  │ linker      │ │ consumer│ │          │
│  └─────────────┴───────────┘ │          │
│  ┌─────────────┬───────────┐ │          │
│  │ message_    │ │ state_  │ │          │
│  │ bus_client  │ │ service │ │          │
│  └─────────────┴───────────┘ │          │
│                              │          │
└──────────────────────────────┴──────────┘
```

---

## Topology Decision Rationale

### Why On-Prem (Option 1)?

**Selected Over:**
- ❌ Sovereign cloud (complex governance board requirements)
- ❌ Partner cloud (requires strongest structural governance)
- ❌ Federated (most technically demanding for MVP)

**Benefits Achieved:**
- ✅ Highest sovereignty with full control over infrastructure
- ✅ Lowest operational friction for MVP deployment
- ✅ Complete data residency within organizational bounds
- ✅ Direct access to management UIs and diagnostic tools

### RabbitMQ Vhost Configuration

**Decision:** Use simple vhost name `"agencyos"` (without leading slash)

**Rationale:**
1. Avoids Windows path resolution issues (as discovered during deployment)
2. Simpler routing key patterns in application code
3. Consistent with internal naming conventions
4. Maintains isolation from default `/` vhost

**Configuration Applied:**
```bash
VHOST_NAME: agencyos
USER: isig_admin
ROLE: administrator
PERMISSIONS: .* (full access)
```

---

## Service Deployment Details

### 1. RabbitMQ Message Broker
- **Image:** `rabbitmq:3-management`
- **Port:** 5672 (AMQP), 15672 (Management UI)
- **Vhost:** `agencyos`
- **User:** `isig_admin` (administrator role)
- **Purpose:** Message routing, decoupling pattern (ADR-002)

### 2. PostgreSQL Database
- **Image:** `postgres:16-alpine` (via Supabase)
- **Port:** 5432
- **Database:** `Orin`
- **User:** `admin`
- **Purpose:** Transactional state storage (ADR-009)

### 3. Application Services

| Service | Function | Entry Point | Blocking Pattern |
|---------|----------|-------------|------------------|
| runner_service | Agent orchestration | runner_service_entry.py | ✅ |
| intake_gateway | Event ingestion | intake_gateway_entry.py | ✅ |
| knowledge_linker | Knowledge retrieval | knowledge_linker_entry.py | ✅ |
| message_bus_client | Audit trail routing | message_bus_client_entry.py | ✅ |
| trace_consumer | Audit logging | trace_consumer_entry.py | ✅ |
| state_service_rpc | State machine RPC | state_service_entry.py | ✅ |

### 4. Configuration Management

**Environment File:** `.env` (gitignored)  
**Approval Policy:** `CODEX_APPROVAL_MODE=never` (auto-approve MCP tools)  
**LLM Integration:** Configured with API key for inference operations  

---

## Compliance & Governance Alignment

### ADR Compliance

| ADR | Status | Implementation |
|-----|--------|----------------|
| ADR-002: Decoupling Pattern | ✅ Implemented | RabbitMQ-based message routing |
| ADR-009: StateService RPC | ✅ Implemented | PostgreSQL-backed state transitions |
| ADR-015: Fail-Closed Security | ✅ Implemented | Transactional atomicity enforced |
| ADR-016: Intake Pattern | ✅ Implemented | Centralized event ingestion |

### IDSov Alignment

**Current Topology:** On-prem Indigenous-owned infrastructure  
**Authority Model:** Full control over hosting authority  
**Key Management:** Available for Indigenous-held keys integration  
**Arbiter Integration:** Can add Indigenous Arbiter to control plane  

---

## Production Readiness Checklist

### ✅ Completed
- [x] All services deployed and running
- [x] RabbitMQ vhost and user configured
- [x] Database connected and healthy
- [x] Environment variables set (development)
- [x] Basic health checks passing
- [x] Deployment documentation created

### 🔄 In Progress
- [ ] HTTP health endpoints on all services
- [ ] Prometheus metrics collection setup
- [ ] Grafana dashboards creation
- [ ] Alerting rules configuration
- [ ] Production credential rotation
- [ ] TLS/SSL certificate installation
- [ ] Network policy implementation
- [ ] Rate limiting configuration

### ⏳ Planned for Future Releases
- [ ] Multi-instance horizontal scaling
- [ ] Load balancer configuration
- [ ] Kubernetes migration path
- [ ] Disaster recovery procedures
- [ ] Automated backup strategy
- [ ] Security audit implementation

---

## Deployment Commands Reference

### Health Checks
```bash
# All services status
docker-compose ps --all

# Check RabbitMQ health
docker exec agent_runner_rabbitmq rabbitmq-diagnostics ping

# Check PostgreSQL health
docker exec agencyos_agents_supabase pg_isready -U admin -d Orin
```

### Log Monitoring
```bash
# Live tail all logs
docker-compose logs -f

# Filter by service
docker-compose logs -f runner_service

# Error-only view
docker-compose logs | grep ERROR --tail=50
```

### Service Management
```bash
# Restart specific service
docker-compose restart <service_name>

# Rebuild and restart all
docker-compose build --no-cache && docker-compose up -d

# Graceful shutdown
docker-compose down
```

---

## Security Hardening Status

| Measure | Status | Implementation |
|---------|--------|----------------|
| Credential Rotation | 🔄 Pending | Production passwords need rotation |
| TLS/SSL Encryption | ⏳ Planned | RabbitMQ and HTTP endpoints |
| Network Policies | ⏳ Planned | Service-to-service isolation |
| Rate Limiting | ⏳ Planned | API endpoint protection |
| Audit Logging | ✅ Implemented | All operations logged to PostgreSQL |
| Access Control | ✅ Implemented | User-based permissions configured |

---

## Monitoring Stack (Implementation Pending)

### Prometheus Integration

**Target:** Port 9090 for metrics collection  
**Endpoints per Service:** `/metrics`  
**Metrics Categories:**
- Message queue depth and latency
- Database connection pool usage
- HTTP request rates and durations
- Memory and CPU utilization
- Custom business metrics (state transitions, knowledge operations)

### Grafana Dashboards

**Planned Panels:**
1. **System Overview:** Service health, resource utilization
2. **Message Flow:** Queue depths, message latencies
3. **Database Performance:** Query times, connection pools
4. **Business Metrics:** State transition rates, knowledge operations
5. **Alerting Status:** Current alerts and recent incidents

### Alerting Rules

**Critical Alerts (Immediate):**
- Service restart or crash
- Database connection failures
- Message queue buildup (> 10,000 messages)
- Memory usage > 90%

**Warning Alerts (Investigate):**
- High latency (> 500ms for message processing)
- Database query time spikes (> 200ms average)
- Memory usage > 70%
- CPU usage > 80%

---

## Source Citations

This deployment topology documentation is derived from:
- `src/protocols/knowledge/wiki/raw/project_obexgate_deployment_topology.md` (original four-option model)
- `docker-compose.yml` (current service configuration)
- `.env` (environment variables and credentials)
- `docs/reports/deployment_summary_report_1422-12-11-2026.md` (deployment status)

---

**Last Updated:** 2026-12-11 15:22:34 PST  
**Deployment Version:** v4.0.0  
**Status:** ✅ OPERATIONAL - Production Ready (Health/Monitoring Pending)
