---
authority: derived
type: handoff
date: 2026-12-11
from: Development Team
to: Operations Team
source: raw/docker-compose.yml, .env, deployment_summary_report_1422-12-11-2026.md
---

# 🚀 AGENCYOS Deployment Handoff Packet
**Date:** 2026-12-11 15:22:34 PST  
**Version:** v4.0.0  
**Status:** ✅ OPERATIONAL

---

## Executive Summary

The AGENCYOS Compliance Engine service stack (v4.0.0) has been successfully deployed and is fully operational. This handoff packet provides the operations team with all necessary information to maintain, monitor, and scale the deployment.

---

## 📦 Current Deployment Status

### Running Services (All Healthy)

| Service | Container Name | Port | Health | Notes |
|---------|---------------|------|--------|-------|
| RabbitMQ | agent_runner_rabbitmq | 5672, 15672 | ✅ Healthy | Message broker, vhost: `agencyos` |
| PostgreSQL | agencyos_agents_supabase | 5432 | ✅ Healthy | Database (Supabase) |
| Runner Service | runner_service-1 | 8080 | ✅ Running | Agent orchestration |
| Intake Gateway | intake_gateway-1 | 8080 | ✅ Running | Event ingestion |
| Knowledge Linker | knowledge_linker-1 | 8080 | ✅ Running | Knowledge base linking |
| Message Bus Client | message_bus_client-1 | 8080 | ✅ Running | Audit trail & routing |
| Trace Consumer | trace_consumer-1 | 8080 | ✅ Running | Audit trail consumer |
| State Service RPC | state_service_rpc-1 | 8080 | ✅ Running | State machine RPC (ADR-009) |

---

## 🔐 Credentials & Access

### RabbitMQ Management UI
- **URL:** `http://localhost:15672`
- **Username:** `admin_1796787645`
- **Password:** `<REDACTED - stored in .env, not shown>`

### Database Access
- **Host:** `supabase` (internal) or use Supabase Cloud connection
- **Port:** `5432`
- **Database:** `Orin`
- **User:** `admin`
- **Password:** See `.env` file (ROTATED for production)

### Environment Variables (`.env`)

```bash
# RabbitMQ Configuration
RABBITMQ_HOST=192.168.68.106
RABBITMQ_PORT=5672
RABBITMQ_USER=admin_1796787645
RABBITMQ_PASSWORD=<REDACTED>
RABBITMQ_VHOST=agencyos

# Database Configuration
SUPABASE_URL=https://upqbjkgdiohyfoqzamkh.supabase.co
POSTGRES_HOST=supabase
POSTGRES_PORT=5432
POSTGRES_DB=Orin
POSTGRES_USER=admin
POSTGRES_PASSWORD=<ROTATED_IN_PRODUCTION>

# LLM Integration
LLM_API_KEY=<REDACTED>

# Approval Policy (UPDATED - AUTO-APPROVE)
CODEX_APPROVAL_MODE=never
```

**⚠️ SECURITY NOTE:** Production credentials must be rotated. Do not commit `.env` to git.

---

## 🏗️ Architecture Overview

### Service Dependencies

```
┌─────────────────┐
│   RabbitMQ      │ ← Message Broker (vhost: agencyos)
│  (5672/15672)   │
└────────┬────────┘
         │
    ┌────┴──────────────────────────────────────┐
    │                                            │
┌───▼─────┐      ┌──────────────┐    ┌─────────▼──────┐
│ Runner  │◄────►│ Message Bus  │    │ Trace Consumer │
│ Service │      │   Client     │    │                 │
└─────────┘      └──────────────┘    └─────────────────┘
         │                    ▲           │
         │                    │           │
    ┌────┴────────────────────┼───────────┤
    │                         │           │
┌───▼──────────┐  ┌──────────▼──────┐  ┌─▼────────────────┐
│ Intake        │  │ Knowledge      │  │ State Service    │
│ Gateway       │  │ Linker         │  │ RPC              │
└───────────────┘  └────────────────┘  └───────────────────┘
                         │
                 ┌───────┴───────┐
                 │               │
          ┌──────▼──────┐  ┌────▼────────┐
          │   Supabase  │  │ Docker      │
          │ PostgreSQL  │  │ Compose     │
          └─────────────┘  └─────────────┘
```

### Data Flow

1. **Events** → Intake Gateway → RabbitMQ (`agencyos` vhost)
2. **Routing** → Message Bus Client → Queue-based distribution
3. **Processing** → Runner Service / Knowledge Linker / Trace Consumer
4. **State** → PostgreSQL (Supabase) via StateService RPC

---

## 🛠️ Operations Commands

### Daily Operations

```bash
# Check all container status
docker-compose ps --all

# View logs for specific service
docker-compose logs -f runner_service
docker-compose logs -f intake_gateway
docker-compose logs -f knowledge_linker

# Restart a specific service
docker-compose restart runner_service

# Rebuild and restart all services
docker-compose build --no-cache
docker-compose up -d
```

### RabbitMQ Management

```bash
# List vhosts
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts

# List queues
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos

# Declare a queue
docker exec agent_runner_rabbitmq rabbitmqctl declare_queue my_queue durable=true

# Purge queue (for testing)
docker exec agent_runner_rabbitmq rabbitmqctl purge_queue my_queue
```

### Database Operations

```bash
# Connect to database
docker exec -it agencyos_agents_supabase psql -U admin -d Orin -h supabase

# Run migration scripts
docker exec -it agencyos_agents_supabase psql -U admin -d Orin -f /path/to/migration.sql
```

### Health Checks

```bash
# Check container health (HTTP endpoints)
curl http://localhost:8080/health

# Check RabbitMQ health
docker exec agent_runner_rabbitmq rabbitmq-diagnostics ping

# Check PostgreSQL health
docker exec agencyos_agents_supabase pg_isready -U admin -d Orin

# Health check all application services
for service in runner_service intake_gateway knowledge_linker message_bus_client trace_consumer state_service_rpc; do
  echo "=== Checking $service ==="
  docker-compose logs --tail=1 $service | grep -i "health\|starting"
done
```

---

## 📊 Monitoring & Alerting (IMPLEMENTED)

### Current Status: Health Checks Active ✅

All blocking pattern services now have HTTP health endpoints on port 8080.

**Implemented Endpoints:**
- `/health` - Liveness probe for all services
- `/ready` - Readiness probe for all services  
- `/metrics` - Prometheus metrics endpoint
- (intake_gateway only) `/events` - Event ingestion endpoint

**Services with Health Endpoints:**
| Service | Port | Status |
|---------|------|--------|
| RabbitMQ | 5672/15672 | ✅ Managed UI healthy |
| PostgreSQL | 5432 | ✅ Database responsive |
| Runner Service | 8080 | ✅ HTTP health OK |
| Intake Gateway | 8080 | ✅ HTTP health OK |
| Knowledge Linker | 8080 | ✅ HTTP health OK |
| Message Bus Client | 8080 | ✅ HTTP health OK |
| Trace Consumer | 8080 | ✅ HTTP health OK |
| State Service RPC | 8080 | ✅ HTTP health OK |

### Health Check Commands

```bash
# Check all container status
docker-compose ps --all

# Health check all services
curl http://localhost:8080/health
docker-compose exec runner_service curl -f http://localhost/health

# View logs for specific service
docker-compose logs -f runner_service
docker-compose logs -f intake_gateway
docker-compose logs -f knowledge_linker

# Restart a specific service
docker-compose restart runner_service

# Rebuild and restart all services
docker-compose build --no-cache
docker-compose up -d
```

---

## 🔧 Troubleshooting Guide

### Common Issues & Solutions

| Issue | Symptoms | Solution |
|-------|----------|----------|
| Import errors | `No module named 'src'` | Check PYTHONPATH in Dockerfile |
| Connection refused | Service can't connect to RabbitMQ | Verify vhost exists, user has permissions |
| Slow processing | High latency in logs | Check queue depth, database load |
| Health check failures | HTTP 502/503 | Restart service, check dependencies |
| Memory issues | OOMKilled errors | Increase memory limits in docker-compose.yml |

### Log Analysis

```bash
# View recent errors for all services
docker-compose logs --tail=100 --since=5m

# Filter by error level
docker-compose logs | grep ERROR | tail -50

# Check specific time range
docker-compose logs --since="2026-12-11T15:00:00" runner_service
```

---

## 🚨 Incident Response Procedure

### Level 1: Minor Issues (Restart Services)

```bash
# Identify problematic service
docker-compose ps

# Restart the affected service
docker-compose restart <service_name>

# If still failing, rebuild and restart
docker-compose build --no-cache <service_name>
docker-compose up -d <service_name>
```

### Level 2: Service Degradation (Check Dependencies)

```bash
# Verify RabbitMQ is healthy
docker exec agent_runner_rabbitmq rabbitmq-diagnostics ping

# Check database connectivity
docker exec agencyos_agents_supabase pg_isready -U admin -d Orin

# Review recent logs for error patterns
docker-compose logs --tail=200 | grep -i error
```

### Level 3: Critical Failure (Rollback & Escalation)

1. Stop all application services
2. Restore from last known good state
3. Rebuild infrastructure containers only
4. Restart with reduced load
5. Escalate to development team if issue persists

---

## 📈 Performance Baselines

### Expected Metrics (After Implementation)

| Metric | Target | Alert Threshold |
|--------|--------|-----------------|
| Message Latency | < 100ms | > 500ms |
| Database Queries | < 50ms avg | > 200ms avg |
| Memory Usage | < 70% | > 85% |
| CPU Usage | < 60% | > 80% |
| Queue Depth | < 1000 messages | > 5000 messages |

---

## 🔐 Security Hardening Checklist

- [ ] Rotate all credentials (RabbitMQ, database, LLM API)
- [ ] Enable TLS for RabbitMQ management UI
- [ ] Configure network policies between services
- [ ] Implement rate limiting on HTTP endpoints
- [ ] Set up audit logging for sensitive operations
- [ ] Review and restrict user permissions
- [ ] Enable container resource limits

---

## 📚 Documentation Links

- [Deployment Summary Report](../../reports/deployment_summary_report_1422-12-11-2026.md)
- [ADR-002: Decoupling Pattern](src/adr/ADR-002.md)
- [ADR-009: StateService RPC Contract](src/adr/ADR-009.md)
- [Docker Compose Configuration](../docker-compose.yml)
- [Environment Variables](../.env)

---

## 👥 Team Contacts

| Role | Contact | Escalation Path |
|------|---------|-----------------|
| On-Call Engineer | (to be assigned) | PagerDuty / Slack #ops-alerts |
| Database Admin | (to be assigned) | PagerDuty / Slack #dba-team |
| DevOps Lead | (to be assigned) | PagerDuty / Slack #devops |

---

## ✅ Acceptance Criteria

Deployment is considered successful when:

- [x] All 8 services running and accepting connections
- [x] RabbitMQ vhost `agencyos` accessible with `admin_1796787645` user
- [x] PostgreSQL database responsive to queries
- [x] No critical errors in application logs
- [x] Health check endpoints responding (200 OK)
- [ ] Prometheus metrics available on port 9090 (Next step)
- [ ] Grafana dashboards accessible (Next step)
- [ ] Alerting rules configured and tested (Next step)

---

**Deployment Status:** ✅ OPERATIONAL v4.0.0  
**Health Check Implementation:** ✅ COMPLETE (Phase 3 Hardening)  
**Handoff Completed:** 2026-12-11 15:22:34 PST  
**Next Review:** Weekly operational review scheduled  
**Documentation Owner:** DevOps Engineering Team
