---
name: ADR-11
title:  Agentcommunicationprotocol
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architecture Decision Record (ADR-005): Asynchronous Agent Communication Protocol

## 🎯 Goal & Problem Statement

**Goal:** To define and document the canonical protocol for one AI agent to communicate an event or task request to another service/agent in a non-blocking, reliable manner.

**Problem Solved:** Direct API calls (Agent A calling `http://AgentB:port/api/...`) are brittle because Agent B might be offline, overloaded, or undergoing maintenance. By using a centralized Message Bus (RabbitMQ), we ensure that communication is **asynchronous**, **durable**, and **guaranteed to be received** by the intended recipient eventually.

## ⚙️ The Core Mechanism: Event-Driven Communication

Communication relies on three pillars working together:

1.  **Message Broker:** RabbitMQ acts as the central, durable post office.
2.  **Schema Contract:** `protocols/message_schemas.md` defines the _exact_ envelope (schema) for every message. No data is sent without adhering to this contract.
3.  **Consumer Logic:** The receiving service (`MessageConsumer`) knows how to listen for and interpret messages meant specifically for it.

## 📚 Key Components & Roles

| Component                       | Role in Communication                                                                                                              | Why It Matters                                                                                                     |
| :------------------------------ | :--------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------- |
| **Sending Agent (Agent A)**     | Publishes a message payload to a defined Topic/Queue.                                                                              | Responsible for structuring the data according to `message_schemas`. Must handle retries if publishing fails.      |
| **Message Bus (RabbitMQ)**      | Acts as the reliable intermediary. It accepts the message, tags it with metadata, and holds it safely until the receiver is ready. | Provides durability. If Agent B goes down, the message sits in the queue, waiting for Agent B to come back online. |
| **Schema Contract**             | The universal blueprint (the required fields: `source_agent_id`, `target_system`, `payload`).                                      | Ensures data consistency across all agents and services, eliminating guesswork.                                    |
| **Receiving Service (Agent B)** | Subscribes to the queue/topic and consumes messages using the dedicated `MessageConsumer`.                                         | Only processes messages _it is supposed to handle_. If it gets a message for Agent C, it ignores it.               |

## 📜 The Workflow: Step-by-Step Execution

This describes a typical flow: **Agent A** wants **Service B** (e.g., the Policy Validator) to perform an action on behalf of a user.

| Step                        | Action & Actor                                                                                   | Technical Mechanism                                                                                                       | Result/Notice Received                                                                                        |
| :-------------------------- | :----------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------ | :------------------------------------------------------------------------------------------------------------ |
| **1. Intent Trigger**       | **Agent A** determines it needs Service B's expertise.                                           | Agent A constructs the message payload, adhering to the `task_delegation_request` schema.                                 | N/A                                                                                                           |
| **2. Publishing (Send)**    | **Agent A** publishes the message to the dedicated exchange (`agents.direct`).                   | The `pika` library connects to RabbitMQ and places the structured message onto the queue.                                 | Confirmation of successful publish by RabbitMQ.                                                               |
| **3. Queuing & Wait**       | **RabbitMQ** receives and holds the message.                                                     | Message is persisted on disk (durable queue). Agent A does _not_ wait for a response; it continues its work immediately.  | The system state moves to "Pending Validation."                                                               |
| **4. Consumption (Listen)** | **Service B** (`MessageConsumer`) detects an available message in its designated queue.          | Service B's consumer loop picks up the message and acknowledges receipt.                                                  | The `MessageConsumer` logs connection/message reception.                                                      |
| **5. Processing & Action**  | Service B reads the payload, executes its internal logic (e.g., running policy checks).          | The service calls internal functions (`PolicyValidator`). This is where the heavy lifting happens.                        | Success or Failure message generated by Service B.                                                            |
| **6. Response/Notice**      | **Service B** sends a response back to a dedicated "response" topic/queue, completing the cycle. | A second `MessageConsumer` (or Agent A itself) listens for responses on this queue and picks up the final result payload. | Agent A receives a _notice_ (`status: SUCCESS`/`FAILURE`) allowing it to update its state or inform the user. |

---

**Status:** Accepted

# ADR-005 END
