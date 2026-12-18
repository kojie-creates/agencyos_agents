# AgencyOS v4.0.1 Architecture

## Service Topology

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client Browser                            │
│         (http://localhost:8080/client/build/index.html)          │
└─────────────────────────────────────────────────────────────────┘
                              │ Direct HTTP/HTTPS
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Intake Gateway Service (Port 8080)                  │
│         Single entry point for external data ingestion            │
└─────────────────────────────────────────────────────────────────┘
                    │          │          │
            ┌───────┴────┬─────┴─────┬────┴──────┐
            ▼            ▼           ▼           ▼
    ┌──────────────┐ ┌────────────┐ ┌──────────┐ ┌────────────┐
    │Runner Service│ │Auth Engine │ │State     │ │Trace       │
    │(8082)        │ │(8087)      │ │Service   │ │Consumer    │
    └──────────────┘ └────────────┘ │(8086)    │ │            │
            │                      └──────────┘ │              │
            │                                   │              │
            ▼                                   ▼              │
    ┌─────────────────────────────────────────────────────────┐
    │           RabbitMQ Broker (/agencyos vhost)             │
    │         isig_admin user with pika, read, write tags     │
    └─────────────────────────────────────────────────────────┘
                    │          │
            ┌───────┴──────────┴──────────┐
            ▼                              ▼
    ┌─────────────────┐         ┌──────────────────┐
    │Supabase         │         │Message Bus       │
    │PostgreSQL:5432  │         │Client (internal)  │
    └─────────────────┘         └──────────────────┘
```

## Data Flow

### 1. External Event Ingestion
```
External Source → Intake Gateway (8080) → RabbitMQ Queue
                                               ↓
                                          Processing Queue
```

### 2. Request Processing
```
Runner Service:
  • Starts Flask server on port 8082 (health endpoint /)
  • Consumes messages from RabbitMQ
  • Blocks on consume_messages() until new message arrives
  • Stores pending requests in Supabase pending_request table
  • Serves dashboard UI for human approval workflow
```

### 3. Authorization Decisions
```
Request → Auth Engine (8087)
  • Issues JWT tokens
  • Enforces policies from action_policy table
  • Routes to appropriate service based on action
```

### 4. State Management  
```
Service Actions → State Service RPC (8086)
  • Handles PostgreSQL function calls
  • Persists state changes in Supabase
```

### 5. Evidence Collection
```
Evidence Item → Supabase evidence_item table
  • Files, logs, screenshots attached to requests
  • Indexed for retrieval and audit
```

### 6. Audit Trail
```
All Actions → Trace Consumer → setup table
  • Immutable log of all system events
  • Consumed from dedicated trace queue
```

## Database Schema

| Table | Purpose | RLS Policy |
|-------|---------|------------|
| `setup` | Audit trail messages | ✅ anonymous SELECT |
| `user_account` | Identity management | ✅ anonymous SELECT |
| `pending_request` | Compliance approvals | ✅ anonymous SELECT |
| `evidence_item` | Evidence collection | ✅ anonymous SELECT |
| `approval_log` | Approval history | ✅ anonymous SELECT |
| `action_policy` | Authorization rules | ✅ anonymous SELECT |

## RabbitMQ Queues

| Queue Name | Consumer | Purpose |
|------------|----------|---------|
| `processing.queue` | runner_service | Main request processing |
| `trace.queue` | trace_consumer | Audit trail logging |
| (internal) | message_bus_client | Infrastructure messaging |

## Frontend Architecture

### Direct Browser Access Pattern
```
Browser → supabaseClient.js → Supabase REST API (anon key)
         • No authentication header required
         • Uses RLS policies for access control
         • Tables: pending_requests, users, evidence_items
```

### Deployment Path
```
client/build/ → Docker volume mount → Port 8080
  • Static React SPA served by intake_gateway or standalone
  • Vite build: 108.46 kB minified JS
```

## Security Model

### Authentication Hierarchy
```
Service-to-Service (Backend):
  • Uses SUPABASE_SERVICE_ROLE_KEY
  • Full write access to all tables
  • Only in docker-compose env vars

Frontend Browser (Dashboard):
  • Uses SUPABASE_ANON_KEY
  • Read-only via RLS policies
  • No authentication required for dashboard view

Admin Operations:
  • Admin role in user_account table
  • Bypasses some RLS restrictions
```

### Row Level Security (RLS)
All tables have these policies:
- `anon_read`: `SELECT` allowed to anyone (dashboard access)
- Future policies for authenticated users (INSERT/UPDATE/DELETE)

## Monitoring Stack

| Component | Port | Purpose |
|-----------|------|---------|
| Prometheus | 9090 | Metrics collection |
| Grafana | 3000 | Dashboard visualization |
| RabbitMQ Management | 15672 | Queue monitoring |

### Custom Metrics
- Compliance engine decision latency
- Authorization policy evaluation time  
- Request queue depths
- Error rates per service

---
**Note**: App services exit gracefully until database schema is created.
See STATUS.md for full deployment status.
