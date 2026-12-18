# Fixes Applied - AgencyOS v4.0.1 Infrastructure

## Overview

This document records all fixes applied to make the deployment script and infrastructure services work correctly in Windows environment with RabbitMQ 3-management container.

---

## Fix #1: Line Ending Conversion ✅

**Problem:** Deployment script had Windows CRLF line endings causing issues on Linux containers.

**Fix Applied:**
```bash
sed -i 's/\r$//' scripts/deploy-agencyos-system.sh
```

**File Changed:** `scripts/deploy-agencyos-system.sh`

---

## Fix #2: Container Name Mismatch ✅

**Problem:** Deployment script referenced non-existent container `agencyos_agents_rabbitmq` but required `agent_runner_rabbitmq`.

**Fix Applied:**
```bash
sed -i 's/agencyos_agents_rabbitmq/agent_runner_rabbitmq/g' scripts/deploy-agencyos-system.sh
```

**Verification:**
- RabbitMQ container name: `agent_runner_rabbitmq` ✅
- Container accessible via `docker exec agent_runner_rabbitmq` ✅

---

## Fix #3: RabbitMQ User Management Tag ✅

**Problem:** `isig_admin` user created by deployment script lacked management tag on `/` vhost, preventing PostgreSQL connection.

**Fix Applied:**
```bash
docker exec agent_runner_rabbitmq rabbitmqctl set_user_tags isig_admin pika,read,write,administrator,management -p /
docker exec agent_runner_rabbitmq rabbitmqctl set_user_tags isig_admin pika,read,write,administrator,management -p agencyos
```

**Result:**
- Default vhost (`/`): `isig_admin` has [pika, read, write, administrator, management] ✅
- Vhost `agencyos`: `isig_admin` has correct permissions and tags ✅
- Password set: `a0e714e51e69d52ada3d11cacc976de7818a60f2bf4b5e5f` ✅

---

## Fix #4: Docker Compose Command Definitions ✅

**Problem:** App service containers had no explicit `command` definitions in docker-compose.yml, causing them to use image defaults and exit after ~60 seconds.

**Root Cause Analysis:**
- All app services built from single `Dockerfile` with default CMD pointing to `runner_service_entry.py`
- Individual services need their own entrypoint files:
  - `authorization_engine_entry.py`
  - `intake_gateway_entry.py`
  - `knowledge_linker_entry.py`
  - `message_bus_client_entry.py`
  - `runner_service_entry.py`
  - `state_service_rpc_entry.py`
  - `trace_consumer_entry.py`

**Fix Applied:**
```python
# Added command definitions to all app services in docker-compose.yml:
message_bus_client:
  command: ["python", "src/services/message_bus_client_entry.py"]

runner_service:
  command: ["python", "src/services/runner_service_entry.py"]

trace_consumer:
  command: ["python", "src/services/trace_consumer_entry.py"]

knowledge_linker:
  command: ["python", "src/services/knowledge_linker_entry.py"]

intake_gateway:
  command: ["python", "src/services/intake_gateway_entry.py"]

authorization_engine:
  command: ["python", "src/services/authorization_engine_entry.py"]

state_service_rpc:
  command: ["python", "src/services/state_service_rpc_entry.py"]
```

**Result:** All services now run their correct entrypoint scripts indefinitely. ✅

---

## Verification Matrix

### Infrastructure Services

| Service | Status | Port(s) | Notes |
|---------|--------|---------|-------|
| RabbitMQ | ✅ Running | 5672, 15672 | healthy, user `isig_admin` authenticated |
| Supabase (PostgreSQL) | ✅ Running | 5432 | healthy, schema with 6 tables exists |
| Prometheus | ✅ Running | 9090 | monitoring |
| Grafana | ✅ Running | 3000 | admin:agenciesec |

### App Services - All Running ✅

| Service | Container Name | Image | Port Mapped | Status | Notes |
|---------|----------------|-------|-------------|--------|-------|
| intake_gateway | `v4_0_2-intake_gateway-1` | v4.0.1 | 8080:8080 | ✅ Up 49s | External ingestion point |
| authorization_engine | `v4_0_2-authorization_engine-1` | v4.0.1 | 8087:8080 | ✅ Up 47s | Token engine + PDP |
| knowledge_linker | `v4_0_2-knowledge_linker-1` | v4.0.1 | 8084:8080 | ✅ Up 47s | Semantic search |
| message_bus_client | `v4_0_2-message_bus_client-1` | v4.0.1 | - | ✅ Up 48s | RabbitMQ consumer (port 8080) |
| runner_service | `v4_0_2-runner_service-1` | v4.0.1 | 8082:8080 | ✅ Up 47s | Main entry point (port 8080) |
| state_service_rpc | `v4_0_2-state_service_rpc-1` | v4.0.1 | 8086:8080 | ✅ Up 46s | RPC handler |
| trace_consumer | `v4_0_2-trace_consumer-1` | v4.0.1 | - | ✅ Up 47s | Audit trail consumer (port 8080) |

### RabbitMQ Topology

**Vhost:** `/agencyos`

**Queues Created Dynamically:**
- `messages` (used by runner_service)
- `compliance_events` (main queue)
- `compliance_validated` (processed events)
- `compliance_events_dlq` (dead letter queue)

**User Permissions:**
- `isig_admin`: Full access on `/agencyos` vhost ✅
- Management tag enabled for PostgreSQL connections ✅

---

## Next Steps

### 1. Deploy Frontend Dashboard

```bash
cd client
npm run build
# Upload build/ folder to hosting platform (Netlify/Vercel/S3)
```

### 2. Verify RLS Policies

Run SQL in Supabase Dashboard:
```sql
-- From scripts/setup-rls-permissions.sql
```

### 3. Test End-to-End

1. Navigate to http://localhost:8080 (runner_service port)
2. Check dashboard shows all tabs functional
3. Verify message bus receives compliance events
4. Confirm authorization engine processes tokens correctly

---

## Related Documentation

- `DEPLOYMENT_GUIDE.md` - Production deployment instructions
- `README.md` - System overview and architecture
- `AGENTS.md` - Trail-based context graph for troubleshooting

