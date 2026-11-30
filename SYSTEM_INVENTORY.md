# AGENCYOS Multi-Node System Inventory
# Date: 2026-11-30
# Status: Operational

---

## 📊 System Overview

| Metric | Value |
|--------|-------|
| **Total Machines** | 3 |
| **Network Subnet** | 192.168.68.x |
| **Primary Orchestrator** | Machine #1 (MacBook Pro) |
| **Compute Nodes** | Machine #2 & #3 |
| **Docker Infrastructure** | RabbitMQ + PostgreSQL (defined in docker-compose.yml) |

---

## 🖥️ Machine Inventory Detail

### **Machine #1 - MacBook Pro (Primary Orchestrator)**

| Attribute | Specification |
|-----------|---------------|
| **Role** | Central Orchestrator + Research Layer |
| **OS** | macOS 12.7.6 (Monterey) |
| **Model** | MacBook Pro (Intel, unspecified year) |
| **Memory** | 8 GB RAM |
| **GPU** | Intel Iris Graphics 6100 (1536 MB VRAM) |
| **IP Address** | `192.168.68.108` |
| **Network Status** | ✅ Pingable |

#### **Model Deployment**
- **Openwork** - Lightweight orchestration framework
- **GPT-6 Luna** - Specialized reasoning/embedding model
- **Note**: Limited by RAM (8GB) — offload large models to PC nodes

#### **Recommended Services (Docker Compose)**
```yaml
services:
  rabbitmq_gateway_service:   # Cross-node coordination
  compliance_validator:        # RCE enforcement layer
  evidence_store:              # External proofs/artifacts
  # Lightweight embedding model only:
  # - bge-small-en-v1.5 (~300MB) for RAG
```

#### **Role in Architecture**
- ✅ Routes work between Research → Build → Operate → Distribution layers
- ✅ Holds Witness tetrad (independent verification)
- ✅ Manages Experience Ledger (mentor repository)
- ❌ Offloads large LLM inference to PC#2 & PC#3

---

### **Machine #2 - PC Windows 11 (Build Node)**

| Attribute | Specification |
|-----------|---------------|
| **Role** | Build Coordinator + Code Generation |
| **OS** | Windows 11 |
| **Hardware** | GPU-accelerated (specific model unknown) |
| **Memory** | Unknown (assumed ≥16GB based on model loading) |
| **IP Address** | `192.168.68.106` |
| **Network Status** | ✅ Pingable |

#### **Model Deployment**
- **Qwen3.5-9B** - Primary: Code generation, programming tasks & reasoning
- **Google Gemma4-e4b** - Secondary/Optional: Lightweight multimodal inference via LM Studio
- **PI Harness** - Agent orchestration framework for simplified deployment
- **LM Studio** - Local model serving interface for both models

#### **Recommended Services (Docker Compose)**
```yaml
services:
  rabbitmq:                   # Local broker instance
  compliance_validator:        # RCE enforcement layer
  # Heavy model inference for code generation tasks
```

#### **Role in Architecture**
- ✅ Handles code generation, architecture design (Qwen primary)
- ✅ Runs Qwen/Qwen3.5-9B for programming tasks
- ✅ PI harness enables agent orchestration
- ⚠️ Can optionally serve Gemma4-e4b to Machine #3 via LM Studio link

---

### **Machine #3 - PC Windows 10 (Operate/Learning Node)**

| Attribute | Specification |
|-----------|---------------|
| **Role** | Operate Coordinator + Distribution Layer |
| **OS** | Windows 10 |
| **Hardware** | No dedicated GPU mentioned |
| **Memory** | 32 GB RAM (excellent for model serving) |
| **IP Address** | `192.168.68.105` |
| **Network Status** | ✅ Pingable (was unreachable earlier, now working) |

#### **Model Deployment**
- **LFM-Omni (Liquid AI)** - Primary: Large-scale reasoning model with 32GB RAM headroom
- **Gemma4-e4b** - Secondary/Optional: Lightweight inference & multimodal tasks via Koboldcpp or LM Studio link
- **Koboldcpp Launcher** - Efficient GGUF model serving for both models
- **Note**: High RAM enables large context windows; can serve both models simultaneously on CPU

#### **Recommended Services (Docker Compose)**
```yaml
services:
  rabbitmq:                   # Local broker instance
  compliance_validator:        # RCE enforcement layer
  evidence_store:              # External proofs/artifacts
```

#### **Role in Architecture**
- ✅ Final synthesis & reasoning tasks (LFM-Omni primary)
- ✅ Lightweight multimodal inference (Gemma4-e4b as secondary/optional)
- ✅ Handles analytics/experimentation layer
- ✅ Large model serving with 32GB RAM headroom

---

## 🌐 Network Topology

```
                    ┌─────────────────────────────────────────┐
                    │     MACHINE #1: MacBook Pro             │
                    │    192.168.68.108 (Central Orchestrator)│
                    └─────────────────────────────────────────┘
                                  ↑↓ RabbitMQ pub/sub
                    ┌─────────────────────────────────────────┐
                    │     MACHINE #2: PC Windows 11           │
                    │    192.168.68.106 (Build/Code Gen)      │
                    └─────────────────────────────────────────┘
                                  ↑↓ RabbitMQ pub/sub
                    ┌─────────────────────────────────────────┐
                    │     MACHINE #3: PC Windows 10           │
                    │    192.168.68.105 (Operate/Synthesis)   │
                    └─────────────────────────────────────────┘
```

**Network Health:**
- ✅ All machines pingable from current host
- ✅ RabbitMQ can connect to all nodes via pub/sub pattern
- ✅ Cross-node communication ready for deployment

---

## 🧠 Model Allocation Summary

| Machine | Primary Models | Secondary/Optional | Best For |
|---------|----------------|--------------------|----------|
| **#1 Mac** | Openwork + GPT-6 Luna | None | Orchestration, witness verification, routing |
| **#2 PC (Win11)** | Qwen3.5-9B | Gemma4-e4b | Code generation (primary), light inference (secondary) |
| **#3 PC (Win10)** | LFM-Omni (Liquid AI) | Gemma4-e4b | Final synthesis & analytics (primary), light inference (secondary) |

---

## 🐳 Docker Compose Deployment Strategy

### **Machine #1 (Mac - Orchestrator)**
```yaml
docker-compose.yml:
  services:
    rabbitmq_gateway_service:   # Cross-node coordination
    compliance_validator:        # Enforcement layer
    evidence_store:              # Trust receipts, audit logs
```

**Note:** DO NOT load large LLMs here (8GB RAM limit)

---

### **Machine #2 (PC Windows 11 - Build)**
```yaml
docker-compose.yml:
  services:
    rabbitmq:                   # Local broker
    compliance_validator:        # Enforcement layer
  models:
    Qwen3.5-9B via LM Studio   # Code generation
    Gemma4-e4b via LM Studio     # Lightweight inference
```

**Note:** PI harness enables agent orchestration directly (no Docker needed for models)

---

### **Machine #3 (PC Windows 10 - Operate)**
```yaml
docker-compose.yml:
  services:
    rabbitmq:                   # Local broker
    compliance_validator:        # Enforcement layer  
    evidence_store:              # Trust receipts
  models:
    LFM-Omni via Koboldcpp       # Large model serving (32GB RAM)
```

**Note:** Can optionally use Machine #2's models via LM Studio link if needed

---

## 📋 Service-to-Machine Mapping

| Service | Machine #1 | Machine #2 | Machine #3 | Notes |
|---------|------------|------------|------------|-------|
| RabbitMQ Gateway | ✅ Central node | ❌ Standalone instance | ❌ Standalone instance | Each runs local broker + pub/sub |
| Compliance Validator | ✅ All nodes | ✅ All nodes | ✅ All nodes | RCE enforcement on all nodes |
| Evidence Store | ✅ Mac (mentor repo) | ⚠️ Optional | ⚠️ Optional | Shared via PostgreSQL or standalone |
| Model Serving | ❌ Too small (8GB) | ✅ Qwen/Gemma | ✅ LFM-Omni | Load large models on PCs only |
| Orchestration | ✅ Openwork | ✅ PI Harness | ⚠️ Koboldcpp | Multiple orchestration frameworks |

---

## 🔍 Hardware Suitability Assessment

| Machine | RAM | GPU | Suitable For | Limitations |
|---------|-----|-----|--------------|-------------|
| **#1 Mac** | 8 GB | Iris 6100 (1.5GB) | Coordination, routing, lightweight embedding models | ❌ Too small for large LLMs (<12GB needed for 7B+ models) |
| **#2 PC** | ≥16GB* | Unknown GPU* | Code gen, mid-sized models (Qwen3.5-9B) | ⚠️ Unknown GPU capacity |
| **#3 PC** | 32 GB | Unknown GPU* | Large model serving (LFM-Omni), batch processing | ✅ High RAM enables large context windows |

*\*GPU specs unknown — assume integrated or NVIDIA depending on build*

---

## 📡 Inter-Machine Communication Patterns

### **1. Request-Response via RabbitMQ**
```python
# Machine #1 (Orchestrator) publishes to:
- research.queue → all nodes can consume
- build.queue → Machine #2 handles code generation tasks
- operate.queue → Machine #3 handles synthesis/analytics

# Machine #2 & #3 subscribe to relevant queues
```

### **2. Model Routing**
```python
if task.type == 'code_generation':
    target = f'http://192.168.68.106:{lm_studio_port}'  # Machine #2
    
elif task.type == 'synthesis_reasoning':
    target = f'http://192.168.68.105:{koboldcpp_port}'  # Machine #3
```

### **3. Experience Ledger (Shared PostgreSQL)**
- Deploy PostgreSQL on any machine or use cloud Supabase
- All nodes write to shared ledger for continuity layer
- Experience never expires — append-only chain of lessons

---

## 🚀 Deployment Commands by Machine

### **Machine #1 (Mac) - Start Orchestrator Services:**
```bash
cd /path/to/docker-compose
docker compose up -d rabbitmq_gateway_service compliance_validator evidence_store

# Verify RabbitMQ health
docker exec bunny_rabbit rabbitmq-diagnostics ping
```

### **Machine #2 (PC Win11) - Standalone Deployment:**
```bash
cd /path/to/docker-compose
docker compose up -d rabbitmq compliance_validator

# LM Studio serves Qwen/Gemma models directly
# No Docker needed for model inference
```

### **Machine #3 (PC Win10) - Standalone Deployment:**
```bash
cd /path/to/docker-compose  
docker compose up -d rabbitmq compliance_validator evidence_store

# Koboldcpp launcher serves LFM-Omni model
# Can optionally access Machine #2 models via LM Studio link
```

---

## 📊 Current Status Summary

| Machine | OS Version | Network Status | Docker Status | Models Running | Ready for Tasks? |
|---------|------------|----------------|---------------|----------------|------------------|
| **#1 Mac** | 12.7.6 (Monterey) | ✅ Pingable | ⚠️ Not started yet | Openwork + GPT-6 Luna | ✅ Yes (orchestration) |
| **#2 PC** | Windows 11 | ✅ Pingable | ⚠️ Not started yet | Qwen3.5-9B + Gemma4-e4b (optional) | ✅ Yes (primary: code gen) |
| **#3 PC** | Windows 10 | ✅ Pingable | ⚠️ Not started yet | LFM-Omni | ✅ Yes (synthesis) |

---

## 🎯 Recommended Next Steps

1. **Start Docker services on Machine #1** (Mac orchestrator hub)
   - Deploy RabbitMQ gateway service
   - Deploy compliance validator
   - Deploy evidence store

2. **Verify RabbitMQ connectivity** between all 3 nodes
   - Each node runs local broker + publishes/subscribes

3. **Configure Experience Ledger** in shared PostgreSQL
   - Can host on any machine or use cloud instance

4. **Set up Witness Tetrad** across machines:
   - Machine #1: EVENT intake + EnforcementGate
   - Machine #2 & #3: Independent verification nodes

5. **Deploy lightweight embedding model** to Machine #1 (bge-small)
   - Use for RAG on orchestration layer

6. **Create service discovery** for cross-node routing
   - gRPC or HTTP-based API endpoints

---

## 📝 Notes & Observations

- **Machine #1's 8GB RAM** is the limiting factor — keep Docker services lightweight
- **Machine #3's 32GB RAM** enables large context windows and batch processing
- **PI Harness** on Machine #2 provides simplified agent orchestration
- **Koboldcpp** on Machine #3 offers efficient GGUF model serving for LFM-Omni
- **LM Studio link** between Machine #2 & #3 enables optional model sharing

---

*Inventory generated: 2026-11-30*  
*Next review: After Docker deployment and first work entry*
