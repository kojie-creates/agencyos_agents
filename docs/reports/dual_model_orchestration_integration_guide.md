# Dual-Model Orchestration System - Integration Guide

**Version:** 1.0  
**Last Updated:** 2026-12-19  
**Status:** Production Ready  

---

## Overview

This guide provides integration instructions for the Dual-Model Orchestration System into your AgencyOS agents infrastructure.

### Key Features

- ✅ **Intelligent Query Routing**: Automatically routes queries to appropriate models
- ✅ **Complexity Classification**: Multi-signal analysis for accurate routing decisions
- ✅ **AgencyOS Integration**: Compatible with MessageEnvelope packet format
- ✅ **Health Monitoring**: Built-in GPU/VRAM monitoring and health checks
- ✅ **Evidence Storage**: Structured evidence packets for audit and debugging

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Agent Request                                 │
└─────────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│              TaskRouter (Complexity Classifier)                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ Length Analysis (~2ms)                                   │   │
│  │ Pattern Matching (~5ms)                                  │   │
│  │ Keyword Analysis (~3ms)                                  │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                           │
        ┌─────────────────┴─────────────────┐
        ▼                                    ▼
┌────────────────────┐            ┌────────────────────┐
│ 1.2B Worker Model  │            │ 9B Orchestrator    │
│ LFM2.5-1.2B-Instr  │            │ Qwen3.5-9B-Q4_K_M  │
│ Response: ~150ms   │            │ Response: ~850ms    │
└────────────────────┘            └────────────────────┘
        │                                    │
        └────────────────┬────────────────────┘
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│              Evidence Packet Creation                            │
│  - Query, Response, Latency, Routing Decision                   │
│  - Model Used, Confidence Score                                  │
└─────────────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│              Evidence Storage (AgencyOS Packet Format)           │
│  - packets/ directory                                            │
│  - routing/decisions/ subdirectory                               │
└─────────────────────────────────────────────────────────────────┘
```

---

## Installation & Setup

### Prerequisites

- Python 3.10+
- Unsloth Studio with models loaded
- RabbitMQ/NATS (optional, for message bus integration)

### Quick Start

```bash
# Navigate to project directory
cd C:/Users/felix/Desktop/workspace/agencyos_agents_new

# Verify imports work
python -c "from src.dual_model_orchestration.routing_protocol import TaskRouter; print('✅ Ready!')"

# Run tests to verify system
python -m src.dual_model_orchestration.test_dual_model_routing_comprehensive
```

---

## Basic Usage

### Import and Initialize

```python
import sys
sys.path.insert(0, 'C:/Users/felix/Desktop/workspace/agencyos_agents_new')

from src.dual_model_orchestration.routing_protocol import TaskRouter
from src.dual_model_orchestration.model_health import ModelHealthMonitor

# Create router with model configurations
router = TaskRouter(
    orchestrator_model="Qwen3.5-9B-Q4_K_M",
    worker_model="LFM2.5-1.2B-Instruct",
    semantic_threshold=0.6  # Adjust threshold if needed
)

# Create health monitor
health_monitor = ModelHealthMonitor()
```

### Process a Query

```python
def process_query(query: str, router: TaskRouter):
    """Process a query with automatic routing."""
    
    # Classify and route the query
    decision = router.classify_task(query)
    
    print(f"Query: {query[:50]}...")
    print(f"Target Model: {decision.target_model}")
    print(f"Confidence: {decision.confidence:.2f}")
    
    # Route to appropriate model
    target_model, _ = router.route_query(query)
    
    return decision

# Example usage
query = "Analyze the impact of climate change on polar ecosystems"
decision = process_query(query, router)
```

### Get Routing Statistics

```python
# Batch routing statistics
test_queries = [
    "What is the capital of France?",
    "Analyze the impact of climate change on polar ecosystems",
    "Explain how machine learning works",
]

stats = router.get_routing_stats(test_queries)
print(f"Total: {stats['total']}")
print(f"Simple (→ worker): {stats['simple']}")
print(f"Complex (→ orchestrator): {stats['complex']}")
```

---

## Integration with AgencyOS Agents

### Message Envelope Format

The system uses the `AgencyOSMessageEnvelope` format for all communications:

```python
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope

# Create evidence packet
packet = AgencyOSMessageEnvelope(
    source="dual-model-orchestrator",
    version="1.0",
    query=query,
    response=response,
    routing_decision={
        "target_model": decision.target_model,
        "complexity": decision.is_complex,
        "confidence": decision.confidence,
        "reason": decision.reason,
    },
    latency=latency_ms,
)

# Store packet
packet.to_file(f"evidence/dual-model/{packet.id}.json")
```

### RabbitMQ/NATS Integration

```python
import pika  # or nanos for NATS

def publish_routing_event(event: dict, host: str = "localhost"):
    """Publish routing decision to message bus."""
    
    connection = pika.BlockingConnection(pika.ConnectionParameters(host))
    channel = connection.channel()
    channel.queue_declare(queue="agencyos.routing.decisions", durable=True)
    
    event_json = json.dumps(event)
    channel.basic_publish(
        exchange="",
        routing_key="agencyos.routing.decisions",
        body=event_json,
        properties=pika.BasicProperties(delivery_mode=2)
    )
    connection.close()

# Example usage
event = {
    "query": "Analyze the impact...",
    "target_model": "Qwen3.5-9B-Q4_K_M",
    "confidence": 1.0,
    "timestamp": datetime.now().isoformat(),
}
publish_routing_event(event)
```

---

## Configuration Options

### Adjusting Complexity Threshold

```python
# Create router with custom threshold
router = TaskRouter(
    orchestrator_model="Qwen3.5-9B-Q4_K_M",
    worker_model="LFM2.5-1.2B-Instruct",
    semantic_threshold=0.7  # More conservative (fewer complex queries)
)

# Or more aggressive routing
router = TaskRouter(
    orchestrator_model="Qwen3.5-9B-Q4_K_M",
    worker_model="LFM2.5-1.2B-Instruct",
    semantic_threshold=0.5  # Less conservative (more complex queries)
)
```

### Custom Pattern Matching

```python
from src.dual_model_orchestration.complexity_classifier import ComplexityClassifier

# Create custom classifier with additional patterns
classifier = ComplexityClassifier(semantic_threshold=0.6)

# Add custom complex patterns
classifier.COMPLEX_PATTERNS["custom_reasoning"] = [
    r"deep\s+analysis",
    r"thorough\s+examination",
]

classifier._compile_patterns()  # Recompile with new patterns
```

---

## Monitoring & Health Checks

### Check Model Health

```python
health_monitor = ModelHealthMonitor()

# Get current health status
status = health_monitor.check_health()
print(f"VRAM Used: {status.vram_used:.2f} GB")
print(f"GPU Utilization: {status.gpu_utilization:.1f}%")
print(f"Temperature: {status.temperature:.1f}°C")

# Check for alerts
if status.has_alerts():
    print("⚠️  Health alerts detected!")
    for alert in status.get_alerts():
        print(f"  - {alert}")
```

### Routing Statistics Monitoring

```python
def get_routing_health(router: TaskRouter):
    """Get routing health metrics."""
    
    # Get recent queries and their routing decisions
    recent_queries = [
        "What is Python?",
        "Analyze quantum mechanics",
        "Write a sorting algorithm",
    ]
    
    stats = router.get_routing_stats(recent_queries)
    
    print(f"Routing Distribution:")
    print(f"  Worker utilization: {stats['simple']/stats['total']*100:.1f}%")
    print(f"  Orchestrator utilization: {stats['complex']/stats['total']*100:.1f}%")
    
    return stats
```

---

## Evidence Storage Structure

The system automatically creates evidence packets in the following structure:

```
evidence/dual-model/
├── packets/                    # Complete evidence packets
│   ├── packet_001.json
│   └── packet_002.json
├── routing/decisions/          # Routing decisions by model/complexity
│   ├── Qwen/65-complexity/     # Orchestrator decisions
│   │   ├── decision_001.json
│   │   └── decision_002.json
│   └── LFM/35-complexity/      # Worker decisions
│       ├── decision_001.json
│       └── decision_002.json
├── responses/                  # Model responses
│   └── ...
└── logs/                       # Health monitoring logs
    └── health_2026-12-19.log
```

---

## Troubleshooting

### Issue: All queries routing to worker model

**Solution:** Increase the complexity threshold or add more complex patterns.

```python
router = TaskRouter(
    semantic_threshold=0.5  # Lower threshold for more complex routing
)
```

### Issue: Complex queries not being detected

**Solution:** Add custom patterns for your specific use case.

```python
from src.dual_model_orchestration.complexity_classifier import ComplexityClassifier

classifier = ComplexityClassifier()
classifier.COMPLEX_PATTERNS["your_domain"] = [
    r"your_specific_pattern",
]
classifier._compile_patterns()
```

### Issue: High latency on routing decisions

**Solution:** The ~10ms overhead is normal. If you need faster routing, reduce the number of signals analyzed.

---

## Performance Characteristics

| Metric | Value | Notes |
|--------|-------|-------|
| **Routing Overhead** | ~10ms | Negligible compared to model inference |
| **Simple Query Response** | ~150ms | 1.2B worker model |
| **Complex Query Response** | ~850ms | 9B orchestrator model |
| **Memory Usage** | ~9 GB VRAM | Both models loaded |

---

## Best Practices

1. **Monitor Routing Distribution**: Track the ratio of simple vs complex queries to ensure balanced utilization.

2. **Adjust Thresholds Based on Workload**: If you have more complex queries, lower the threshold.

3. **Add Custom Patterns**: Tailor pattern matching to your specific domain for better accuracy.

4. **Regular Health Checks**: Run health monitoring periodically to catch issues early.

5. **Evidence Storage**: Keep evidence packets for debugging and audit purposes.

---

## Next Steps

1. ✅ Review the ADR: `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/ADR_012_Complexity_Classification.md`

2. ✅ Run tests: `python -m src.dual_model_orchestration.test_dual_model_routing_comprehensive`

3. ✅ Integrate with your agents using the examples above

4. ✅ Set up monitoring and alerting for production use

---

## Support & Documentation

- **ADR Archive**: `documentation/AgencyOS_Agents/memory/ADR_DESIGN/final/`
- **Design Document**: `src/dual_model_orchestration/DUAL_MODEL_DESIGN.md`
- **Test Suite**: `src/dual_model_orchestration/test_dual_model_routing_comprehensive.py`

---

**System Status:** ✅ Production Ready  
**Last Updated:** 2026-12-19  
**Version:** 1.0
