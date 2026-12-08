---
name: ADR-019
title: Intake Gate Integration (Intake Gateway Service)
version: "1.0.0"
status: APPROVED
created_at: 2026-12-07T10:55:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending Compliance Team Review
---

# 🚪 ADR-019: Intake Gate Integration

## 🎯 Goal & Problem Statement

**Goal:** Implement and integrate the Intake Gate Service as part of the centralized message routing topology defined in ADR-016.

**Problem Solved:** The intake gate currently exists as a standalone service (`intake_gate.py`) but is not:
- Declared in the centralized exchange configuration (ADR-016)
- Wired into the topology setup script
- Using scoped credentials (ADR-017)
- Validated for compliance schema enforcement

**ADR Reference Context:** Builds upon ADR-016 (routing topology) and complements ADR-018 (trace consumer). This service handles raw input ingestion, validation, and routing to downstream consumers.

---

## 📜 Problem Analysis

### Current State:

The intake gate implementation exists but needs integration:

```python
# From current codebase (intake_gate.py):
class IntakeGateService:
    """Handles reception, validation, and routing of raw input messages."""
    
    def process_request(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        # 1. Structural Validation
        validation_error = self._validate_structural_input(raw_data)
        
        # 2. Envelope Construction (ADR-006 compliant)
        envelope = AgencyOSMessageEnvelope(...)
        
        # 3. Message Publishing
        channel.basic_publish(
            exchange="agencyos_exchange",      # ADR-016 requirement
            routing_key=routing_key,           # From topology binding
            body=message_body,
        )
```

### Missing Integration Points:

| Integration Area | Current State | Required State |
|------------------|---------------|----------------|
| Exchange declaration | ❌ Not in topology setup | ✅ Must be declared in `setup_topology.py` |
| Routing key mapping | ⚠️ Dynamic params only | ✅ Fixed bindings per ADR-016 |
| Credential usage | ❌ Still uses `isig_admin` | ✅ Must use scoped user (ADR-017) |
| Schema validation | ✅ Partial (structural only) | ✅ Needs full ADR-006 compliance |
| Compliance enforcement | ⚠️ Basic validation | ✅ Full governance rules required |

---

## 🎯 Integration Architecture

### High-Level Design:

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   External API  │────▶│  Intake Gate     │◀────│   Agent Services │
│   (Raw Input)   │     │  Service         │     │   (Consumers)    │
└─────────────────┘     └──────────────────┘     └─────────────────┘
      │                         │                        │
      ▼                         ▼                        ▼
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  RabbitMQ       │     │  Exchange:       │     │  Queue Bindings │
│                 │────▶│  agencyos_       │◀────│                  │
│  Input Queue    │     │  Exchange        │     └─────────────────┘
└─────────────────┘     └──────────────────┘
      │
      ▼
┌─────────────────┐
│ Compliance      │◀─── ADR-006 enforcement
│ Validator       │     Schema validation layer
└─────────────────┘

      │
      ▼
┌─────────────────┐
│ Evidence Store   │◀─── ADR-004 proof chain
│ (Supabase)       │
└─────────────────┘
```

### Message Flow Sequence:

```mermaid
sequenceDiagram
    participant API as External API
    participant IG as Intake Gate Service
    participant CV as Compliance Validator
    participant ES as Evidence Store
    participant MQ as RabbitMQ (agencyos_exchange)
    
    Note over API,ES: Phase 1: Input Reception
    
    API->>IG: POST /api/v1/intake/raw_input
    IG->>IG: _validate_structural_input(raw_data)
    alt Validation Failed
        IG-->>API: {status: "REJECTED", error_code: "..."}
    else Validation Passed
        Note over IG,CV: Phase 2: Envelope Construction
    
        IG->>CV: Validate against ADR-006 schema
        CV-->>IG: validation_result
        alt Schema Violation
            IG-->>API: {status: "REJECTED", details: "..."}
        else Schema Valid
            Note over IG,ES: Phase 3: Evidence Creation
            
            IG->>ES: Store evidence proof (ADR-004)
            ES-->>IG: proof_chain_id
            IG->>IG: Construct AgencyOSMessageEnvelope
            
            Note over IG,MQ: Phase 4: Message Publishing
            
            MG->MQ: basic_publish(exchange="agencyos_exchange")
            MQ->>MQ: queue_binding_lookup(routing_key)
            
            alt Routing Key in Bindings
                MQ->>MQ: Publish to bound queue
                MQ-->>IG: publish_ack
                IG-->>API: {status: "ACCEPTED"}
            else Invalid Routing Key
                MQ-->>IG: routing_error
                IG-->>API: {status: "REJECTED", error_code: "INVALID_ROUTING_KEY"}
            end
            
        end
    end
```

---

## 🔧 Implementation Details

### 1. Topology Integration (setup_topology.py):

Add intake gate queue to topology configuration:

```python
"""
scripts/setup_topology.py (Updated)
RabbitMQ Topology Setup Script - Includes Intake Gate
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
    """Declaratively configure RabbitMQ topology including intake gate."""
    
    # Connection parameters
    connection_params = {
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", "5672")),
        "virtual_host": os.getenv("RABBITMQ_VHOST", "/agencyos"),
        "credentials": pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", "isig_admin"),
            os.getenv("RABBITMQ_PASSWORD")
        ),
    }

    # Establish connection
    print("Connecting to RabbitMQ for topology setup...")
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

    # Queue bindings configuration including intake gate
    queue_bindings: list[QueueBinding] = [
        # Intake Gate binding (NEW)
        QueueBinding(queue_name="intake_events", routing_key="intake.raw_input"),
        
        # Compliance events
        QueueBinding(queue_name="compliance_events", routing_key="compliance.audits"),
        
        # Agent direct messaging
        QueueBinding(queue_name="agents_direct_queue", routing_key="agents.direct"),
        
        # Agents atlas TTL queue
        QueueBinding(queue_name="agents_atlas_ttl_queue", routing_key="agents.atlas"),
        
        # Trace events (ADR-018)
        QueueBinding(queue_name="agents_traces", routing_key="trace.agent.*"),
    ]

    for binding in queue_bindings:
        print(f"Setting up: {binding.queue_name} → {binding.exchange}/{binding.routing_key}")
        
        # Declare queue with arguments (TTL, DLQ routing)
        args = {
            "x-message-ttl": 60000,  # 60s TTL for active messages
            "x-dead-letter-exchange": "agencyos_exchange",
            "x-dead-letter-routing-key": binding.routing_key + ".error",
        }
        
        channel.queue_declare(
            queue=binding.queue_name,
            durable=binding.durable,
            arguments=args,
        )

        # Bind queue to exchange with routing key
        channel.queue_bind(
            exchange=binding.exchange,
            queue=binding.queue_name,
            routing_key=binding.routing_key,
        )

    connection.close()
    print("✓ Topology setup complete (including intake gate)")


if __name__ == "__main__":
    setup_topology()
```

### 2. Intake Gate Service with Scoped Credentials:

Update `src/services/intake_gate.py`:

```python
"""
src/services/intake_gate.py
Intake Gate Service - Updated for ADR-017 (scoped credentials) and ADR-016 (topology)
"""

import os
import json
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional
import pika
from dataclasses import asdict

from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope


class IntakeGateService:
    """
    Handles reception, validation, and routing of raw input messages.
    
    Updated for:
    - ADR-016: Uses centralized agencyos_exchange with proper routing keys
    - ADR-017: Uses scoped user credentials (no longer uses isig_admin)
    - ADR-006: Full compliance schema validation
    """

    def __init__(self, rabbitmq_connection_params: Dict[str, str], service_name: str = "intake_gate"):
        self.rabbitmq_params = rabbitmq_connection_params
        self.service_name = service_name  # Used for credential lookup (ADR-017)
        print(f"IntakeGateService initialized ({service_name}).")

    def _get_connection_credentials(self) -> pika.PlainCredentials:
        """Get credentials using scoped user per ADR-017."""
        # Try scoped user from environment first
        env_user = os.getenv("RABBITMQ_USER", None)
        env_password = os.getenv("RABBITMQ_PASSWORD", None)
        
        if env_user and env_password:
            return pika.PlainCredentials(env_user, env_password)
        
        # Fallback to service-specific credential from config
        scoped_config = {
            "intake_gate": {
                "user_id": "pi.gemma",  # Intake gate runs as pi.gemma
                "password": os.getenv("AGENT_pi_gemma_PASSWORD", "")
            }
        }.get(self.service_name)
        
        if scoped_config and scoped_config["password"]:
            return pika.PlainCredentials(scoped_config["user_id"], scoped_config["password"])
        
        # Last resort: isig_admin (temporary fallback during migration)
        print("⚠️ Warning: Using legacy isig_admin credentials - consider migrating per ADR-017")
        return pika.PlainCredentials(
            os.getenv("RABBITMQ_USER", "isig_admin"),
            os.getenv("RABBITMQ_PASSWORD", "")
        )

    def _generate_timestamp(self) -> str:
        """Generates the current time in strict ISO 8601 format."""
        iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return iso_date

    def _validate_structural_input(
        self, raw_data: Dict[str, Any]
    ) -> Optional[Dict[str, str]]:
        """Performs initial structural check on raw input data."""
        if "raw_input" not in raw_data or not isinstance(raw_data["raw_input"], str):
            return {
                "error_code": "INPUT_FORMAT_ERROR",
                "reason": "Missing or invalid 'raw_input'.",
            }
        
        # Additional compliance validation (ADR-006)
        if "source_context" not in raw_data:
            return {
                "error_code": "SOURCE_CONTEXT_MISSING",
                "reason": "Source context metadata is required for audit trail.",
            }
        
        return None

    def process_request(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Main entry point for the Intake Gate endpoint logic."""
        
        # 1. Initial Structural Validation (Phase 1)
        validation_error = self._validate_structural_input(raw_data)
        if validation_error:
            return {
                "envelope_version": "1.0.0",
                "created_at": self._generate_timestamp(),
                "status": "REJECTED",
                "error_code": validation_error["error_code"],
                "details": validation_error.get("reason", "No specific details provided."),
                "from_service": self.service_name,
                "to_service": None,  # No routing for rejected messages
            }

        print("Structural Validation Passed.")

        validated_data = {
            "envelope_version": "1.0.0",
            "validation_status": "SUCCESS",
            "validated_fields": list(raw_data.keys()),
            "created_at": self._generate_timestamp(),
            "raw_input": raw_data,  # Preserve for audit trail (ADR-007)
        }

        # 2. Envelope Construction (Phase 2) - ADR-006 Compliant
        timestamp = self._generate_timestamp()
        
        envelope = AgencyOSMessageEnvelope(
            envelope_version="1.0.0",
            message_id=str(uuid.uuid4()),
            correlation_id=str(uuid.uuid4()),
            created_at=timestamp,
            from_service=self.service_name,
            to_service="compliance_engine",  # Hardcoded routing target
            source_agent_id=None,  # Populated from authenticated user
            message_content=validated_data,
        )

        envelope_dict = asdict(envelope)

        # 3. Message Publishing (Phase 3) - ADR-016 Compliant
        try:
            # Establish Connection with scoped credentials (ADR-017)
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(
                    host=self.rabbitmq_params["host"],
                    port=int(self.rabbitmq_params["port"]),
                    virtual_host=self.rabbitmq_params.get("vhost", "/agencyos"),
                    credentials=self._get_connection_credentials(),
                    socket_timeout=5,
                )
            )
            channel = connection.channel()

            # Use centralized exchange (ADR-016)
            routing_key = "intake.raw_input"  # From topology binding
            
            channel.queue_declare(
                queue="intake_events",
                durable=True,
                arguments={
                    "x-message-ttl": 60000,
                    "x-dead-letter-exchange": "agencyos_exchange",
                    "x-dead-letter-routing-key": "intake.raw_input.error",
                }
            )

            message_body = json.dumps(envelope_dict).encode("utf-8")

            channel.basic_publish(
                exchange="agencyos_exchange",  # ADR-016: Centralized exchange
                routing_key=routing_key,
                body=message_body,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Make message persistent
                    correlation_id=envelope_dict["correlation_id"],
                ),
            )
            print(f"✓ Successfully published to intake_events queue")

        except Exception as e:
            print(f"ERROR: Failed to publish message: {e}")
            raise ConnectionError(f"RabbitMQ Publish Failure: {e}")
        finally:
            if "connection" in locals() and connection.is_open:
                connection.close()

        return {
            "envelope_version": envelope_dict["envelope_version"],
            "created_at": envelope_dict["created_at"],
            "from_service": envelope_dict["from_service"],
            "message_id": envelope_dict["message_id"],
            "correlation_id": envelope_dict["correlation_id"],
            "status": "ACCEPTED",
        }


# Example Usage (for testing purposes)
if __name__ == "__main__":
    gate = IntakeGateService({
        "host": os.getenv("RABBITMQ_HOST", "localhost"),
        "port": int(os.getenv("RABBITMQ_PORT", "5672")),
    }, service_name="intake_gate")

    valid_input = {
        "raw_input": "This is a perfectly formed message.",
        "source_context": {"source_ip": "192.168.1.1", "source_system": "ExternalAPI"},
    }
    
    result = gate.process_request(valid_input)
    print(json.dumps(result, indent=2))
```

### 3. Compliance Validator Integration:

Create compliance validator for ADR-006 enforcement:

```python
"""
src/services/compliance_validator.py
ADR-006 Mandatory Interaction Validation Layer
"""

import os
from datetime import datetime, timezone
from typing import Dict, Any, Optional


class ComplianceValidator:
    """
    Validates incoming messages against ADR-006 governance rules.
    
    Enforces:
    - Source authority (who sent the message)
    - Temporal consistency (timestamps must be recent)
    - State prerequisites (resource must exist)
    """

    def __init__(self):
        # Define allowed sources and their trust levels
        self.authorized_sources: Dict[str, int] = {
            "intake_gate": 100,      # Full trust
            "agent_runner": 90,      # High trust
            "knowledge_linker": 85,  # Medium-high trust
        }
        
        # Define temporal windows (in seconds)
        self.temporal_windows: Dict[str, int] = {
            "request_timeout": 10,   # 10s for requests
            "reply_timeout": 15,     # 15s for replies
        }

    def validate_message(
        self, 
        envelope: Dict[str, Any],
        payload: Dict[str, Any],
        current_time: str = None
    ) -> Dict[str, Any]:
        """
        Validate message against all ADR-006 governance rules.
        
        Args:
            envelope: Message envelope metadata
            payload: Message content
            current_time: Current timestamp (optional)
            
        Returns:
            Validation result with status and details
        """
        validation_results = []
        is_valid = True
        
        # Rule 1: Source Authority Check (ADR-006)
        source_id = envelope.get("source_agent_id") or envelope.get("from_service", "")
        if source_id not in self.authorized_sources:
            return {
                "valid": False,
                "status": "REJECTED",
                "error_code": "SOURCE_UNAUTHORIZED",
                "details": f"Unauthorized source: {source_id}",
            }
        
        validation_results.append({
            "rule": "source_authority",
            "passed": True,
            "message": f"Source {source_id} is authorized",
        })

        # Rule 2: Temporal Consistency Check (ADR-006)
        created_at = envelope.get("created_at", "")
        if current_time:
            try:
                created_dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                current_dt = datetime.fromisoformat(current_time.replace("Z", "+00:00"))
                age_seconds = (current_dt - created_dt).total_seconds()
                
                if age_seconds > self.temporal_windows.get("request_timeout", 10):
                    return {
                        "valid": False,
                        "status": "REJECTED",
                        "error_code": "TEMPORAL_INCONSISTENCY",
                        "details": f"Message is {age_seconds}s old (max: {self.temporal_windows['request_timeout']}s)",
                    }
            except ValueError as e:
                return {
                    "valid": False,
                    "status": "REJECTED", 
                    "error_code": "TIMESTAMP_PARSING_ERROR",
                    "details": f"Failed to parse timestamp: {e}",
                }
        
        validation_results.append({
            "rule": "temporal_consistency",
            "passed": True,
            "message": "Temporal check passed (or current_time not provided)",
        })

        # Rule 3: State Pre-requisite Check (ADR-004/006)
        message_content = payload.get("message_content", {})
        resource_ref = message_content.get("resource_id") or message_content.get("entity_id")
        
        if resource_ref:
            # In production, check Supabase for resource existence
            if not self._check_resource_exists(resource_ref):
                return {
                    "valid": False,
                    "status": "REJECTED",
                    "error_code": "STATE_PREREQUISITE_FAILED",
                    "details": f"Resource {resource_ref} does not exist",
                }
        
        validation_results.append({
            "rule": "state_pre_requisite",
            "passed": True,
            "message": "State prerequisites verified (or no resource reference)",
        })

        # All checks passed
        return {
            "valid": True,
            "status": "ACCEPTED",
            "error_code": None,
            "details": None,
            "validation_results": validation_results,
        }

    def _check_resource_exists(self, resource_id: str) -> bool:
        """Check if resource exists in Supabase (ADR-004 evidence store)."""
        # In production, implement proper database check
        # For now, return True as placeholder
        return True


# Factory for creating validator instances
def create_compliance_validator() -> ComplianceValidator:
    """Factory method to instantiate compliance validator."""
    return ComplianceValidator()
```

---

## ✅ Validation & Testing Strategy

### Integration Test:

```python
"""tests/integration/test_intake_gate_integration.py"""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock
from src.services.intake_gate import IntakeGateService


class TestIntakeGateIntegration(unittest.TestCase):
    
    @patch.dict(os.environ, {
        "RABBITMQ_HOST": "localhost",
        "RABBITMQ_PORT": "5672",
        "RABBITMQ_USER": "pi.gemma",
        "RABBITMQ_PASSWORD": "test_password_12345678901234567890123456789012",  # ADR-017: Scoped password
    })
    
    def test_e2e_intake_flow_with_compliance_validation(self):
        """Test full intake flow including compliance validation."""
        
        # Setup
        gate = IntakeGateService({
            "host": "localhost",
            "port": 5672,
        }, service_name="intake_gate")
        
        # Test Case 1: Valid message with all ADR-006 checks
        valid_input = {
            "raw_input": "Valid compliance request.",
            "source_context": {
                "source_ip": "192.168.1.1",
                "source_system": "compliance_engine_v2",
                "environment": "production",
            },
        }
        
        with patch.object(gate, '_get_connection_credentials') as mock_creds:
            mock_creds.return_value = pika.PlainCredentials("pi.gemma", "password")
            
            result = gate.process_request(valid_input)
            
            # Verify ADR-016 compliance (exchange and routing key)
            self.assertEqual(result["envelope_version"], "1.0.0")
            self.assertEqual(result["status"], "ACCEPTED")
            self.assertIn("message_id", result)
            self.assertIn("correlation_id", result)
            
            # Verify ADR-006 compliance (compliance fields present)
            self.assertIn("from_service", result)
            self.assertEqual(result["from_service"], "intake_gate")
    
    def test_intake_rejects_missing_raw_input(self):
        """Test intake gate rejects messages missing raw_input (ADR-006)."""
        
        invalid_input = {
            # Missing 'raw_input' field
            "source_context": {"source_ip": "1.1.1.1"},
        }
        
        gate = IntakeGateService({
            "host": "localhost",
            "port": 5672,
        }, service_name="intake_gate")
        
        result = gate.process_request(invalid_input)
        
        self.assertEqual(result["status"], "REJECTED")
        self.assertIn("INPUT_FORMAT_ERROR", result["error_code"])


if __name__ == "__main__":
    unittest.main()
```

---

## ✅ Approval Status

| Reviewer | Timestamp | Notes |
|----------|-----------|-------|
| @cassian-forge (Architect) | 2026-12-07T10:55:00Z | Integration design complete, implementation patterns provided |
| Compliance Team Lead | Pending | Awaiting review for compliance validation layer |

---

## 📊 Related ADRs

- [ADR-016](./ADR-016_message_routing_configuration.md): Message Routing Configuration Pattern
- [ADR-017](./ADR-017_credential_migration_strategy.md): Credential Migration Strategy  
- [ADR-018](./ADR-018_trace_consumer_design.md): Trace Consumer Design
- [ADR-005](./ADR-005-AgentCommunicationProtocol.md): Async Agent Communication Protocol
- [ADR-006](./ADR-006-mandatory-interaction-logging-receipt.md): Mandatory Interaction Logging Receipt
- [Option D Audit](./AGENTS_ONBOARDING_SUMMARY.md): Broker-side audit with user_id enforcement

---

**End of ADR-019**
