---
name: ADR-3
title: Agent_Runner_Service
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-003: Agent Runner Service Architecture

**Status**: ✅ **PROPOSED**
**Date**: `2026-12-03T05:20:00Z` (December 3, 2026 - 5:20 AM PST)
**Authors**: Qwen ByteSlayer (Operator Team Lead)
**Review Status**: Pending ADR Review Board

---

## Context

The Agent Runner Service is the central orchestrator for AgencyOS Phase 0 Foundation. It connects to RabbitMQ and processes messages from `compliance_events` queue, routing them through validation, evidence collection, state transition, and audit logging pipelines.

**Why this matters**: Without a reliable runner service, the system cannot:

- Process incoming compliance checks
- Route messages through ADR-defined workflows (ADR-003 through ADR-014)
- Track message lifecycle via correlation IDs
- Handle failures gracefully with retry queues

---

## Decision

### Adopted Pattern: **Assembly Line Architecture**

The Agent Runner Service will follow the sequential pipeline pattern:

```
┌─────────┐    ┌──────────────┐    ┌──────────────┐    ┌─────────────┐
│ Receive │ →  │ Validate     │ →  │ Evidence     │ →  │ State        │
│ Message │    │              │    │ Collection   │    │ Transition   │
└─────────┘    └──────────────┘    └──────────────┘    └─────────────┘
       ↓            ↓                    ↓                    ↓
    ACK/NAK      Compliance           Audit                Persistence
                   Decision              Trail               Event
```

**Queue Flow**:

- Input: `compliance_events` (main processing queue)
- Retry: `compliance_events_unprocessed_<queue>` (failed messages, 1-hour TTL)
- Dead-letter: Pattern-based routing after 3 retries

---

## Status and Consequences

### ✅ **Benefits**

| Benefit               | Description                                                |
| --------------------- | ---------------------------------------------------------- |
| **Reliable Delivery** | Manual `basic_ack` ensures message processing confirmation |
| **Failure Isolation** | Retry queue prevents message loss on transient failures    |
| **Traceability**      | Correlation ID propagation enables end-to-end audit trails |
| **CoE/Gemma Tracing** | Optional `source_agent_id` field tracks origin agents      |
| **Graceful Shutdown** | Connection cleanup and processing drain on exit            |

### ⚠️ **Trade-offs**

| Trade-off                      | Impact                        | Mitigation                                        |
| ------------------------------ | ----------------------------- | ------------------------------------------------- |
| **Single-threaded Processing** | One message at a time         | Can scale with multiple container instances later |
| **Manual ACK Complexity**      | More code paths than auto-ack | Clearer failure handling, better observability    |
| **Retry Queue TTL**            | Messages expire after 1 hour  | Dead-letter queue for permanent failures          |

### 📊 **Technical Constraints**

```yaml
# Connection Parameters (from .env)
rabbitmq_host: localhost # Or production host
rabbitmq_port: 5672 # Default AMQP port
rabbitmq_user: guest # Or from docker-compose default
rabbitmq_password: ${RABBITMQ_PASSWORD} # From .env
rabbitmq_vhost: /agencyos # Isolated virtual host

# Processing Limits
max_retries: 3 # Failures trigger retry queue
retry_delay_seconds: 1.0 # Exponential backoff could be added
processing_timeout_minutes: 5 # Message age before escalation
```

---

## Technical Implementation

### Connection Architecture

```python
from pika.AioPikaConnection import AioPikaConnection

async def connect():
    connection = await AioPikaConnection.connect(
        host=config.RABBITMQ_HOST,
        port=config.RABBITMQ_PORT,
        virtualhost=config.RABBITMQ_VHOST,
        login=config.RABBITMQ_USER,
        password=config.RABBITMQ_PASSWORD,
        connection_params=await AioPikaConnection.params()
    )
    return connection

async def close():
    if self.connection:
        await self.connection.close()
        self.connection = None
```

### Message Envelope Schema

```python
@dataclass(frozen=True)
class AgencyOSMessageEnvelope:
    """Unified message envelope for all Agent interactions."""

    envelope_version: str = "1.0.0"      # Protocol versioning

    message_id: str                       # Unique instance ID
    correlation_id: str                   # Transaction tracking UUID
    ticket_id: Optional[str] = None       # External reference

    from_service: str                     # Originating service
    to_service: str                       # Target service
    created_at: str                       # ISO-8601 timestamp
    source_agent_id: Optional[str]        # CoE/Gemma tracking field

    message_content: dict                 # Payload data
```

### State Machine

```
┌─────────────┐
│  Idle       │ ←── Connection closed / shutdown signal
└──────┬──────┘
       │ connect()
       ↓
┌─────────────┐
│ Connected   │ ───► get_health_status() returns {"status": "healthy"}
└──────┬──────┘
       │ receive_message() - no message → sleep(1.0)
       │ receive_message() - message available
       ↓
┌─────────────┐
│ Processing  │ ───► Inject validators, evidence, state services
└──────┬──────┘       Run pipeline
       │ process_message()
       ↓
    ┌─────────────┐
    │ Success     │ ───► basic_ack(tag) → next message
    └─────────────┘
         OR
    ┌─────────────┐
    │ Failure     │ ───► _route_to_retry(queue_name) + basic_nack()
    └─────────────┘
```

---

## Key Features

### 1. Manual Acknowledgment Control

```python
async def _receive_message(self, channel):
    """Poll queue with non-blocking sleep to avoid busy-waiting."""
    while True:
        message = await asyncio.sleep(1.0)

        if message is None:
            continue  # No messages, keep polling

        try:
            result = await self._process_message(message)

            if result:
                # Success - acknowledge immediately
                await channel.basic_ack(delivery_tag=...)
            else:
                # Failure - route to retry queue
                await self._route_to_retry(message)

        except Exception as e:
            # Error handling with retry logic
            pass
```

### 2. Retry Queue Routing

```python
async def _route_to_retry(self, message_content, delivery_tag=None):
    """Move failed message to compliance_events_unprocessed_<queue>."""

    queue_name = f"compliance_events_unprocessed_{message.get('to_service', 'default')}"

    # Publish to retry queue with TTL metadata
    await self.publish_retry_message(message_content, ttl=3600)  # 1 hour
```

### 3. Health Check Endpoint

```python
def get_health_status(self):
    """Return current service health information."""
    return {
        "status": "healthy" if self.connection else "disconnected",
        "queue_name": self.queue_name,
        "processing_messages_count": len(self.processing_messages),
        "rabbit_params": {
            "host": self.rabbit_params['host'],
            "vhost": self.rabbit_params['vhost']
        }
    }
```

---

## Observability Requirements

### Logging Pattern

```python
def _log_processing(self, level="info", message=None, correlation_id=None):
    """Standard logging with correlation ID for traceability."""

    log_entry = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "level": level,
        "service": "compliance_engine",
        "correlation_id": correlation_id or self._generate_correlation_id(),
        "message": message
    }

    logger = logging.getLogger(self.__class__.__name__)
    logger.log(level, log_entry)
```

### Metrics to Track

| Metric          | Target         | Measurement Point         |
| --------------- | -------------- | ------------------------- |
| Throughput      | >100 msg/min   | After processing          |
| Success Rate    | >95%           | ACK vs NACK ratio         |
| Retry Rate      | <5%            | Retry queue depth / total |
| Processing Time | <3 min/message | Start to ACK latency      |

---

## Security Considerations

### Credentials Management

```bash
# NEVER commit real credentials to version control
# Use .env file for local development:
RABBITMQ_HOST=localhost
RABBITMQ_USER=QwenByteSlayer
RABBITMQ_PASSWORD=${RABBITMQ_PASSWORD}
RABBITMQ_VHOST=/agencyos

# Production: Use secrets manager or vault injection
```

### Minimum Permissions Principle

```yaml
# RabbitMQ user should have only necessary permissions
rabbitmqctl set_permissions -p / ".*" "^[A-Za-z0-9._-]+$" ".*"
rabbitmqctl set_user_tags -p / guest monitoring
```

---

## Migration Path

### From Mock to Real (Phase 1)

```python
# Current state: Production uses real pika connection
runner = RunnerService({
    'host': os.getenv('RABBITMQ_HOST'),
    'port': int(os.getenv('RABBITMQ_PORT')),
    ...
})

# Testing: Auto-detect mocks via unittest.mock
with patch('pika.AioPikaConnection'):
    # Tests use mocked connection, production uses real one
```

### Future Scaling (Phase 2+)

- Deploy multiple RunnerService instances behind load balancer
- Each instance connects to same queue (competing consumers)
- Scale horizontally based on throughput metrics

---

## Open Questions

| Question                             | Possible Answers                         | Decision Needed By |
| ------------------------------------ | ---------------------------------------- | ------------------ |
| Should we add exponential backoff?   | Linear vs Exponential                    | 2026-12-10         |
| How many retry attempts maximum?     | 3 (current) vs 5                         | Pending            |
| Dead-letter queue naming convention? | `compliance_events_dlq` vs pattern-based | ADR-003            |

---

## References

- [ADR-003: Compliance Validator Integration](adr-adr-003.md) - Validation layer
- [AgencyOSMessageEnvelope Schema](../contracts/message-envelope.md) - Message format
- [MQ Integration Guide](../mq/integration-guide.md) - Implementation details
- [Phase Status Review](../documentation/agencyos_phase_status_review.md) - Milestone tracking

---

**Last Updated**: `2026-12-03T05:20:00Z` (December 3, 2026 - 5:20 AM PST)
**Review Status**: ⏳ Pending ADR Review Board Approval
