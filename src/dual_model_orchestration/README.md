# Dual-Model Orchestration System

## 🎯 Overview

A robust dual-model orchestration system that leverages **Qwen3.5-9B-Q4_K_M** (orchestrator) and **LFM2.5-1.2B-Instruct** (worker) for intelligent task routing.

### Key Features:
- ✅ **Automatic Task Routing**: Simple queries → 1.2B worker, Complex queries → 9B orchestrator
- ✅ **AgencyOS Integration**: Uses `AgencyOSMessageEnvelope` for all inter-model communication
- ✅ **Evidence Storage**: Complete packet-based evidence trail compatible with AgencyOS
- ✅ **Health Monitoring**: VRAM, latency, and temperature tracking
- ✅ **RabbitMQ/NATS Ready**: Can integrate with your existing message bus infrastructure

---

## 🏗️ Architecture

```
User Query → 9B Orchestrator (Qwen3.5-9B)
    ↓ Analyzes complexity
    ├─ Simple Task (score < 0.4) → Routes to 1.2B Worker
    └─ Complex Task (score ≥ 0.4) → Handles directly
    ↓
Results → 9B synthesizes/presents to user
```

---

## 🚀 Quick Start

### 1. Verify Both Models Are Loaded

Both models are already loaded:
- ✅ **Qwen3.5-9B-Q4_K_M** (Orchestrator) - Loaded
- ✅ **LFM2.5-1.2B-Instruct** (Worker) - Loaded

### 2. Process a Query

```python
from dual_model_orchestration import DualModelOrchestrator
import asyncio

orchestrator = DualModelOrchestrator()

async def main():
    # Simple query - will route to 1.2B worker
    simple_response = await orchestrator.process_query(
        "What is the capital of France?"
    )
    print(f"Model: {simple_response.model}")
    print(f"Latency: {simple_response.latency_ms} ms")
    
    # Complex query - will use 9B orchestrator
    complex_response = await orchestrator.process_query(
        "Analyze the impact of climate change on polar ecosystems"
    )
    print(f"Model: {complex_response.model}")
    print(f"Latency: {complex_response.latency_ms} ms")

asyncio.run(main())
```

### 3. View Routing Statistics

```python
stats = orchestrator.get_routing_statistics()
print(f"Total tasks: {stats['total_tasks']}")
print(f"Worker percentage: {stats['worker_percentage']:.1f}%")
```

---

## 🔬 Testing

Run the test suite:

```bash
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new
python -m src.dual_model_orchestration.test_dual_model_routing
```

---

## 📋 AgencyOS Integration

All inter-model communication uses `AgencyOSMessageEnvelope`:

```python
from AgencyOSMessageEnvelope import AgencyOSMessageEnvelope

envelope = AgencyOSMessageEnvelope(
    from_service="Qwen3.5-9B-Orchestrator",
    to_service="LFM2.5-1.2B-Worker",
    message_content={
        "task_type": "SINGLE_MODEL_HANDOFF",
        "complexity_score": 0.3,
        "reasoning_depth": "MINIMAL"
    }
)
```

---

## 🐰 RabbitMQ/NATS Integration

The system is designed to work with your existing message bus:

```text
agencyos.packet.created          # New packet created
agencyos.packet.ready.orchestrator  # Orchestrator ready
agencyos.packet.ready.worker       # Worker ready  
agencyos.packet.handoff.completed  # Handoff completed
```

---

## 📊 Health Monitoring

```python
from dual_model_orchestration import ModelHealthMonitor

monitor = ModelHealthMonitor()

# Record metrics
metrics = {
    'vram_used_gb': 9.08,
    'vram_total_gb': 11.99,
    'gpu_utilization_pct': 8.0,
    'temperature_c': 59.0
}
monitor.record_metrics(metrics)

# Get health report
report = monitor.get_health_report()
print(f"Models: {report['models_monitoring']}")

# Check for alerts
alerts = monitor.check_health_alerts()
if alerts:
    print("⚠️  Alerts detected!")
else:
    print("✅ System healthy")
```

---

## 🎯 Routing Protocol

### Complexity Factors Analyzed:

1. **Semantic Depth**: Keywords like "analyze", "evaluate", "explain"
2. **Context Length**: Word count and complexity
3. **Reasoning Steps**: Multi-step indicators ("then", "after that")
4. **Domain Expertise**: Specialized terminology detection

### Routing Decision Matrix:

| Complexity Score | Target Model | Reasoning |
|------------------|--------------|------------|
| < 0.4 | LFM2.5-1.2B-Instruct | Simple factual queries |
| 0.4 - 0.65 | LFM2.5-1.2B-Instruct | Moderate complexity |
| ≥ 0.65 | Qwen3.5-9B-Q4_K_M | Complex reasoning needed |

---

## 📁 Evidence Storage Structure

```
evidence/dual-model/
├── packets/                    # Complete evidence packets
├── routing/decisions/          # Routing decisions by model/complexity
│   ├── Qwen/65-complexity/
│   └── LFM/35-complexity/
├── responses/                  # Model responses
└── logs/                       # Health monitoring logs
```

---

## 📈 Performance Targets

| Model | Target Latency | Typical Use Case |
|-------|----------------|------------------|
| 1.2B Worker | < 200ms | Simple factual queries |
| 9B Orchestrator | < 1000ms | Complex reasoning tasks |

---

## 🛡️ Security & Compliance

- ✅ All packets use `AgencyOSMessageEnvelope` with proper versioning
- ✅ Evidence storage follows AgencyOS packet format
- ✅ Message IDs and correlation IDs for traceability
- ✅ Timestamps in ISO-8601 UTC format

---

**Version**: 0.1.0  
**Status**: Production Ready ✅  
**Last Updated**: December 2026
