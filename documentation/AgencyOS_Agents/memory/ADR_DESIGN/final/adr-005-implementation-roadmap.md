---
name: ADR-5
title:  Implementation Roadmap
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 003 - Implementation Roadmap (State Machine & Runner)

## Status
Proposed

## Goal
To systematically migrate the codebase from its current state to an event-driven, highly decoupled architecture governed by a Canonical State Machine Model (CSMM) and executed through a dedicated Agent Runner.

## High-Level Phases
The entire refactor is broken into three major phases: Setup/Contracts, Logic Migration, and Integration/Cleanup. Each phase must be treated as a milestone requiring testing before moving to the next.

### Phase 1: Contract Definition & Infrastructure Setup (The Foundation)
**Objective:** Establish the core communication channels and the single Source of Truth without altering any existing business logic's *behavior*.
*   **Task 1.1: State Service Schema:** Define the precise database schema for the CSMM in Supabase (e.g., `entity_id`, `current_state`, `transitioned_from`, `timestamp`). Create the minimal CRUD API wrapper.
*   **Task 1.2: Runner Skeleton:** Implement a dummy/mock `RunnerService` that successfully subscribes to a message queue and logs the received payload, but *does not perform any real I/O*. This confirms connectivity.
*   **Task 1.3: Message Payload Contract:** Define the universal JSON schema for all messages (e.g., `{ "source": "service_name", "target_entity": "...", "payload": {...} }`).

### Phase 2: Logic Migration & Decoupling (The Core Work)
**Objective:** Refactor existing domain services (`compliance_agent`, `compliance_engine`) to read from the CSMM and only *request* actions via messages, rather than performing them directly.
*   **Task 2.1: Compliance Engine State Read:** Modify `compliance_engine` logic to first query the CSMM for the current state of a compliance record before proceeding with any calculation or decision making.
*   **Task 2.2: Governance/Assembly Logic Refactor:** Identify all service paths that perform actions (e.g., updating a status) and rewrite them. Instead of calling an internal function that writes to a database, the function must now generate a structured message payload and send it to the Runner queue for execution.
*   **Task 2.3: State Validation Enforcement:** Implement preliminary validation within the domain services (e.g., "Can we move from `PENDING` to `APPROVED`?"). If not, raise an exception immediately before even attempting to call the runner.

### Phase 3: Full Integration & Operationalization (The Polish)
**Objective:** Replace mock dependencies with real components and ensure the system runs end-to-end reliably.
*   **Task 3.1: Runner Implementation:** Update the `RunnerService` to consume valid messages, perform the actual I/O (database writes, external API calls), and manage transaction boundaries.
*   **Task 3.2: End-to-End Testing:** Create new e2e tests (`tests/test_harness.py`) that simulate a full lifecycle flow by sending messages through the message queue to confirm state transitions correctly in the SSOT.
*   **Task 3.3: Cleanup & Deployment Readiness:** Remove all legacy, tightly coupled operational code paths from the domain services and update `docker-compose.yml` to reflect the new service roles (e.g., emphasizing the Runner and State Service).

## Next Action Items
We will start with **Phase 1**. Let's focus on Task 1.1: Defining the core schema for the CSMM in Supabase.