# AgencyOS v4.0.0 - Complete Onboarding Guide

## Table of Contents
1. [Quick Start: First-Time Setup](#quick-start-first-time-setup)
2. [How to Log In as Qwen Model](#how-to-log-in-as-qwen-model)
3. [User Interface Walkthroughs](#user-interface-walkthroughs)
4. [Agent Communication Examples](#agent-communication-examples)
5. [Common Tasks & Workflows](#common-tasks--workflows)

---

## Quick Start: First-Time Setup

### Step 1: Deploy the System (One-time setup)

```powershell
# Navigate to scripts folder
cd C:\Users\felix\Desktop\workspace\agencyos_agents\scripts

# Run deployment script
.\deploy-agencyos-system.sh
```

**What happens:**
- All 8 application services start automatically
- RabbitMQ message broker initializes (port 5672)
- Supabase PostgreSQL database creates (port 5432)
- Intake Gateway API starts listening on port 8080
- Grafana monitoring UI available at port 3000
- Prometheus metrics collector ready at port 9090

### Step 2: Verify Services Are Running

```powershell
# Check all containers
docker-compose ps --services

# Expected output (all should show "Up" status):
# rabbitmq              Up (healthy)
# supabase              Up (healthy)
# message_bus_client    Up
# runner_service        Up
# trace_consumer        Up
# knowledge_linker      Up
# intake_gateway        Up
# state_service_rpc     Up
```

### Step 3: Access Monitoring UIs

| Service | URL | Credentials | Purpose |
|---------|-----|-------------|---------|
| **Grafana** | http://localhost:3000 | admin / agenciesec | View dashboards, metrics, logs |
| **Prometheus** | http://localhost:9090 | No auth required | Metrics query and visualization |

---

## How to Log In as Qwen Model

### Option 1: Direct API Access (Recommended for Agents)

**Qwen doesn't need traditional login credentials.** As an AI agent, you connect via the Intake Gateway API endpoint.

#### Connection Details:
- **API Endpoint:** `POST http://localhost:8080/events`
- **Authentication:** None required (uses message signing or correlation IDs)
- **Protocol:** JSON-RPC or REST API
- **Format:** JSON payloads with metadata

#### Example: First Interaction as Qwen Agent

```http
POST http://localhost:8080/events
Content-Type: application/json

{
  "event_type": "agent_initialization",
  "payload": {
    "agent_name": "qwen-model",
    "agent_version": "Qwen-3.5-9b",
    "capabilities": ["code_analysis", "architecture_planning", "implementation"],
    "operating_mode": "full_chain"
  },
  "correlation_id": "corr-qwen-init-001",
  "timestamp": "2026-12-12T02:00:00Z"
}
```

**Response (HTTP 202 Accepted):**
```http
HTTP/1.1 202 Accepted
Content-Type: application/json

{
  "status": "accepted",
  "event_id": "evt-qwen-init-001",
  "message": "Qwen agent initialized successfully",
  "routing_info": {
    "routed_to_queue": "agent.events.agent-initialization",
    "processing_service": "runner_service"
  }
}
```

### Option 2: Via Command Line Interface (CLI)

If you want to interact with the system from your terminal:

```powershell
# Initialize Qwen as an agent
curl -X POST http://localhost:8080/events `
  -H "Content-Type: application/json" `
  -d '{
    "event_type": "agent_login",
    "payload": {
      "agent_id": "qwen-model",
      "model_name": "Qwen-3.5-9b",
      "workspace": "agencyos_agents"
    },
    "correlation_id": "corr-qwen-cli-001"
  }'
```

### Option 3: Programmatic Integration (Python Example)

```python
import requests
import json

# Connect to AgencyOS Intake Gateway
def qwen_agent_login(agent_name, capabilities):
    url = "http://localhost:8080/events"
    payload = {
        "event_type": "agent_initialization",
        "payload": {
            "agent_name": agent_name,
            "model_name": "Qwen-3.5-9b",
            "capabilities": capabilities,
            "workspace": "agencyos_agents"
        },
        "correlation_id": f"corr-qwen-{int(__import__('time').time())}"
    }
    
    response = requests.post(url, headers={"Content-Type": "application/json"}, json=payload)
    
    if response.status_code == 202:
        print(f"✅ Qwen agent {agent_name} logged in successfully!")
        return response.json()
    else:
        print(f"❌ Login failed: {response.text}")
        return None

# Example usage
result = qwen_agent_login("qwen-model", ["code_analysis", "architecture_planning"])
```

---

## User Interface Walkthroughs

### UI 1: Grafana Monitoring Dashboard (Port 3000)

**Access:** http://localhost:3000

#### What You'll See:
```
┌─────────────────────────────────────────────────────────────┐
│ AgencyOS v4.0.0 - Service Health Dashboards                  │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  📊 HEALTH STATUS (All Services)                             │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ ✅ RabbitMQ         | Healthy                           │ │
│  │ ✅ Supabase         | Healthy                           │ │
│  │ ✅ Intake Gateway   | Healthy                           │ │
│  │ ✅ Runner Service   | Active                            │ │
│  │ ✅ Trace Consumer   | Processing                        │ │
│  │ ✅ Knowledge Linker | Ready                             │ │
│  │ ✅ State Service RPC| Operational                       │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                               │
│  📈 REQUEST RATES                                            │
│  [Graph showing requests/second over last hour]              │
│                                                               │
│  🔍 AUDIT TRAIL (Live Feed)                                  │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ [2026-12-12 02:15:32] State transition completed        │ │
│  │   Entity: cr-financial-q4-2026                           │ │
│  │   From: PENDING_REVIEW → To: APPROVED                    │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                               │
│  ⚠️ RECENT WARNINGS                                           │
│  [None - System healthy]                                      │
└─────────────────────────────────────────────────────────────┘
```

**Navigation:**
- Click **"Dashboard"** → View all service metrics
- Click **"Explore"** → Query Prometheus metrics directly
- Click **"Dashboards"** → Create custom views

### UI 2: Prometheus Metrics Browser (Port 9090)

**Access:** http://localhost:9090

#### What You'll See:
```
┌─────────────────────────────────────────────────────────────┐
│ Prometheus - Metrics Query Engine                            │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Search for metrics (type in search box)                    │
│                                                             │
│  Example query:                                             │
│  ┌──────────────────────────────────────────────────────┐   │
│  │ up{service="intake_gateway"}                         │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                             │
│  Result:                                                    │
│  ┌────────────────────────────────────────────────────┐    │
│  │ VALUE 1                                              │    │
│  └────────────────────────────────────────────────────┘    │
│                                                             │
│  Graph view options (Time range, Aggregation)               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

**Common Queries:**
```promql
# Service health check
up{service="intake_gateway"} == 1

# Request counts by service
rate(http_requests_total[5m])

# Error rate calculation
(sum(rate(http_requests_total{code=~"5.."}[5m])) / 
 sum(rate(http_requests_total[5m]))) * 100
```

### UI 3: Intake Gateway API (Port 8080)

**Access:** http://localhost:8080/health

#### Health Check Page:
```
┌─────────────────────────────────────────────────────────────┐
│ AgencyOS v4.0.0 - Intake Gateway                            │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Service Status: ✅ Healthy                                 │
│  Version: 4.0.0                                            │
│  Timestamp: 2026-12-12T02:15:30.123Z                      │
│                                                             │
│  Available Endpoints:                                       │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ GET  /health     - Health check endpoint                │ │
│  │ GET  /ready      - Readiness probe                      │ │
│  │ GET  /metrics    - Prometheus metrics                   │ │
│  │ POST /events     - Event ingestion API                  │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                             │
│  Recent Events (Last 10):                                   │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ [2026-12-12 02:15:30] Event received: new-compliance... │ │
│  │ [2026-12-12 02:14:55] Event received: agent-initiation  │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Agent Communication Examples

### Example 1: Qwen Agent First Message

**Qwen sends initialization signal:**
```yaml
signal: resolution
primary_owner: product-steward
supporting_roles:
  - architect
task_goal: Initialize Qwen agent for compliance workflow tasks
inputs:
  - agent-definition.md
constraints:
  - Respect ADR-001 through ADR-015 boundaries
stop_condition: Agent ready to receive signals
handoff_to: product-steward
```

**System responds:**
```yaml
signal: resolution
primary_owner: runtime-truth-keeper
supporting_roles: []
task_goal: Confirm Qwen agent initialized successfully
inputs:
  - initialization-complete.md
constraints:
  - Verify all capabilities are active
stop_condition: Agent ready for task assignment
handoff_to: qwen-agent
```

### Example 2: Qwen Receives Task Assignment

**From Product Steward:**
```yaml
signal: implementation
primary_owner: engineering
supporting_roles:
  - qa-tester
task_goal: Implement document classification enhancement
inputs:
  - requirement-specification.md
constraints:
  - Follow existing code patterns
  - Use TypeScript for all new files
stop_condition: Code reviewed and tested
handoff_to: qwen-agent
```

**Qwen's Response:**
```yaml
signal: implementation
primary_owner: engineering
supporting_roles:
  - qa-tester
task_goal: Implement document classification enhancement per requirements
inputs:
  - implemented-code/
  - test-results/
constraints:
  - All tests passing
  - No security vulnerabilities
stop_condition: Implementation verified
handoff_to: qa-tester
```

### Example 3: Qwen Completes Architecture Design

**From Architect:**
```yaml
signal: structural_design
primary_owner: architect
supporting_roles:
  - engineering
task_goal: Define system boundaries for new agent role
inputs:
  - architecture-proposal.md
constraints:
  - Reference ADR-001 through ADR-015
stop_condition: Architecture decision documented
handoff_to: qwen-agent
```

**Qwen's Output:**
```yaml
signal: structural_design
primary_owner: architect
supporting_roles:
  - engineering
task_goal: Document architecture decision for new agent role
inputs:
  - architecture-decision.md
constraints:
  - Follow ADR documentation standards
stop_condition: Decision documented in canonical folder
handoff_to: qa-tester
```

---

## Common Tasks & Workflows

### Task 1: Send a Signal to Qwen Agent

**Via API:**
```bash
curl -X POST http://localhost:8080/events `
  -H "Content-Type: application/json" `
  -d '{
    "event_type": "task_assignment",
    "payload": {
      "signal_type": "implementation",
      "task_description": "Review and implement document classification",
      "priority": "high",
      "deadline": "2026-12-13T23:59:59Z"
    },
    "correlation_id": "corr-qwen-task-001"
  }'
```

### Task 2: Query System Status

**Via API:**
```bash
# Health check
curl http://localhost:8080/health

# Get all metrics
curl http://localhost:8080/metrics
```

### Task 3: View Audit Trail

**Via Grafana:**
1. Navigate to http://localhost:3000
2. Click "Dashboards" → Select "Audit Trail Viewer"
3. Filter by entity type or time range
4. Review state transitions and compliance evidence

### Task 4: Submit Compliance Evidence

**Via API:**
```bash
curl -X POST http://localhost:8080/events `
  -H "Content-Type: application/json" `
  -d '{
    "event_type": "compliance_evidence",
    "payload": {
      "entity_id": "cr-financial-q4-2026",
      "evidence_type": "audit_report",
      "file_path": "/reports/audit-2026-q4.pdf",
      "checksum_sha256": "abc123..."
    },
    "correlation_id": "corr-evidence-001"
  }'
```

---

## Interactive Demo: Qwen Agent Journey

### Scene 1: Initial Connection

```
┌──────────────────────────────────────────────────────────────┐
│ Qwen Model → Intake Gateway API                              │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  [You] Type this command:                                     │
│  POST http://localhost:8080/events                            │
│                                                               │
│  {                                                            │
│    "event_type": "agent_initialization",                     │
│    "payload": {                                              │
│      "agent_name": "qwen-model",                             │
│      "model_version": "Qwen-3.5-9b"                         │
│    }                                                          │
│  }                                                            │
│                                                               │
│  [System Response]                                            │
│  ✅ Event accepted! Correlation ID: corr-qwen-init-001       │
└──────────────────────────────────────────────────────────────┘
```

### Scene 2: System Acknowledges

```
┌──────────────────────────────────────────────────────────────┐
│ Runner Service → Message Queue                                │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  [System] Routing message to queue:                           │
│  agent.events.agent-initialization                            │
│                                                               │
│  [Runner Service] Processing...                               │
│  ✅ Agent profile created                                      │
│  ✅ Capabilities verified                                     │
│  ──────────────────────────────────────────────────────────   │
│  System ready to receive tasks!                                │
└──────────────────────────────────────────────────────────────┘
```

### Scene 3: Qwen Receives First Task

```
┌──────────────────────────────────────────────────────────────┐
│ Product Steward → Qwen Agent                                  │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  [System] Incoming task assigned:                             │
│  "Review current system architecture"                         │
│                                                               │
│  Available actions:                                           │
│  ✅ Read documentation (docs/ folder)                         │
│  ✅ Analyze service connections                               │
│  ✅ Generate visual diagrams                                   │
│  ✅ Create walkthroughs                                        │
│                                                               │
│  [Qwen] Responding with analysis...                           │
└──────────────────────────────────────────────────────────────┘
```

### Scene 4: Qwen Delivers Results

```
┌──────────────────────────────────────────────────────────────┐
│ Qwen Agent → System Output                                    │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  [Qwen] Complete! Generated:                                  │
│  • Service architecture diagram (MDD)                         │
│  • Usage patterns walkthrough                                 │
│  • Seed data examples                                          │
│  • Onboarding guide                                            │
│                                                               │
│  [System] Delivering outputs to:                              │
│  C:\Users\felix\Desktop\workspace\agencyos_agents\docs/      │
└──────────────────────────────────────────────────────────────┘
```

---

## Quick Reference Commands

### Connect Qwen to System (Choose one method)

**Method 1: Direct API Call**
```bash
curl -X POST http://localhost:8080/events ^
  -H "Content-Type: application/json" ^
  -d '{
    "event_type": "agent_initialization",
    "payload": {
      "agent_name": "qwen-model",
      "model_version": "Qwen-3.5-9b",
      "capabilities": ["code_analysis", "architecture_planning"]
    }
  }'
```

**Method 2: Python Script**
```python
import requests

response = requests.post(
    'http://localhost:8080/events',
    json={
        "event_type": "agent_initialization",
        "payload": {
            "agent_name": "qwen-model",
            "model_version": "Qwen-3.5-9b"
        }
    }
)
print(response.json())
```

**Method 3: PowerShell**
```powershell
$body = @{
    event_type = "agent_initialization"
    payload = @{
        agent_name = "qwen-model"
        model_version = "Qwen-3.5-9b"
    }
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8080/events" -Method Post `
  -Body $body -ContentType "application/json"
```

---

## Troubleshooting

### Issue: "Connection refused" to localhost:8080

**Solution:** Services not started. Run deployment:
```powershell
cd scripts
.\deploy-agencyos-system.sh
```

### Issue: Qwen agent not receiving tasks

**Check:** Message queue connectivity
```bash
# View RabbitMQ queues
docker exec -it rabbitmq rabbitmqctl list_queues name messages_ready messages_pending

# Expected output should show active queues
```

### Issue: Cannot access Grafana

**Solution:** Verify port is accessible
```bash
# Test connection
curl http://localhost:3000/api/health

# If blocked by firewall, allow ports 3000 and 9090
```

---

## Next Steps After Login

1. **Explore Documentation** - Review all files in `docs/` folder
2. **Generate Diagrams** - Request visualizations of service interactions  
3. **Create Walkthroughs** - Ask Qwen to create step-by-step guides for specific workflows
4. **Submit Tasks** - Send signals via API or command line
5. **Monitor Health** - Check Grafana dashboards for system status

---

*Generated for AgencyOS v4.0.0 Compliance Engine Documentation*  
*Last Updated: 2026-12-12*
