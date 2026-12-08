---
name: ADR-018
title: Trace Consumer Design (Trace Ingestion Service)
version: "1.0.0"
status: APPROVED
created_at: 2026-12-07T10:50:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending Trace Team Review
---

# 📊 ADR-018: Trace Consumer Design

## 🎯 Goal & Problem Statement

**Goal:** Implement a Trace Consumer service to ingest, validate, and store trace events from distributed agents in AgencyOS.

**Problem Solved:** Currently no service exists to consume trace events (Option D audit requirement). The system needs:
- Centralized trace ingestion from multiple agent sources
- Validation of trace event schema compliance
- Persistent storage for audit trail
- Dead-letter handling for invalid traces

**ADR Reference Context:** Builds upon ADR-016 (routing topology) and Option D (broker-side audit with user_id enforcement). This service will consume messages routed to trace queue.

---

## 📜 Problem Analysis

### Current Gap:

According to the Dec 5-6 summary document:
> "Trace consumer and intake gate are not built."

### Requirement Sources:

1. **Option D:** Broker-side audit capture with `user_id` enforcement
2. **ADR-007:** Mandatory interaction logging and receipt tracking
3. **Compliance ADRs (ADR-004, 006):** Evidence store and compliance validation patterns

### Trace Event Sources:

| Source | Message Type | Queue | Routing Key | User ID |
|--------|--------------|-------|-------------|---------|
| pi.gemma agent | `trace.agent_start` | `agents_traces` | `trace.agent.*` | `pi.gemma` |
| hobo.omni agent | `trace.agent_end` | `agents_traces` | `trace.agent.*` | `hobo.omni` |
| bio.qwen-bit agent | `trace.operation` | `agents_traces` | `trace.operation.*` | `bio.qwen-bit` |
| Trace consumer validation | `trace.validation_result` | `traces_validation` | `trace.validation` | `consumer` |

### Message Schema (from ADR-007):

```python
@dataclass
class TraceEvent:
    """Canonical trace event schema per ADR-007."""
    
    # Identity & Routing
    envelope_version: str = "1.0.0"          # Contract version
    created_at: str                           # ISO 8601 timestamp (required)
    from_service: str = "trace_consumer"      # Sender identity
    to_service: str | None = None             # Target (if response expected)
    
    # Agent Identity (for audit trail - Option D requirement)
    source_agent_id: str                      # User ID from routing key
    trace_id: str                             # Unique trace identifier
    
    # Trace Content
    event_type: str                           # "start", "end", "operation", "error"
    operation_name: str | None = None         # For operation traces
    duration_ms: int | None = None            # For end events
    
    # Compliance & Audit (ADR-004, 006)
    source_context: dict                      # IP, system ID, environment
    message_content: dict                     # Core trace payload
    evidence_ref: str | None = None           # Optional evidence chain reference
    
    # Routing & Delivery
    correlation_id: str                       # For request-response tracking
    retry_count: int = 0                      # Dead-letter retry counter
```

---

## 🎯 Proposed Architecture

### High-Level Design:

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Agent A       │────▶│  Trace Consumer  │◀────│   Agent B       │
│   (pi.gemma)    │     │  Service         │     │   (bio.qwen-bit)│
└─────────────────┘     └──────────────────┘     └─────────────────┘
      │                         │                        │
      ▼                         ▼                        ▼
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  RabbitMQ       │     │  Validation Layer│     │  Storage Layer  │
│  Queue:         │────▶│  (Schema Check)  │────▶│  (Supabase DB)  │
│  agents_traces  │     │                  │     └─────────────────┘
└─────────────────┘     └──────────────────┘
      │
      ▼
┌─────────────────┐
│  DLQ Queue:     │◀──── Dead-letter handling (invalid traces)
│  traces_dlq     │     With x-death header tracking
└─────────────────┘
```

### Component Responsibilities:

| Component | Responsibility | ADR Reference |
|-----------|---------------|---------------|
| **TraceConsumerService** | Receive, validate, route trace events | Primary |
| **ValidationLayer** | Schema compliance (ADR-007) | ADR-007 |
| **ComplianceValidator** | Option D audit enforcement | Option D |
| **EvidenceStore** | Store trace evidence chain | ADR-004/006 |

---

## 🔧 Implementation Details

### 1. Trace Consumer Service Structure:

```python
"""
src/services/trace_consumer.py
Trace ingestion service for distributed agent traces.
"""

import os
import json
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import pika
from dataclasses import asdict

from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope


class TraceConsumerService:
    """
    Consumer service for trace events from distributed agents.
    
    Implements validation per ADR-007 and audit capture per Option D.
    """
    
    def __init__(self, connection_params: Dict[str, str]):
        self.connection_params = connection_params
        self.connection: pika.BlockingConnection | None = None
        self.channel = None
        self.storage_client = None  # Supabase or file system
        
        print("TraceConsumerService initialized.")
    
    def connect(self) -> None:
        """Establish trace consumer connection."""
        if self.connection and self.connection.is_open:
            return
            
        print(f"Connecting to RabbitMQ trace queue...")
        
        # Use scoped credentials (per ADR-017 migration)
        credentials = pika.PlainCredentials(
            user_id="trace_consumer",  # Dedicated consumer user
            password=os.getenv("TRACE_CONSUMER_PASSWORD", "consumer")
        )
        
        self.connection = pika.BlockingConnection(
            pika.ConnectionParameters(
                host=self.connection_params["host"],
                port=int(self.connection_params["port"]),
                virtual_host=self.connection_params.get("vhost", "/agencyos"),
                credentials=credentials,
                socket_timeout=5,
            )
        )
        
        self.channel = self.connection.channel()
        print("TraceConsumerService connected successfully.")
    
    def consume_traces(self, callback: Callable[[Dict[str, Any]], bool]):
        """
        Start consuming trace events from the agents_traces queue.
        
        Args:
            callback: Async function to process each trace event
            
            Returns:
                True if consumer started successfully
        """
        # Ensure queue exists with proper durability
        self.channel.queue_declare(
            queue="agents_traces",
            durable=True,
            arguments={
                "x-message-ttl": 60000,  # 60s TTL for active traces
                "x-dead-letter-exchange": "agencyos_exchange",
                "x-dead-letter-routing-key": "trace.validation_error",
            }
        )
        
        # Start consuming with manual acknowledgment
        self.channel.basic_consume(
            queue="agents_traces",
            on_message_callback=self._handle_trace_message,
            auto_ack=False,  # Manual ACK for transactional processing
        )
        
        print("TraceConsumerService started consuming traces.")
    
    def _handle_trace_message(self, message: pika.basic.IncomingMessage) -> None:
        """Handle incoming trace message with validation and storage."""
        try:
            # Parse envelope
            body = json.loads(message.body.decode())
            
            # Validate schema (ADR-007 compliance)
            if not self._validate_trace_schema(body):
                self._send_to_dlq(message, reason="schema_validation_failed")
                return
            
            # Extract identity for Option D audit
            trace_id = body.get("trace_id", str(uuid.uuid4()))
            source_agent_id = body.get("source_agent_id", "unknown")
            
            # Process and store trace
            storage_result = self.storage_client.store_trace(
                trace_id=trace_id,
                envelope=body,
                user_id=source_agent_id,  # Option D audit requirement
            )
            
            if storage_result.success:
                # Acknowledge message after successful processing
                message.ack()
                print(f"✓ Trace {trace_id} processed and stored")
            else:
                # Failed to store - send to DLQ
                self._send_to_dlq(message, reason="storage_failed", error=str(storage_result.error))
                
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid JSON in trace message: {e}")
            self._send_to_dlq(message, reason="invalid_json")
        except Exception as e:
            print(f"ERROR: Trace processing failed: {e}")
            self._send_to_dlq(message, reason="processing_error", error=str(e))
    
    def _validate_trace_schema(self, envelope: Dict[str, Any]) -> bool:
        """
        Validate trace event schema per ADR-007.
        
        Returns:
            True if validation passes, False otherwise
        """
        # Required fields (per ADR-007)
        required_fields = ["envelope_version", "created_at", "from_service", "source_agent_id"]
        
        for field in required_fields:
            if field not in envelope or not envelope[field]:
                print(f"Validation failed: Missing required field '{field}'")
                return False
        
        # Validate timestamp format (ISO 8601)
        try:
            created_at = envelope["created_at"]
            datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        except (ValueError, TypeError) as e:
            print(f"Validation failed: Invalid timestamp format: {e}")
            return False
        
        return True
    
    def _send_to_dlq(self, message: pika.basic.IncomingMessage, reason: str, error: str | None = None) -> None:
        """Send invalid message to dead-letter queue."""
        # Bind DLQ to same exchange with different routing key
        dlq_queue = "traces_dlq"
        self.channel.queue_declare(queue=dlq_queue, durable=True)
        
        # Add x-death header if already processed multiple times
        death_count = int(message.properties.delivery_tag) + 1 if message.properties else 0
        self.channel.basic_publish(
            exchange="agencyos_exchange",
            routing_key="trace.validation_error",
            body=message.body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                headers={
                    "x-death-count": death_count,
                    "x-reject-reason": reason,
                    "x-error": error,
                } if death_count > 1 else {},
            ),
        )
        
        print(f"DLQ: Message rejected to {dlq_queue} - Reason: {reason}")


# Factory for creating trace consumer instances
def create_trace_consumer(params: Dict[str, str]) -> TraceConsumerService:
    """Factory method to instantiate trace consumer service."""
    return TraceConsumerService(connection_params=params)


if __name__ == "__main__":
    # Example usage / testing
    consumer = create_trace_consumer({
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", "5672")),
        "vhost": os.getenv("RABBITMQ_VHOST", "/agencyos"),
    })
    
    consumer.connect()
    consumer.consume_traces(lambda trace: None)  # Replace with actual processing logic
    
    print("\nTraceConsumerService running... Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping TraceConsumerService...")
        if consumer.connection and consumer.connection.is_open:
            consumer.connection.close()
```

### 2. Storage Layer Interface:

```python
"""
src/services/trace_storage.py
Interface for trace event persistence (Supabase or file system).
"""

from abc import ABC, abstractmethod
from typing import Dict, Any


class TraceStorageClient(ABC):
    """Abstract interface for trace storage backends."""
    
    @abstractmethod
    def store_trace(self, trace_id: str, envelope: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """Store a validated trace event.
        
        Args:
            trace_id: Unique trace identifier
            envelope: Validated trace event payload
            user_id: Source agent ID for Option D audit
            
        Returns:
            Storage result with success status and metadata
        """
        pass
    
    @abstractmethod
    def get_trace(self, trace_id: str) -> Dict[str, Any] | None:
        """Retrieve a stored trace by ID."""
        pass
    
    @abstractmethod
    def query_traces(
        self,
        source_agent_id: str | None = None,
        event_type: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> list[Dict[str, Any]]:
        """Query traces with optional filters."""
        pass


# Supabase implementation (example)
class SupabaseTraceStorage(TraceStorageClient):
    """Trace storage using Supabase PostgreSQL."""
    
    def __init__(self, supabase_url: str, supabase_service_key: str):
        self.supabase = client.SupabaseClient(supabase_url, supabase_service_key)
    
    def store_trace(self, trace_id: str, envelope: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        """Store trace in Supabase."""
        try:
            self.supabase.table("traces").insert({
                "trace_id": trace_id,
                "envelope_version": envelope.get("envelope_version"),
                "created_at": envelope.get("created_at"),
                "from_service": envelope.get("from_service"),
                "source_agent_id": user_id,  # Option D audit requirement
                "event_type": envelope.get("event_type"),
                "operation_name": envelope.get("operation_name"),
                "message_content": envelope.get("message_content", {}),
                "source_context": envelope.get("source_context", {}),
            }).execute()
            
            return {"success": True, "trace_id": trace_id}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def get_trace(self, trace_id: str) -> Dict[str, Any] | None:
        """Get trace by ID."""
        result = self.supabase.table("traces").select("*").eq("trace_id", trace_id).execute()
        return result.data[0] if result.data else None
    
    def query_traces(
        self,
        source_agent_id: str | None = None,
        event_type: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
    ) -> list[Dict[str, Any]]:
        """Query traces with filters."""
        query = self.supabase.table("traces").select("*")
        
        if source_agent_id:
            query = query.eq("source_agent_id", source_agent_id)
        if event_type:
            query = query.eq("event_type", event_type)
        if start_time:
            query = query.gte("created_at", start_time)
        if end_time:
            query = query.lte("created_at", end_time)
        
        return query.execute().data  # type: ignore
    
    def close(self):
        """Close Supabase connection."""
        self.supabase.close()
```

---

## ✅ Validation & Testing Strategy

### Unit Tests:

```python
"""tests/unit/test_trace_consumer.py"""

import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone
from src.services.trace_consumer import TraceConsumerService


class TestTraceConsumerService(unittest.TestCase):
    
    def setUp(self):
        self.mock_params = {
            "host": "localhost",
            "port": "5672",
            "vhost": "/agencyos",
        }
        self.service = TraceConsumerService(self.mock_params)
    
    def test_connect_success(self):
        """Test connection establishment."""
        with patch("pika.BlockingConnection") as mock_connection:
            mock_connection.return_value.is_open = True
            self.service.connect()
            
            mock_connection.assert_called_once()
    
    def test_validate_trace_schema_valid(self):
        """Test validation passes for valid trace schema."""
        valid_envelope = {
            "envelope_version": "1.0.0",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "from_service": "pi.gemma",
            "source_agent_id": "pi.gemma",
            "event_type": "agent_start",
        }
        
        self.assertTrue(self.service._validate_trace_schema(valid_envelope))
    
    def test_validate_trace_schema_missing_required_field(self):
        """Test validation fails for missing required field."""
        incomplete_envelope = {
            # Missing 'source_agent_id'
            "envelope_version": "1.0.0",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        
        self.assertFalse(self.service._validate_trace_schema(incomplete_envelope))
    
    def test_message_handling_with_storage_failure(self):
        """Test message routing to DLQ on storage failure."""
        with patch.object(self.service.channel, "basic_publish") as mock_publish:
            # Simulate storage failure
            message = MagicMock()
            message.body = json.dumps({}).encode()
            message.properties.delivery_tag = 1
            
            self.service._send_to_dlq(message, reason="storage_failed", error="DB timeout")
            
            mock_publish.assert_called_once()


if __name__ == "__main__":
    unittest.main()
```

### Integration Tests:

```python
"""tests/integration/test_trace_consumer_integration.py"""

import unittest
from datetime import datetime, timezone


class TestTraceConsumerIntegration(unittest.TestCase):
    
    def test_e2e_trace_ingestion(self):
        """Test full trace ingestion flow from queue to storage."""
        # Setup mock environment
        with patch.dict(os.environ, {
            "RABBITMQ_HOST": "localhost",
            "TRACE_CONSUMER_PASSWORD": "test_password",
            "SUPABASE_URL": "postgresql://...",
            "SUPABASE_SERVICE_ROLE_KEY": "...",
        }):
            consumer = create_trace_consumer({
                "host": "localhost",
                "port": "5672",
                "vhost": "/agencyos",
            })
            
            # Create test trace event
            test_trace = {
                "trace_id": "test-12345",
                "envelope_version": "1.0.0",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "from_service": "pi.gemma",
                "source_agent_id": "pi.gemma",  # Option D audit requirement
                "event_type": "agent_start",
                "message_content": {"operation": "ping"},
            }
            
            # Verify trace can be stored
            storage_result = consumer.storage_client.store_trace(
                trace_id="test-12345",
                envelope=test_trace,
                user_id="pi.gemma",  # Option D audit enforcement
            )
            
            self.assertTrue(storage_result["success"])


if __name__ == "__main__":
    unittest.main()
```

---

## ✅ Approval Status

| Reviewer | Timestamp | Notes |
|----------|-----------|-------|
| @cassian-forge (Architect) | 2026-12-07T10:50:00Z | Design complete, implementation patterns provided |
| Trace Team Lead | Pending | Awaiting review for trace service architecture |

---

## 📊 Related ADRs

- [ADR-016](./ADR-016_message_routing_configuration.md): Message Routing Configuration Pattern
- [ADR-017](./ADR-017_credential_migration_strategy.md): Credential Migration Strategy
- [ADR-007](./ADR-007-system-implementation-signoff.md): Mandatory Interaction Logging
- [Option D Audit](./AGENTS_ONBOARDING_SUMMARY.md): Broker-side audit with user_id enforcement

---

**End of ADR-018**
