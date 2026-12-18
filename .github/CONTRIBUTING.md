# AgencyOS Agents v4.0.1 — Onboarding & Contributing Guide

Welcome! This document covers what you need to know to work with this deployment, including common pitfalls and how to avoid them.

---

## Table of Contents

- [Getting Started](#getting-startated)
- [Infrastructure Architecture](#infrastructure-architecture)
- [RabbitMQ Configuration (Critical)](#rabbitmq-configuration-critical)
- [App Services Overview](#app-services-overview)
- [Common Issues & Solutions](#common-issues--solutions)
- [Troubleshooting Guide](#troubleshooting-guide)
- [Lessons Learned](#lessons-learned)

---

## Getting Started

### Prerequisites

1. **Docker & Docker Compose** installed on your system
2. **Supabase Dashboard** access for schema management
3. Understanding of message bus architecture (RabbitMQ)

### Initial Deployment

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new

# Start infrastructure services (RabbitMQ, PostgreSQL, monitoring)
docker-compose up -d rabbitmq supabase prometheus grafana

# Wait for health checks to complete
sleep 30

# Run deployment script (Unix line endings required!)
sed -i 's/\r$//' scripts/deploy-agencyos-system.sh
./scripts/deploy-agencyos-system.sh

# Add explicit commands to docker-compose.yml for all services
# See FIXES_APPLIED.md for details
```

---

## Infrastructure Architecture

### Container Topology

| Container Name | Service | Role | Port(s) |
|---------------|---------|------|---------|
| `agent_runner_rabbitmq` | RabbitMQ 3-management | Message broker + Management UI | 5672, 15672 |
| `supabase` | PostgreSQL 16-alpine | Application database | 5432 |
| `agent_prometheus` | Prometheus | Monitoring | 9090 |
| `agent_grafana` | Grafana | Visualization | 3000 |

### Vhosts & Users

| User | Purpose | Default Vhost `/` Tags | agencyos Vhost | _management Vhost Tags |
|------|---------|------------------------|----------------|-----------------------|
| `isig_admin` | App services connection | pika,read,write,administrator,management | Same | - |
| `pi.gemma`, `hobo.omni`, etc. | Additional users (deployment script) | Empty tags | Permissions granted | - |
| `kojie` | **Admin UI access** | administrator | Full permissions | **manage, administrator** |

**Key Point:** In RabbitMQ 3.12+, the Management UI requires specific tags on `_management` vhost.

---

## RabbitMQ Configuration (Critical) ⚠️

### Authentication Requirements

RabbitMQ 3.12+ introduced stricter authentication requirements for the Management UI. Users **must** have:

1. **Permissions on BOTH vhosts:**
   - `_management` — for Management UI access
   - `/` — for app service AMQP connections

2. **Tags on `_management` vhost must be set INDIVIDUALLY** (not comma-separated):

```bash
# ✅ CORRECT — Set tags individually to accumulate them
rabbitmqctl add_user kojie "kojie"
rabbitmqctl set_permissions -p _management kojie ".*" ".*" ".*"
rabbitmqctl set_user_tags kojie manage -p _management
rabbitmqctl set_user_tags kojie administrator -p _management

# ✅ WORKS: {"name":"kojie","tags":["administrator"],"is_internal_user":true}

# ❌ INCORRECT — Comma-separated tags are NOT cumulative
rabbitmqctl set_user_tags kojie "manage,administrator,pika,read,write" -p _management

# ❌ FAILS with "Not a management user" error
```

### App Services User Configuration

The `isig_admin` user used by app services has proper configuration on all vhosts:

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p /
# isig_admin [pika,read,write,administrator,management]

docker exec agent_runner_rabbitmq rabbitmqctl list_permissions -p agencyos
# isig_admin .* .* .*
```

---

## App Services Overview

All app services connect to RabbitMQ and are configured with environment variables from `.env`:

| Service | Port | Function |
|---------|------|----------|
| `intake_gateway` | 8080 | External ingestion point |
| `authorization_engine` | 8087 | Token engine + PDP |
| `knowledge_linker` | 8084 | Semantic search |
| `message_bus_client` | - | RabbitMQ queue consumer (port 8080) |
| `runner_service` | 8082 | Main entry point, compliance processing |
| `state_service_rpc` | 8086 | RPC handler |
| `trace_consumer` | - | Audit trail consumer (port 8080) |

**Why Services Exit Code 0:** All services block on `consume_messages()`. An exit code of 0 while running is **expected behavior** — they are healthy and waiting for messages.

---

## Common Issues & Solutions

### Issue #1: "Not a management user" Error

**Symptom:** Cannot login to RabbitMQ Management UI with newly created admin user.

**Root Cause:** RabbitMQ 3.12+ requires `manage` AND `administrator` tags on `_management` vhost, set **individually** (not comma-separated).

**Solution:**
```bash
rabbitmqctl add_user <username> "<password>"
rabbitmqctl set_permissions -p _management <username> ".*" ".*" ".*"
rabbitmqctl set_user_tags <username> manage -p _management
rabbitmqctl set_user_tags <username> administrator -p _management
```

### Issue #2: Services Exit After 60 Seconds

**Symptom:** App services start then exit after ~1 minute.

**Root Cause:** Missing `command` definitions in docker-compose.yml. Default image CMD runs runner_service and exits when no messages are available.

**Solution:** Add explicit commands to each service pointing to their entrypoint scripts:
```yaml
authorization_engine:
  command: ["python", "src/services/authorization_engine_entry.py"]

intake_gateway:
  command: ["python", "src/services/intake_gateway_entry.py"]
# ... etc for all services
```

### Issue #3: Deployment Script Fails on Windows

**Symptom:** Deployment script shows CRLF-related errors.

**Solution:** Convert to Unix line endings first:
```bash
sed -i 's/\r$//' scripts/deploy-agencyos-system.sh
```

### Issue #4: RabbitMQ Container Name Mismatch

**Symptom:** Deployment script references `agencyos_agents_rabbitmq` but container is named `agent_runner_rabbitmq`.

**Solution:** Fix in deployment script:
```bash
sed -i 's/agencyos_agents_rabbitmq/agent_runner_rabbitmq/g' scripts/deploy-agencyos-system.sh
```

---

## Troubleshooting Guide

### Check RabbitMQ Status

```bash
docker exec agent_runner_rabbitmq rabbitmqctl status
docker exec agent_runner_rabbitmq rabbitmqctl list_vhosts
docker exec agent_runner_rabbitmq rabbitmqctl list_users
docker exec agent_runner_rabbitmq rabbitmqctl list_permissions -p _management
```

### Check App Services Status

```bash
docker-compose ps --all
docker logs agent_runner_rabbitmq --tail 50
docker logs agencyos_agents_v4_0_2-authorization_engine-1 --tail 50
```

### Verify RabbitMQ Topology

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
docker exec agent_runner_rabbitmq rabbitmqctl list_connections -p /
docker exec agent_runner_rabbitmq rabbitmqctl list_exchanges -p /
```

### Test Authentication

```bash
# Test kojie user login
curl -u kojie:kojie http://localhost:15672/api/whoami

# Test isig_admin user (app services)
curl -u isig_admin:a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f http://localhost:15672/api/whoami
```

### View Prometheus Metrics

```bash
http://localhost:9090/graph?g0.expr=up&g0.range.input=1h
```

### Check Supabase Connection

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
docker exec supabase psql -U admin -d Orin -c "SELECT table_name FROM information_schema.tables WHERE table_schema='public';"
```

---

## Lessons Learned 📚

### 1. RabbitMQ 3.12+ Management UI Authentication Changes

**What Happened:**
In RabbitMQ 3.12+, the Management UI requires users to have explicit `manage` and `administrator` tags on the `_management` vhost. Simply setting permissions on `/` or `agencyos` vhosts is **insufficient**.

**What We Learned:**
- Always configure users on **both** `_management` and application vhosts
- Set management UI tags **individually** to accumulate them:
  ```bash
  rabbitmqctl set_user_tags user manage -p _management
  rabbitmqctl set_user_tags user administrator -p _management
  ```
- Comma-separated tags (e.g., `"manage,administrator"`) do NOT work in RabbitMQ CLI

**How to Prevent:**
Add a check to deployment scripts that verifies Management UI authentication works after creating admin users.

---

### 2. Docker Compose Command Definitions Are Critical

**What Happened:**
App services built from a single Dockerfile with default CMD for `runner_service`. Without explicit `command` definitions, containers used image defaults and exited when no messages were available.

**What We Learned:**
- Single Dockerfile → multiple entrypoints requires explicit commands per service
- Default image behavior: exits when no work is available (unless using `--keep-alive` patterns)
- Services with no explicit commands exit gracefully, causing "exited" status

**How to Prevent:**
Always add `command:` section to each app service in docker-compose.yml pointing to their `_entry.py` files.

---

### 3. Line Endings Matter on Cross-Platform Deployments

**What Happened:**
Deployment script failed initially due to Windows CRLF line endings causing parsing issues on Linux containers.

**What We Learned:**
- Deployment scripts must have Unix LF line endings when running on Linux
- `sed -i 's/\r$//'` conversion is required before execution on non-Windows hosts
- Git should always commit with `--text` to preserve line endings

**How to Prevent:**
Add a pre-flight check step to deployment scripts that converts line endings.

---

### 4. RabbitMQ Container Names Must Be Consistent

**What Happened:**
Deployment script referenced `agencyos_agents_rabbitmq` but the container was actually named `agent_runner_rabbitmq`.

**What We Learned:**
- Deployment scripts must use the actual container name from docker-compose.yml
- Inconsistent naming causes silent failures and hard-to-debug issues
- Always verify with `docker ps` before running scripts

**How to Prevent:**
Include a verification step that lists containers matching deployment script targets.

---

### 5. Blocking on Messages Is Expected Behavior

**What Happened:**
Initial confusion about app services exiting with code 0 after ~60 seconds.

**What We Learned:**
- Exit code 0 while blocking on `consume_messages()` = **healthy service waiting for work**
- Services don't exit; they're intentionally blocking
- "Exited" status in docker-compose ps is misleading without log inspection

**How to Prevent:**
Document that blocking behavior is expected. Use `docker logs` to verify active connections rather than just checking container status.

---

## Quick Reference Commands

### Create New Admin User for Management UI

```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_user <username> "<password>"
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p _management <username> ".*" ".*" ".*"
docker exec agent_runner_rabbitmq rabbitmqctl set_permissions -p / <username> ".*" ".*" ".*"
docker exec agent_runner_rabbitmq rabbitmqctl set_user_tags <username> manage -p _management
docker exec agent_runner_rabbitmq rabbitmqctl set_user_tags <username> administrator -p _management
```

### Verify User Can Login to Management UI

```bash
curl -u <username>:<password> http://localhost:15672/api/whoami
# Expected response: {"name":"<username>","tags":["administrator"],...}
```

### List All RabbitMQ Connections

```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_connections -p /
docker exec agent_runner_rabbitmq rabbitmqctl list_connections -p agencyos
docker exec agent_runner_rabbitmq rabbitmqctl list_connections -p _management
```

---

## Related Documentation

- `FIXES_APPLIED.md` — Detailed documentation of fixes applied during deployment
- `DEPLOYMENT_GUIDE.md` — Production deployment instructions
- `README.md` — System overview and architecture
- `.trail/cache/INDEX.md` — Trail-based context graph for troubleshooting

---

## Getting Help

If you encounter issues:

1. Check this document first for relevant lessons learned
2. Review `.github/CONTRIBUTING.md` for troubleshooting commands
3. Inspect `FIXES_APPLIED.md` for known issues and solutions
4. Use the trail context graph (`.trail/cache/`) for system understanding

---

**Last Updated:** 2026-12-18
**Deployment Version:** v4.0.1
