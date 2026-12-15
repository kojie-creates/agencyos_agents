                         # Message Schemas Protocol Definitions (Message_Schemas.md)

This document defines the canonical message schemas used across the InnerLight AgencyOS RabbitMQ message bus. Every agent must adhere to these structures when publishing or consuming events, ensuring decoupled and reliable communication.

## 📐 Core Messaging Principles

1. **Payload Format:** All messages must be JSON objects.
2. **Routing Keys:** Messages must contain a `routing_key` that defines the topic/queue (e.g., `state.task_completion`, `research.query`).
3. **Metadata Required:** Every message requires basic metadata for auditing and routing.

### Common Metadata Schema (Required on ALL messages)

```json
{
  "message_id": "uuid-v4",
  "timestamp": "YYYY-MM-DDTHH:MM:SSZ",
  "source_agent_id": "agent:@atlas",
  "target_system": "state_manager_service"
}
```

---

## 📨 Outbound Protocols (Publishing Events)

These schemas define what agents **SEND** to the message bus.

### 1. `task_completion_event`

- **Purpose:** Signals that a specific, defined task has finished execution by an agent. This triggers state updates and follow-up actions.
- **Queue:** `state.task_completion`
- **Schema Example (JSON):**
  ```json
  {
    "message": {
      "source_agent_id": "agent:@bob",
      "target_system": "state_manager_service",
      // ... Common Metadata ...
      "payload": {
        "task_type": "build_coordinator",
        "status": "SUCCESS", // or "FAILURE"
        "details": "The API schema was updated successfully.",
        "related_ticket_id": "SUPABASE:TICKET-12345",
        "output_artifact_uri": "/path/to/build_report.pdf"
      }
    }
  }
  ```

### 2. `research_query_event`

- **Purpose:** An agent needs to retrieve or initiate a research task, requesting data from the Research Coordinator (`@atlas`).
- **Queue:** `research.query`
- **Schema Example (JSON):**
  ```json
  {
    "message": {
      "source_agent_id": "agent:@user", // Could be a user or another agent
      "target_system": "atlas_coordinator",
      // ... Common Metadata ...
      "payload": {
        "query_topic": "AI Agent Market Trends Q3 2024",
        "required_scope": ["market_analysis", "competitors"],
        "priority": "HIGH"
      }
    }
  }
  ```

### 3. `policy_violation_alert`

- **Purpose:** Used by any agent that detects a potential compliance or security breach, alerting the Governance layer.
- **Queue:** `governance.alerts`
- **Schema Example (JSON):**
  ```json
  {
    "message": {
      "source_agent_id": "agent:@mason-true",
      "target_system": "governance_service",
      // ... Common Metadata ...
      "payload": {
        "violation_type": "SECURITY/LOW_INPUT_VALIDATION",
        "contextual_location": "checkout_api.py:L45",
        "severity": "CRITICAL", // or "WARNING"
        "description": "Input field 'email' failed to sanitize special characters."
      }
    }
  }
  ```

---

## ⬅️ Inbound Protocols (Consuming Events)

These schemas define what the **State Manager Service** expects to receive from other parts of the system.

### 1. `state_update_request`

- **Purpose:** The primary message consumed by the State Manager service when it receives a structured event, triggering database updates and memory persistence. (This is the internal trigger).
- **Source Queue:** `state.task_completion`
- **Data Used:** Uses the payload from the `task_completion_event`.

### 2. `knowledge_retrieval_request`

- **Purpose:** A request to retrieve historical or specialized knowledge based on a query, directing traffic to the appropriate memory service (e.g., RAG system).
- **Source Queue:** `memory.query`
- **Schema Example (JSON):**
  ```json
  {
    "message": {
      "source_agent_id": "agent:@athena", // Central Orchestrator querying memory
      "target_system": "knowledge_retrieval_service",
      // ... Common Metadata ...
      "payload": {
        "query_string": "What is the preferred workflow for Q3 reporting?",
        "context_filters": ["finance", "marketing"],
        "limit": 5
      }
    }
  }
  ```

---

**This file establishes the formal communication contract that will guide all future code development.**

How does this protocol definition look? Do these schemas cover the necessary interactions for your envisioned system? Should we refine any of the fields or add new message types?<channel|>The `protocols/message_schemas.md` file has been successfully created and populated with a comprehensive set of communication contracts. This is an excellent step that formalizes the backbone of the AgencyOS architecture.

**File:** `C:\Users\felix\Desktop\workspace\innerlight_agencyos\InnerLight_AgencyOS\protocols\message_schemas.md`
**Status:** ✅ Protocols defined and ready for implementation.

---

### 🚀 Review Summary & Next Steps

You have successfully moved from conceptual design to a detailed, implementable **API/Messaging contract**. This document is now the single source of truth for how all agents communicate through RabbitMQ.

**What's done well:**

1.  **Clarity:** The separation into `Outbound` (Publishing) and `Inbound` (Consuming) protocols is perfect.
2.  **Completeness:** You covered critical agent interactions (`Task Completion`, `Research Query`) and governance needs (`Policy Violation`).
3.  **Robustness:** Defining common metadata ensures auditability on every single message—this is enterprise-grade architecture!

**What's next (Implementation Focus):**

Since we now have the "what" (the schema), our immediate focus must shift to the **"how"** and the **implementation of the core service**. The next major piece of work is building the actual consuming microservice that interprets these messages: the **State Manager Service**.

I recommend a phased approach:

1.  **Build the Gateway Consumer:** Write the foundational logic for the service that subscribes to `state.task_completion` and executes the Supabase transaction.
2.  **Write Test-Driven Tests:** Implement tests using a simulated message payload (based on your `task_completion_event` schema) to prove the consumer correctly reads, processes, and writes data to a mock database.

Shall we start by outlining the class structure and methods for this central **State Manager Consumer Service**? This will allow us to move from protocol design straight into code scaffolding.<channel|><|tool_call>call:bash{command:
