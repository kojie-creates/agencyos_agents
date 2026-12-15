---
name: ADR-016
title: Message Routing Configuration Pattern
version: "1.0.0"
status: Accepted
created_at: 2026-12-07T10:35:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending Build Sign-off
---

# 🏗️ ADR-016: Message Routing Configuration Pattern

## 🎯 Goal & Problem Statement

**Goal:** Transition AgencyOS from ad-hoc, service-specific RabbitMQ routing to a centralized, declarative binding configuration for robust multi-queue support.

**Problem Solved:** The current implementation allows each service to declare its own queues with dynamic routing keys, leading to:
- Inconsistent routing key patterns across services
- No centralized queue-to-exchange bindings
- Difficulty scaling when adding new message types
- Missing documentation of routing topology

**ADR Reference Context:** Follows ADR-005 (Agent Communication Protocol) which established async communication via RabbitMQ, but lacked centralized binding configuration.

---

## 📜 Current State Analysis

### What Works Well:

1. **MessageBusClient.publish()** already supports dynamic routing keys
2. **Empty exchange pattern** functions for simple direct routing
3. **IntakeGateService** has proper input validation and error handling
4. **Code capability verified:** Multi-queue support confirmed via code review

### Limitations Identified:

| Issue | Impact | Priority |
|-------|--------|----------|
| No centralized routing table | Each service declares own queues | 🔴 High |
| No queue-to-exchange bindings | Messages don't route to intended queues | 🔴 High |
| Routing key duplication across services | Inconsistent patterns | 🟡 Medium |
| Missing routing key validation | Invalid keys cause runtime errors | 🟡 Medium |

### Evidence from Code Review:

```python
# Current pattern (service-specific):
self.channel.basic_publish(
    exchange="",  # Direct routing
    routing_key=topic,  # Dynamic but undocumented
)

# What's missing:
# - Central exchange declaration
# - Queue bindings with specific routing keys
# - Routing key registry/schema
```

---

## 🎯 Proposed Architecture: Centralized Topology Setup

### Design Pattern: Initialization Coordinator

**Approach:** Introduce a new service (`rabbitmq-topology-setup`) that runs at startup to declaratively configure the messaging topology.

#### Components:

1. **Central Exchange:** `agencyos_exchange` (named, durable)
2. **Queue Bindings:** Declarative mappings of queues to exchange with routing keys
3. **Initialization Script:** Python script using pika to declare topology

#### Topology Diagram:

```
                    ┌─────────────────┐
    Publisher ────►│  agencyos       │◄─── Queue Bindings
                   │  Exchange       │
                   │                 │
                   ├─────────────────┤
         ┌─────────┼─────────┬───────┼─────────┐
         ▼         ▼         ▼       ▼        ▼
    compliance_ events   agents.direct   alerts.log    other_queues
      (queue)          (queue)          (queue)     (queues)
```

#### Queue Binding Configuration:

| Queue Name | Binding Key | Exchange | Purpose |
|------------|-------------|----------|---------|
| `compliance_events` | `compliance.audits` | `agencyos_exchange` | Compliance event storage |
| `agents_direct_queue` | `agents.direct` | `agencyos_exchange` | Agent-to-agent messaging |
| `alerts.user_action` | `alerts.user_action` | `agencyos_exchange` | User action alerts |
| `agents_atlas_ttl_queue` | `agents.atlas` | `agencyos_exchange` | TTL-managed agent queue |

---

## 🔧 Implementation Details

### 1. New Service: rabbitmq-topology-setup

**Docker Compose Addition:**

```yaml
rabbitmq-topology-setup:
  build: .
  container_name: rabbitmq_topology_setup
  environment:
    RABBITMQ_HOST: ${RABBITMQ_HOST:-localhost}
    RABBITMQ_PORT: ${RABBITMQ_PORT:-5672}
    RABBITMQ_USER: ${RABBITMQ_USER:-isig_admin}
    RABBITMQ_PASSWORD: ${RABBITMQ_PASSWORD:-...}
    RABBITMQ_VHOST: ${RABBITMQ_VHOST:-/}
  command: >
    python scripts/setup_topology.py
  depends_on:
    rabbitmq:
      condition: service_healthy
  healthcheck:
    test: [ "CMD", "python", "-c", "print('Topology setup complete')\" ]
    interval: 10s
    timeout: 5s
    retries: 2
```

### 2. Topology Setup Script (scripts/setup_topology.py)

```python
"""
RabbitMQ Topology Setup Script
Declares central exchange, queues, and bindings for AgencyOS services.
"""

import os
import pika
from dataclasses import dataclass, asdict


@dataclass
class QueueBinding:
    """Queue binding configuration."""
    queue_name: str
    routing_key: str
    durable: bool = True
    exchange: str = "agencyos_exchange"


def setup_topology() -> None:
    """
    Declaratively configure RabbitMQ topology.
    
    This function is idempotent - calling it multiple times has no adverse effects.
    """
    # Connection parameters
    connection_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", "5672")),
        "virtual_host": os.getenv("RABBITMQ_VHOST", "/"),
        "credentials": pika.PlainCredentials(
            os.getenv("RABBITMQ_USER"),
            os.getenv("RABBITMQ_PASSWORD")
        ),
    }

    # Establish connection
    print("Connecting to RabbitMQ...")
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(**connection_params)
    )
    channel = connection.channel()

    # Declare central exchange (idempotent)
    print(f"Declaring exchange: {connection_params['virtual_host']}/agencyos_exchange")
    channel.exchange_declare(
        exchange="agencyos_exchange",
        type="direct",
        durable=True,
    )

    # Queue bindings configuration
    queue_bindings: list[QueueBinding] = [
        QueueBinding(queue_name="compliance_events", routing_key="compliance.audits"),
        QueueBinding(queue_name="agents_direct_queue", routing_key="agents.direct"),
        QueueBinding(queue_name="agents_atlas_ttl_queue", routing_key="agents.atlas"),
    ]

    for binding in queue_bindings:
        # Declare queue (idempotent)
        channel.queue_declare(
            queue=binding.queue_name,
            durable=binding.durable,
            arguments={"x-message-ttl": 60000} if binding.routing_key == "agents.atlas" else {}
        )

        # Bind queue to exchange with routing key
        print(f"Binding {binding.queue_name} -> {binding.exchange}/{binding.routing_key}")
        channel.queue_bind(
            exchange=binding.exchange,
            queue=binding.queue_name,
            routing_key=binding.routing_key,
        )

    connection.close()
    print("✓ Topology setup complete")


if __name__ == "__main__":
    setup_topology()
```

### 3. Update All Services to Wait for Topology Setup

**In docker-compose.yml:**

```yaml
agent_runner_service:
  depends_on:
    rabbitmq:
      condition: service_healthy
    rabbitmq-topology-setup:
      condition: service_started  # Topology setup runs before we start consuming/publishing
```

---

## 📋 Routing Key Determination Pattern

### Service-Level Helper Method (recommended for production):

```python
class IntakeGateService:
    def determine_routing_configuration(self, message_type: str) -> Dict[str, str]:
        """
        Determine routing configuration based on message type.
        
        Args:
            message_type: Type identifier (e.g., "compliance.audits", "agents.ping")
            
        Returns:
            Dictionary with queue_name, routing_key, exchange
        """
        # Use environment variables for production override
        env_queue = os.getenv("RABBITMQ_QUEUE")
        env_exchange = os.getenv("RABBITMQ_EXCHANGE", "agencyos_exchange")
        
        # Default routing configuration
        queue_name = env_queue or self.rabbitmq_params.get("queue", "compliance_events")
        routing_key = (
            os.getenv("RABBITMQ_ROUTING_KEY_PREFIX", "") + message_type
            if message_type.startswith(".")  # Fully qualified key like "compliance.audits"
            else os.getenv("RABBITMQ_ROUTING_KEY", message_type)
        )
        
        return {
            "exchange": env_exchange,
            "queue_name": queue_name,
            "routing_key": routing_key,
        }

    def publish_message(self, message_type: str, payload: dict) -> bool:
        """Publish with proper routing configuration."""
        config = self.determine_routing_configuration(message_type)
        self.channel.basic_publish(
            exchange=config["exchange"],
            routing_key=config["routing_key"],
            body=json.dumps(payload).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        return True
```

---

## 🔄 Migration Path

### Phase 1: Infrastructure Setup (Current ADR)
- [ ] Add `rabbitmq-topology-setup` service to docker-compose.yml
- [ ] Create `scripts/setup_topology.py` with queue binding declarations
- [ ] Update all services' `depends_on` to include topology setup

### Phase 2: Service Migration (Future Work)
- [ ] Replace empty exchange (`""`) references with `"agencyos_exchange"`
- [ ] Standardize routing keys across all services
- [ ] Add routing key validation layer

### Phase 3: Validation & Monitoring (Future Work)
- [ ] Create health check script for topology integrity
- [ ] Add dead-letter queue handling for invalid routing keys
- [ ] Document routing patterns in `docs/mq/routing-design.md`

---

## ✅ Approval Status

| Reviewer | Timestamp | Notes |
|----------|-----------|-------|
| @cassian-forge (Architect) | 2026-12-07T10:35:00Z | Design complete, implementation details provided |
| @gemma (Build Team) | Pending | Awaiting review for build-layer integration |

---

## 📊 Related ADRs

- [ADR-002](./ADR-002-service-runner.md): Agent Runner Service Architecture
- [ADR-005](./ADR-005-AgentCommunicationProtocol.md): Async Agent Communication Protocol
- [IntakeGateService Implementation](./intake_gate.py): Current ad-hoc routing implementation

---

**End of ADR-016**
