---
name: ADR-17
title:  Service Runner
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 004 - Decoupling Operational Concerns (The Agent Runner)

## Status

Proposed / Under Development

## Context

Current services often mix "What to do" (the complex decision logic, e.g., `if X then Y`) with "How to do it" (the operational execution, e.g., making an HTTP call, updating a record). This coupling makes testing difficult and limits the ability to swap out underlying communication mechanisms (e.g., moving from direct RPC calls to message queues) without rewriting core logic.

## Decision

We will introduce a dedicated, minimal service layer called the **Agent Runner**. The role of this runner is strictly limited to:

1.  Receiving structured requests via defined message payloads.
2.  Executing I/O operations (Database writes, API calls).
3.  Reporting outcomes (Success/Failure/Partial) back through the message bus or callback mechanism.

The _logic_ (e.g., "If a compliance score drops below 80%, then alert Governance") must reside in separate, pure functions within domain-specific services (`ComplianceEngine`, `GovernanceLogic`) that only consume the validated state from the CSMM (ADR-001). They should never directly write to external systems; they call the Runner's exposed interfaces.

## Impact

1.  **Interface Contract:** The primary contract becomes the message payload structure, not method signatures. All services must serialize requests into a common format (e.g., JSON schema enforced by RabbitMQ messages).
2.  **Reliability:** By separating execution from logic, we improve reliability. If an external API fails, the failure is contained to the Runner and reported back; the core decision logic remains pristine and testable in isolation.
3.  **Testability:** We can unit test all business logic (the "What") using mocked Runners, without needing a live database or network connection for every test case.

## Consequences

- **Positive:** Maximum decoupling; superior test coverage possible; easy to scale the Runner service horizontally as load increases.
- **Negative:** Increased complexity in deployment and messaging infrastructure; requires careful management of message payloads and error handling across services.

## Implementation Plan (High Level)

1.  **Phase 1: Define Message Bus Contract:** Formalize the universal request/response schema for all interactions between services and the Runner.
2.  **Phase 2: Build Minimal Runner:** Create a dedicated `RunnerService` container that subscribes to messages, executes I/O (Database/API), and handles retries/failure reporting. This service must be robust and simple.
3.  **Phase 3: Logic Migration:** Refactor existing services (`compliance_engine`, etc.) to become pure state consumers. They read the state, apply rules, and _request_ actions from the `RunnerService` via messages, rather than performing those actions themselves.

---
