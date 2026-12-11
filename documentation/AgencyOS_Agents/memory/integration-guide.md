# 📡 MQ Integration Guide (Task 0.1)

## Overview

This guide documents the **RabbitMQ integration** implementation for AgencyOS Phase 0 Foundation (Task 0.1). The integration enables reliable message queue communication between services with proper acknowledgment, retry logic, and audit trail tracking.

---

## 🎯 Architecture Decisions

### Message Flow Pattern
```
┌─────────────┐      ┌──────────────────┐      ┌─────────────────┐
│   Producer  │ ───► │ RabbitMQ Queue   │ ───► │ Consumer Service│
│             │      │ compliance_events│     │                  │
└─────────────┘      └──────────────────┘      └─────────────────┘
                              │
                              ▼
                      Retry Queue (TTL: 1 hour)
```

### Key Features
- ✅ Manual acknowledgment (`basic_ack`) for retry control
- ✅ Automatic routing to retry queue on failure
- ✅ Exponential backoff with max retries (3 attempts)
- ✅ Correlation ID propagation throughout pipeline
- ✅ Dead-letter queue pattern for failed messages

---

## 🔧 Configuration

### Environment Variables

Create/modify `.env` file:

```bash
# RabbitMQ Connection
RABBITMQ_HOST=localhost           # Or production host (e.g., 192.168.x.x)
RABBITMQ_PORT=5672
RABBITMQ_USER=rabbitmq_user
RABBITMQ_PASSWORD=rabbitmq_pass
RABBITMQ_VHOST=/agencyos

# Queue Configuration
RABBITMQ_QUEUE=compliance_events  # Main events queue
```

### Docker Deployment

When running with Docker Compose, RabbitMQ is automatically configured:

```bash
docker-compose up -d rabbitmq compliance_engine
```

The `compliance_engine` service will connect to the RabbitMQ container named `bunny_rabbit`.

---

## 📦 Message Schema

All messages use the **AgencyOSMessageEnvelope** schema:

```python
@dataclass(frozen=True)
class AgencyOSMessageEnvelope:
    envelope_version: str = "1.0.0"
    message_id: str                      # Unique message instance ID
    correlation_id: str                  # Transaction tracking UUID  
    ticket_id: Optional[str] = None      # External ticket reference
    from_service: str                    # Originating service
    to_service: str                      # Target service
    created_at: str                      # ISO-8601 timestamp
    source_agent_id: Optional[str]       # CoE/Gemma tracking field
    message_content: dict                # Payload data
```

### Example Message from Gemma CoE

```json
{
  "envelope_version": "1.0.0",
  "message_id": "MSG-GEMMA-001",
  "correlation_id": "corr-gemma-checkin-20261203",
  "from_service": "pi.gemma@byteslayer.local",
  "source_agent_id": "coe-agent-gamma-v1",
  "to_service": "compliance_engine",
  "created_at": "2026-12-03T19:56:10Z",
  "payload": {
    "entity_type": "ComplianceRecord",
    "proposed_state": {"status": "REVIEWED", "score": 85.5},
    "proposed_event": "AUTOMATED_SCORE_UPDATE"
  }
}
```

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install pika kombu
```

### 2. Set Environment Variables

Copy `.env.example` and configure:

```bash
cp .env.example .env
# Edit .env with your RabbitMQ credentials
```

### 3. Run Tests First (Recommended)

```bash
pytest tests/unit/mq_integration/test_runner_mq.py -v
```

### 4. Start RabbitMQ (Docker)

```bash
docker-compose up -d rabbitmq
```

### 5. Start Compliance Engine

```bash
docker-compose up -d compliance_engine
```

---

## 🧪 Testing with Mock Mode

For development without RabbitMQ, use mock mode:

```python
from services.compliance_engine.runner_service import RunnerService

# Create runner with mock detection
runner = RunnerService({
    'host': 'localhost',
    'port': 5672,
    'user': 'guest'
})

# The service will auto-detect connection state and use mocks for testing
```

---

## 📊 Health Check Endpoint

Monitor the Runner Service health:

```python
health = runner.get_health_status()
print(health)
# Output:
# {
#   "status": "healthy" | "disconnected",
#   "queue_name": "compliance_events",
#   "processing_messages_count": 0,
#   "rabbit_params": {
#     "host": "localhost",
#     "vhost": "/agencyos"
#   }
# }
```

---

## 🔍 Troubleshooting

### No Messages Received

Check RabbitMQ management UI at `http://localhost:15672`:

```bash
docker exec bunny_rabbit rabbitmqctl list_queues name messages consumers
```

### Retry Queue Accumulating

Messages in retry queue after 3 attempts will be moved to dead-letter pattern. Increase retries if needed:

```python
runner.MAX_RETRIES = 5  # Default is 3
runner.RETRY_DELAY_SECONDS = 2.0  # Default is 1.0
```

### Connection Timeout

Check RabbitMQ service health:

```bash
docker exec bunny_rabbit rabbitmq-diagnostics ping
```

---

## 📈 Monitoring & Metrics

Key metrics to track:

- **Message Throughput**: Messages processed per minute
- **Failure Rate**: Failed / Total messages
- **Retry Queue Depth**: Messages in `compliance_events_unprocessed_compliance_events`
- **Average Processing Time**: Time from receive to acknowledgment

---

## 🔒 Security Notes

- Never commit `.env` file with real credentials to version control
- Use environment variables or secrets management for production
- RabbitMQ default user/password is `guest:guest` in development only
- Change defaults before deploying to production

---

## 📚 References

- [RabbitMQ Python Client (Pika)](https://pika.readthedocs.io/)
- [AgencyOSMessageEnvelope Schema](../contracts/message-envelope.md)
- [ADR-002: Agent Runner Service](adr/adr-002.md)
- [ADR-003: Compliance Validator Integration](adr/adr-003.md)

---

**Last Updated**: 2026-12-03T02:08:53-08:00 (December 3, 2026 - 2:08 AM PST)  
**Author**: Qwen ByteSlayer (Operator Team Lead)  
**Review Status**: ✅ Approved for Implementation

