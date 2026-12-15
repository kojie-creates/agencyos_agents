# AgencyOS Seed Data Examples

This document provides realistic seed data examples for all services in AgencyOS v4.0.0, demonstrating what data looks like at rest and in transit across the system.

---

## Table of Contents
1. [RabbitMQ Messages](#rabbitmq-messages)
2. [PostgreSQL Database Records](#postgresql-database-records)
3. [HTTP API Requests/Responses](#http-api-requestsresponses)
4. [Agent Handoff Packets](#agent-handoff-packets)
5. [Grafana Dashboard Metrics](#grafana-dashboard-metrics)
6. [Prometheus Time Series Data](#prometheus-time-series-data)

---

## RabbitMQ Messages

### Example 1: Event Ingestion Message (Intake Gateway → Runner Service)

```json
{
  "message_id": "msg-20261212-001",
  "correlation_id": "corr-intake-doc-classify-001",
  "from_service": "intake_gateway",
  "to_service": "runner_service",
  "topic": "agent.events.new-compliance-record",
  "message_type": "event",
  "payload": {
    "document_id": "doc-financial-q4-2026",
    "classification": "financial-report",
    "department": "finance",
    "priority": "high",
    "metadata": {
      "created_by": "user-john.doe@company.com",
      "source_system": "document_management_v3",
      "file_size_bytes": 2048576,
      "checksum_sha256": "a1b2c3d4e5f6..."
    }
  },
  "timestamp": "2026-12-12T01:45:32.123Z",
  "envelope_version": "v1.0"
}
```

### Example 2: State Transition Request (Runner Service → State Service RPC)

```json
{
  "message_id": "msg-20261212-002",
  "correlation_id": "corr-state-transition-001",
  "from_service": "runner_service",
  "to_service": "state_service_rpc",
  "topic": "agent.states.compliance-record.transition",
  "message_type": "state_transition_request",
  "entity_id": "cr-financial-q4-2026",
  "current_state": "PENDING_REVIEW",
  "requested_state": "APPROVED",
  "transition_reason": "Comprehensive review completed by finance team",
  "provenance": {
    "reviewed_by": ["user-jane.smith@company.com", "user-bob.wilson@company.com"],
    "review_timestamps": [
      {"reviewer": "user-jane.smith@company.com", "timestamp": "2026-12-12T01:30:00Z"},
      {"reviewer": "user-bob.wilson@company.com", "timestamp": "2026-12-12T01:40:00Z"}
    ]
  },
  "compliance_evidence_hash": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "timestamp": "2026-12-12T01:45:33.456Z"
}
```

### Example 3: Trace Event (Trace Consumer)

```json
{
  "message_id": "msg-20261212-003",
  "correlation_id": "corr-audit-trace-001",
  "from_service": "compliance_engine",
  "to_service": "trace_consumer",
  "topic": "agents_traces",
  "message_type": "trace_event",
  "trace_type": "audit_log",
  "event_data": {
    "action": "state_transition_completed",
    "entity_type": "compliance_record",
    "entity_id": "cr-financial-q4-2026",
    "previous_state": "PENDING_REVIEW",
    "new_state": "APPROVED",
    "transitioned_at": "2026-12-12T01:45:33.456Z",
    "transitions_count": 8,
    "audit_trail_url": "/api/audit/cr-financial-q4-2026"
  },
  "message_content": {
    "trace_type": "audit_log",
    "timestamp": "2026-12-12T01:45:33.456Z",
    "service": "runner_service",
    "operation": "complete_state_transition"
  },
  "timestamp": "2026-12-12T01:45:33.789Z"
}
```

### Example 4: Routing Message (Message Bus Client)

```json
{
  "message_id": "msg-20261212-004",
  "correlation_id": "corr-routing-001",
  "from_service": "runner_service",
  "to_service": "knowledge_linker",
  "topic": "agent.knowledge.retrieval",
  "message_type": "routing",
  "payload": {
    "request_type": "semantic_search",
    "query": "financial compliance requirements Q4 2026",
    "entity_filter": ["compliance_record", "policy_document"],
    "max_results": 10,
    "context_window": 5000
  },
  "timestamp": "2026-12-12T01:45:34.123Z"
}
```

---

## PostgreSQL Database Records (Supabase)

### Example 1: Canonical State Machine Model (CSMM) Table

```sql
-- Table: canonical_state_machine
CREATE TABLE canonical_state_machine (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(255) NOT NULL,
    from_state VARCHAR(100) NOT NULL,
    to_state VARCHAR(100) NOT NULL,
    transition_reason TEXT,
    compliance_evidence_hash VARCHAR(256),
    provenance JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Sample Record
INSERT INTO canonical_state_machine VALUES (
    'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
    'compliance_record',
    'cr-financial-q4-2026',
    'PENDING_REVIEW',
    'APPROVED',
    'Comprehensive review completed by finance team with all signatories',
    'sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    '{"reviewed_by": ["user-jane.smith@company.com", "user-bob.wilson@company.com"], "review_timestamps": [{"reviewer": "user-jane.smith@company.com", "timestamp": "2026-12-12T01:30:00Z"}, {"reviewer": "user-bob.wilson@company.com", "timestamp": "2026-12-12T01:40:00Z"}]}',
    NOW(),
    NOW()
);

-- Query results would show:
-- id | entity_type  | entity_id              | from_state   | to_state     | transition_reason                                 | compliance_evidence_hash | created_at                  | updated_at
-----|--------------|------------------------|--------------|--------------|---------------------------------------------------|--------------------------|-----------------------------|-----------------------------
a1b2...| compliance_record | cr-financial-q4-2026 | PENDING_REVIEW| APPROVED      | Comprehensive review completed by finance team with all signatories | sha256:...                | 2026-12-12 01:45:33.456+00 | 2026-12-12 01:45:33.456+00
```

### Example 2: Agent Definitions Table

```sql
-- Table: agent_definitions
CREATE TABLE agent_definitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    class_type VARCHAR(50) NOT NULL CHECK (class_type IN ('execution_team', 'client')),
    archetype VARCHAR(50) NOT NULL,
    description TEXT NOT NULL,
    role TEXT NOT NULL,
    owns JSONB NOT NULL,
    operating_principles JSONB NOT NULL,
    boundaries TEXT NOT NULL,
    conversation_starters JSONB NOT NULL,
    core_function TEXT,
    handoff_rules JSONB,
    output_format JSONB,
    stop_condition TEXT,
    rules JSONB,
    purpose TEXT,
    signal_phrases JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Sample Execution Team Agents
INSERT INTO agent_definitions (
    name, class_type, archetype, description, role, owns, 
    operating_principles, boundaries, conversation_starters, core_function,
    handoff_rules, output_format, stop_condition, rules
) VALUES (
    'product-steward', 'execution_team', 'sovereign',
    'Classify signal, assign ownership, sequence execution',
    'Determine which agent should handle incoming signals and orchestrate the workflow',
    '[{"signal_type": "decision", "action": "classify_and_route"}, {"signal_type": "boundary", "action": "assess_and_defend"}]',
    '["Prefer minimal intervention", "Respect downstream autonomy", "Document reasoning"]',
    '"Does not implement. Engineering handles implementation."',
    '[{"prompt": "How should we handle this decision?", "intent": "seek_guidance"}, {"prompt": "What are the key concerns here?", "intent": "surface_risks"}]',
    '{"core_function": "Classify and route signals to appropriate agents"}',
    '["handoff_in": "incoming_signal", "handoff_out": "role_handoff_schema"]',
    '{"template": "role_handoff_schema"}',
    '"Classification complete, handoff_to specified"',
    '["Do not implement", "Do not validate outputs", "Do not extend scope"]'
) RETURNING *;
```

### Example 3: Audit Trail Table

```sql
-- Table: audit_trail
CREATE TABLE audit_trail (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trace_id VARCHAR(255) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(255) NOT NULL,
    action VARCHAR(100) NOT NULL,
    previous_state VARCHAR(100),
    new_state VARCHAR(100),
    actor VARCHAR(255),
    timestamp TIMESTAMPTZ DEFAULT NOW(),
    metadata JSONB
);

-- Sample Audit Record
INSERT INTO audit_trail (
    trace_id, event_type, entity_type, entity_id, action,
    previous_state, new_state, actor, timestamp, metadata
) VALUES (
    'trace-20261212-audit-001',
    'state_transition_completed',
    'compliance_record',
    'cr-financial-q4-2026',
    'APPROVED',
    'PENDING_REVIEW',
    'APPROVED',
    'user-jane.smith@company.com',
    NOW(),
    '{"source_service": "runner_service", "transition_duration_ms": 1234}'
);

-- Query results would show:
-- id | trace_id             | event_type                 | entity_type     | entity_id              | action   | previous_state | new_state       | actor                       | timestamp      | metadata
-----|----------------------|----------------------------|-----------------|------------------------|----------|-----------------|-----------------|-----------------------------|----------------|----------------------------------------------
a1b2...| trace-20261212-audit-001 | state_transition_completed | compliance_record | cr-financial-q4-2026 | APPROVED | PENDING_REVIEW  | APPROVED        | user-jane.smith@company.com | 2026-12-12...  | {"source_service": "runner_service"...}
```

---

## HTTP API Requests/Responses (Intake Gateway)

### Example 1: POST /events - Ingest External Event

**Request:**
```http
POST http://localhost:8080/events
Content-Type: application/json

{
  "event_type": "new-compliance-record",
  "payload": {
    "document_id": "doc-financial-q4-2026",
    "classification": "financial-report",
    "department": "finance",
    "priority": "high",
    "metadata": {
      "created_by": "user-john.doe@company.com",
      "source_system": "document_management_v3",
      "file_size_bytes": 2048576,
      "checksum_sha256": "a1b2c3d4e5f6..."
    }
  },
  "correlation_id": "corr-external-ingest-001"
}
```

**Response (HTTP 202 Accepted):**
```http
HTTP/1.1 202 Accepted
Content-Type: application/json

{
  "status": "accepted",
  "message": "Event received successfully",
  "event_id": "evt-20261212-ingest-001",
  "correlation_id": "corr-external-ingest-001",
  "timestamp": "2026-12-12T01:45:30.123Z",
  "routing_info": {
    "routed_to_queue": "agent.events.new-compliance-record",
    "processing_service": "runner_service"
  }
}
```

### Example 2: GET /health - Health Check

**Request:**
```http
GET http://localhost:8080/health
Host: localhost:8080
```

**Response (HTTP 200 OK):**
```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "status": "healthy",
  "service": "intake_gateway",
  "timestamp": "2026-12-12T01:45:35.456Z",
  "version": "4.0.0"
}
```

### Example 3: GET /metrics - Prometheus Metrics

**Request:**
```http
GET http://localhost:8080/metrics
Host: localhost:8080
```

**Response (HTTP 200 OK):**
```http
HTTP/1.1 200 OK
Content-Type: text/plain; version=0.0.4

# HELP intake_gateway_events_total Total number of events ingested
# TYPE intake_gateway_events_total counter
intake_gateway_events_total 156

# HELP intake_gateway_errors_total Total number of errors
# TYPE intake_gateway_errors_total counter
intake_gateway_errors_total 2

# HELP intake_gateway_uptime_seconds Uptime in seconds
# TYPE intake_gateway_up gauge
intake_gateway_up 1 {service="intake_gateway"}
```

---

## Agent Handoff Packets (role_handoff_schema)

### Example 1: Initial Signal Routing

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

### Example 2: Architect Structural Design Packet

```yaml
signal: structural_design
primary_owner: architect
supporting_roles:
  - engineering
task_goal: Define system boundaries and authority contracts for document classification workflow
inputs:
  - classification-report.md
  - compliance-requirements-v2.md
constraints:
  - Reference ADR-001 through ADR-015 for state machine rules
  - Follow agent_definition_schema validation rules
stop_condition: Architecture decision documented with boundary definitions
handoff_to: engineering
```

### Example 3: Engineering Implementation Packet

```yaml
signal: implementation
primary_owner: engineering
supporting_roles:
  - qa-tester
task_goal: Implement document classification workflow per architectural design
inputs:
  - architecture-decision.md
  - state-transition-specification.md
constraints:
  - Follow coding standards in src/ folder
  - Use TypeScript for all new files
  - Add JSDoc comments to all functions
stop_condition: Code committed, tests passing, documentation updated
handoff_to: qa-tester
```

### Example 4: QA Validation Packet

```yaml
signal: validation
primary_owner: qa-tester
supporting_roles:
  - runtime-truth-keeper
task_goal: Validate implementation against requirements and security standards
inputs:
  - implemented-code/
  - test-results/
  - security-scan-results/
constraints:
  - All tests must pass
  - No security vulnerabilities above critical severity
stop_condition: Validation complete or blockers identified with remediation plan
handoff_to: runtime-truth-keeper
```

### Example 5: Runtime Truth Keeper Verification Packet

```yaml
signal: resolution
primary_owner: runtime-truth-keeper
supporting_roles:
  - distribution-packager (if packaging required)
task_goal: Verify truth claims and delivery state against canonical sources
inputs:
  - validation-report.md
  - implementation-artifacts/
constraints:
  - Cross-reference with canonical sources in raw/ folder
  - Verify agent definitions match schema requirements
stop_condition: Truth validated or contradictions identified and documented
handoff_to: distribution-packager
```

---

## Grafana Dashboard Metrics (JSON Format)

### Example 1: Service Health Status Panel

```json
{
  "dashboard": {
    "title": "AgencyOS v4.0.0 - Service Health",
    "panels": [
      {
        "id": 1,
        "title": "Service Health Status",
        "type": "table",
        "datasource": "Prometheus",
        "targets": [
          {
            "expr": "up{service=~\".*\"}",
            "legendFormat": "{{service}}"
          }
        ],
        "format": "table",
        "transformations": [
          {
            "id": "organize",
            "options": {
              "byField": "service",
              "excludeByName": {"__name__": true, "job": true}
            }
          }
        ]
      }
    ],
    "refresh": "10s"
  }
}
```

### Example 2: Request Rate Panel

```json
{
  "panel": {
    "title": "Request Rate by Service",
    "type": "graph",
    "datasource": "Prometheus",
    "targets": [
      {
        "expr": "rate(http_requests_total[5m])",
        "legendFormat": "{{service}}"
      }
    ],
    "yAxes": [
      {
        "label": "Requests/second",
        "min": 0
      }
    ]
  }
}
```

---

## Prometheus Time Series Data (Sample Snapshots)

### Example 1: Service Uptime

```
# HELP up Service availability
# TYPE up gauge
up{service="intake_gateway"} 1
up{service="runner_service"} 1
up{service="trace_consumer"} 1
up{service="knowledge_linker"} 1
up{service="state_service_rpc"} 1
up{service="message_bus_client"} 1
```

### Example 2: HTTP Request Counts

```
# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total{service="intake_gateway",method="POST",path="/events"} 156
http_requests_total{service="intake_gateway",method="GET",path="/health"} 423
http_requests_total{service="runner_service",method="POST",path="/api/process"} 89
http_requests_total{service="state_service_rpc",method="POST",path="/api/transition"} 124
```

### Example 3: Error Counts

```
# HELP http_errors_total HTTP errors (5xx)
# TYPE http_errors_total counter
http_errors_total{service="intake_gateway",code="500"} 2
http_errors_total{service="runner_service",code="503"} 0
http_errors_total{service="state_service_rpc",code="409"} 1
```

---

## Data Flow Through System (End-to-End Example)

### Complete Workflow: Document Classification → State Transition → Audit

```
1. External Event Ingestion (Intake Gateway: Port 8080)
   ┌─────────────────────────────────────────────────────────┐
   │ POST /events                                             │
   │ Body: {document_id, classification, priority, ...}       │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
2. Message Queue (RabbitMQ: Port 5672)
   ┌─────────────────────────────────────────────────────────┐
   │ Queue: agent.events.new-compliance-record                │
   │ Message ID: msg-20261212-001                            │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
3. Runner Service Processing (Port 8080)
   ┌─────────────────────────────────────────────────────────┐
   │ Reads from RabbitMQ queue                                │
   │ Validates payload                                        │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
4. State Transition Request (State Service RPC: Port 8080)
   ┌─────────────────────────────────────────────────────────┐
   │ POST /api/transition                                      │
   │ Body: {entity_id, from_state, to_state, provenance}      │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
5. PostgreSQL State Update (Supabase: Port 5432)
   ┌─────────────────────────────────────────────────────────┐
   │ Table: canonical_state_machine                           │
   │ INSERT: {entity_id, from_state, to_state, evidence_hash} │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
6. Trace Event Generation (Trace Consumer: Port 8080)
   ┌─────────────────────────────────────────────────────────┐
   │ Publishes audit trail to RabbitMQ                         │
   │ Queue: agents_traces                                     │
   └──────────────────────┬──────────────────────────────────┘
                          ▼
7. Grafana Visualization (Port 3000)
   ┌─────────────────────────────────────────────────────────┐
   │ Displays:                                                │
   │ - Service health status                                   │
   │ - Request rates                                          │
   │ - Error counts                                           │
   │ - Audit trail logs                                       │
   └─────────────────────────────────────────────────────────┘
```

---

*Generated for AgencyOS v4.0.0 Compliance Engine Documentation*  
*Last Updated: 2026-12-12*
