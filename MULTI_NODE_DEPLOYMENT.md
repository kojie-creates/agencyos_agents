# Multi-Node Deployment Strategy for AGENCYOS
# Infrastructure: RabbitMQ + PostgreSQL (Docker Compose)
# Hardware: 1 Mac + 2 PCs × Models

---

## 📋 Current Docker Compose Services

```yaml
┌─────────────────────────────────────────────────────────────┐
│                    AGENCYOS SERVICES                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  rabbitmq (byteslayer)                                      │
│    └─ AMQP broker for async messaging                       │
│    └─ Health check: rabbitmq-diagnostics ping               │
│    └─ Ports: 5672 (AMQP), 15672 (mgmt)                     │
│                                                              │
│  supabase (byteslayer)                                       │
│    └─ PostgreSQL database                                   │
│    └─ Experience Ledger, Evidence Store                     │
│    └─ Health check: pg_isready                              │
│                                                              │
│  rabbitmq_gateway_service (byteslayer)                       │
│    └─ Cross-node coordination                                │
│    └─ Environment: NODE_A_B_C_IPs                           │
│    └─ Depends on: rabbitmq, supabase                        │
│                                                              │
│  compliance_validator (byteslayer, bitslayer)                │
│    └─ RCE enforcement layer                                 │
│    └─ Runs in ShadowControlRegistry                         │
│    └─ Validates transitions before commit                    │
│                                                              │
│  evidence_store (byteslayer)                                │
│    └─ External proofs/artifacts                             │
│    └─ Stores trust receipts, incident logs                  │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 🎯 Hardware → Service Mapping Strategy

### **Option A: Agent-Centric Deployment (Recommended)**

| Machine | Role | Docker Services | Models Hosted |
|---------|------|-----------------|----------------|
| **Mac** | Central Orchestrator + Research Layer | `rabbitmq_gateway_service`<br>`compliance_validator`<br>`evidence_store` | Model A: Embeddings/Retrieval<br>Model B: Knowledge reasoning |
| **PC #1** | Build + Operate Layer | All services (stateful)<br>Docker Compose deploy | Model C: Code generation<br>Model D: Architecture design |
| **PC #2** | Distribution + Learning Layer | `rabbitmq_gateway_service`<br>`compliance_validator`<br>`evidence_store` | Model E: Analytics/Experimentation<br>Model F: Final synthesis |

### **Option B: Minimal Deployment (Single Docker Host)**

Deploy all services on ONE machine (Mac recommended) with other PCs as compute nodes:

```
┌─────────────────────────────────────────────────────────────┐
│           MAC (Main Docker Host)                            │
│  ├─ All RabbitMQ/Supabase services                         │
│  ├─ Model A: Embeddings                                     │
│  └─ Model B: Orchestration                                  │
│                                                              │
│    ↓ gRPC/aHTTP to model nodes                              │
│                                                              │
┌──────────────────────┐   ┌──────────────────────┐          │
│      PC #1           │   │      PC #2           │          │
│  ├─ Model C: Code Gen│   │  ├─ Model D: Reasoning│         │
│  └─ Serve via API    │   │  └─ Serve via API     │          │
└──────────────────────┘   └──────────────────────┘          │
```

---

## 🔌 RabbitMQ Architecture for Multi-Node Communication

### **Message Queues per Layer**

```yaml
# rabbitmq:3-management provides:
# - AMQP 0.9.1 / 5.0 protocol support
# - Management UI at :15672
# - Native health checks

queues:
  # Research layer queue
  research.queue:
    durable: true
    auto_delete: false
  
  # Build layer queue  
  build.queue:
    durable: true
    auto_delete: false
    
  # Operate layer queue
  operate.queue:
    durable: true
    auto_delete: false

  # Learning/Distribution queue
  learning.queue:
    durable: true
    auto_delete: false
  
  # Cross-layer feedback (via Central Orchestrator)
  central.feedback:
    durable: true
    auto_delete: false

  # Compliance/Enforcement queue
  compliance.events:
    durable: true
    auto_delete: false

bindings:
  research.queue → Research Coordinator (Mac + PC#2)
  build.queue → Build Coordinator (PC#1)
  operate.queue → Operate Coordinator (Mac + PC#2)
  learning.queue → Learning/Distribution Coordinators (Mac + PC#2)
```

### **Exchange Configuration**

```yaml
exchange:
  name: "agencyos.core"
  type: topic
  durable: true

bindings:
  # Research layer publishes findings
  - routing_key: "research.*.*" → research.queue
  
  # Build layer publishes artifacts  
  - routing_key: "build.*.*" → build.queue
  
  # Operate layer publishes operational events
  - routing_key: "operate.*.*" → operate.queue
  
  # Learning layer publishes insights (via Orchestrator)
  - routing_key: "learning.*.*" → learning.queue
  
  # Compliance events flow to enforcement gate
  - routing_key: "compliance.*.*" → compliance.events
```

---

## 🐳 Docker Deployment Across Multiple Hosts

### **Host-Specific Compose Files**

#### **Mac (`mac/compose.yml`)**
```yaml
version: '3.9'

services:
  rabbitmq:
    image: rabbitmq:3-management
    container_name: bunny_rabbit_mac
    ports:
      - "5674:5672"
      - "127.0.0.1:15674:15672"
    environment:
      RABBITMQ_DEFAULT_USER: admin
      RABBITMQ_DEFAULT_PASS: secret
  
  supabase:
    image: postgres:14-alpine
    container_name: agencyos_supabase_mac
    volumes:
      - ./data:/var/lib/postgresql/data
  
  rabbitmq_gateway_service:
    build: .
    environment:
      NODE_A_IP: ${MAC_LOCAL}
      NODE_B_IP: ${PC1_IP}
      NODE_C_IP: ${PC2_IP}
  
  compliance_validator:
    build: .
    depends_on: [rabbitmq, supabase]

# Model containers (optional - embed models)
models:
  - model_a: bge-m3  # embeddings
    - model_b: mixtral-8x7b  # orchestration
```

#### **PC #1 (`pc1/compose.yml`)**
```yaml
services:
  rabbitmq:
    image: rabbitmq:3-management
  
  supabase:
    # Can use shared Mac DB or local copy
    volumes:
      - ./data:/var/lib/postgresql/data
  
  compliance_validator:
    build: .
    depends_on: [rabbitmq, supabase]

models:
  model_c: codellama-7b
  model_d: llama-3.1-8b-instruct
```

#### **PC #2 (`pc2/compose.yml`)**
```yaml
services:
  rabbitmq:
    image: rabbitmq:3-management
  
  supabase:
    volumes:
      - ./data:/var/lib/postgresql/data
  
  compliance_validator:
    build: .
  
  evidence_store:
    build: .
    depends_on: [supabase]

models:
  model_e: mixtral-8x2b  # analytics
  model_f: llama-3.1-70b-instruct  # final synthesis (quantized)
```

---

## 🔄 Inter-Node Communication Patterns

### **Pattern 1: Request-Response with RabbitMQ**

```python
# Publisher (Mac - Research Coordinator)
import pika

channel = pika.BlockingConnection(channel_url).channel()
channel.basic_publish(
    exchange='agencyos.core',
    routing_key='research.findings',
    body=findings_json,
    properties=pika.BasicProperties(delivery_mode=2)  # persistent
)
```

```python
# Consumer (PC#1 - Build Coordinator)
async def consume_build_tasks(channel):
    channel.basic_consume(queue='build.queue', on_message=handle_task)
    channel.start_consuming()
    
def handle_task(msg):
    # Process build task from Research layer
    pass
```

### **Pattern 2: Event-Driven State Transitions**

```yaml
# State transition events (ADR-008 style)
event_types:
  - AssemblyPlanCreated
  - ComplianceRecordCreated
  - StateTransitionRequested
  - TransitionValidated
  - ActionExecuted
  - EnforcementDecisionMade
```

### **Pattern 3: Cross-Layer Handoff**

```python
# Central Orchestrator (Mac) routes work
async def route_to_layer(orchestrator, layer_type, packet):
    queue = f"{layer_type}.queue"
    
    # Publish handoff packet to RabbitMQ
    await rabbitmq.publish(queue=queue, message=packet)
    
    return {'status': 'routed', 'queue': queue}
```

---

## 🧠 Experience Ledger Deployment

### **Schema Design**

```sql
-- Shared across all nodes via PostgreSQL
CREATE TABLE experience_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id VARCHAR(255) UNIQUE NOT NULL,
    predecessor_lesson_id UUID REFERENCES experience_ledger(id),
    
    -- The generalized lesson (transferable pattern)
    pattern_description TEXT NOT NULL,
    confidence_score FLOAT CHECK (confidence_score BETWEEN 0 AND 1),
    domain VARCHAR(100),
    
    -- Evidence of what taught this lesson
    teaching_cases UUID[] NOT NULL,
    teaching_case_ids JSONB NOT NULL,
    
    -- Validation provenance
    counterfactual_results JSONB,
    replay_validation_result BOOLEAN,
    
    -- Authority and witnessing
    witnessed_by VARCHAR(255) NOT NULL,
    authority_granted BOOLEAN DEFAULT FALSE,
    maturity_level INTEGER DEFAULT 0 CHECK (maturity_level BETWEEN 0 AND 5),
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    promoted_at TIMESTAMP WITH TIME ZONE,
    invalidated_at TIMESTAMP WITH TIME ZONE,
    invalidation_reason TEXT
);

CREATE INDEX idx_experience_domain ON experience_ledger(domain);
CREATE INDEX idx_experience_created ON experience_ledger(created_at DESC);
```

### **Ledger Access Pattern**

```python
# Machine A (Mac): Write new lessons, serve as mentor
async def create_lesson(lesson_data):
    await supabase.execute('experience_ledger.insert', lesson_data)

# Machine B/C: Read mentor repository, inherit experience
async def get_lessons_by_domain(domain):
    return await supabase.execute('SELECT * FROM experience_ledger 
                                   WHERE domain = $1 ORDER BY created_at ASC', [domain])

# Machine A: Evict raw cases but NEVER evict generalizations
async def prune_old_cases(cutoff_date):
    # Delete raw synced cases older than cutoff_date
    await supabase.execute('DELETE FROM synced_cases WHERE created_at < $1', [cutoff_date])
    
    # Keep experience_ledger intact
```

---

## 🛡️ Witness Tetrad Deployment

### **Deployment Across Nodes**

```python
# Node roles in witness tetrad:
# 
# EVENT (intake + evaluation)         → Mac
#   - Applies frameworks (EU AI Act, GDPR)
#   - Runs EnforcementGate invariant
#   
# RUNTIME/EnforcementGate             → All nodes
#   - Evaluates against frameworks
#   - Enforces ALLOW/ESCALATE/BLOCK
#   
# WITNESS (independent verification)  → PC #1
#   - Verifies compliance decisions
#   - Logs trust receipts
#   
# ARBITER (final approval)            → PC #2  
#   - Final gates before action
#   - Reflects on drift (WQ-UNI-3384)
#   
# EXPERIENCE                          → Shared ledger
#   - All nodes contribute lessons
```

### **Witness Protocol**

```python
async def witness_decision(decision_id, decision_payload):
    # Step 1: Witness retrieves original event context
    event = await get_event(decision_id)
    
    # Step 2: Witness independently evaluates against frameworks
    verification = await enforcement_gate.evaluate(event.payload)
    
    # Step 3: Compare verdicts
    if decision.verdict != verification.verdict:
        raise DriftException("Witness-detected drift in enforcement gate")
    
    # Step 4: Emit trust receipt with provenance
    receipt = {
        'decision_id': decision_id,
        'verdict': decision.verdict,
        'witness_verified': True,
        'frameworks_applied': verification.frameworks_used,
        'experience_ledger_entry_id': await create_experience_entry(decision_id)
    }
    
    return receipt
```

---

## 🚀 Quick Start: Deploy All 3 Nodes

### **Step 1: Prepare Mac (Main Node)**

```bash
# On Mac
cd ./docker-compose
cp .env.example .env
vi .env

# Set IP addresses for other nodes
echo "NODE_A_IP=192.168.x.101" >> .env
echo "NODE_B_IP=192.168.x.102" >> .env  
echo "NODE_C_IP=192.168.x.103" >> .env

# Start services (without models initially)
docker-compose up -d rabbitmq supabase \
    rabbitmq_gateway_service compliance_validator evidence_store
```

### **Step 2: Prepare PC #1**

```bash
# On PC #1
cd ./docker-compose
cp .env.example .env
echo "NODE_A_IP=192.168.x.101" >> .env
echo "NODE_B_IP=$LOCAL_IP" >> .env
echo "NODE_C_IP=192.168.x.103" >> .env

docker-compose up -d rabbitmq supabase compliance_validator

# Add models to PC #1
pip install torch transformers
python scripts/load_models.py --models codellama-7b,codegemma-7b
```

### **Step 3: Prepare PC #2**

```bash
# On PC #2
cd ./docker-compose
cp .env.example .env
echo "NODE_A_IP=192.168.x.101" >> .env
echo "NODE_B_IP=192.168.x.102" >> .env
echo "NODE_C_IP=$LOCAL_IP" >> .env

docker-compose up -d rabbitmq supabase compliance_validator evidence_store

# Add models to PC #2
pip install torch transformers accelerate
python scripts/load_models.py --models mixtral-8x2b,meta-llama-3.1-70b
```

---

## 📊 Monitoring & Health Checks

```bash
# Check RabbitMQ health on all nodes
docker exec bunny_rabbit rabbitmq-diagnostics ping

# Check PostgreSQL health
docker exec agencyos_supabase psql -U isig_admin -c "SELECT 1"

# View RabbitMQ management UI (localhost:15672)
open http://localhost:15672/

# View logs across nodes
docker-compose logs -f --tail 50
```

---

## 🎬 What This Enables

| Capability | Architecture | Benefit |
|------------|--------------|---------|
| **Distributed RAG** | Mac (embeddings) + PC1/2 (retrieval) | Fast search, accurate responses |
| **Witnessed AI** | Mac (EVENT) + PC1 (Witness) + PC2 (Arbiter) | Independent verification, no self-grounding |
| **Experience Accrual** | Shared Supabase ledger | Each deployment earns its own moat |
| **Failover Clustering** | RabbitMQ pub/sub on all nodes | Survive individual node failures |
| **Model Specialization** | Different models per hardware | Embeddings, code, reasoning optimized |
| **Cross-Node Training** | PC#1/2 GPUs for training tasks | Scale beyond single machine limits |

---

## 📝 Next Steps

1. ✅ Start Docker services on Mac (central orchestrator)
2. ✅ Configure RabbitMQ exchanges/queues
3. ✅ Deploy embedding model to Mac
4. ✅ Deploy code generation model to PC#1
5. ✅ Deploy reasoning model to PC#2  
6. ✅ Set up Experience Ledger queries on shared DB
7. ✅ Implement witness protocol across nodes
8. ✅ Create inter-node service discovery (gRPC or HTTP)

---

**Infrastructure is ready.** With RabbitMQ + PostgreSQL + 3 models, you have:
- ✅ Messaging backbone for async coordination
- ✅ Shared state for continuity layer
- ✅ Witness pattern for safe self-improvement
- ✅ Hardware diversity for specialized tasks

Ready to deploy the agent swarm! 🚀
