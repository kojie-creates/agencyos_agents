---
name: ADR-2
title:  State Machine Model
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 002 - Canonical State Machine Model (CSMM)

## Status

Proposed / Under Development

## Context

The current system suffers from ambiguity regarding the true state of an object or process. Different components may hold conflicting views of reality ("What was said" vs. "What is true"). Furthermore, complex decision logic is often mixed with operational execution, leading to tight coupling and difficulty in debugging/testing individual business rules.

## Decision

We will implement a **Canonical State Machine Model (CSMM)** as the single Source of Truth (SSOT) for all key entities within AgencyOS. All actions (whether initiated by an agent, an assembly process, or a governance rule) must resolve to a defined transition in this model. The CSMM dictates the legal and valid states for every entity.

## Impact

1.  **State Tracking:** A dedicated database mechanism (likely utilizing Supabase's structured schema) will store state transitions (`[Entity ID] -> [From State] -> [To State] @ [Timestamp]`).
2.  **Action Validation:** All business logic services must first call a `validate_transition(entity_id, requested_state)` endpoint before performing any action. If the transition is illegal or unsupported by the CSMM, the operation fails immediately with a clear error code.
3.  **Decoupling Enforcer:** This decision directly enables Goal 2 (Separation of Duties) by providing a pure, immutable contract that services must adhere to.

## Consequences

- **Positive:** Eliminates state ambiguity; simplifies auditing and debugging; makes the system inherently more reliable.
- **Negative:** Requires significant upfront effort to model all possible states and transitions for every major entity (`ComplianceRecord`, `AssemblyPlan`, etc.). Every existing service endpoint must be updated to respect this contract.

## Implementation Plan (High Level)

1.  **Phase 1: Model Definition:** Inventory all entities needing a state machine (e.g., Compliance Record, Project Scope). Define the initial set of states and valid transitions for each.
2.  **Phase 2: Core Service Creation:** Build the `StateService` microservice. This service is responsible _only_ for validating and committing state transitions to the SSOT database.
3.  **Phase 3: Integration/Refactor:** Systematically refactor `compliance_agent` and `compliance_engine` to call `StateService` at the beginning of any logical flow. The operational runner becomes a client calling this service layer, not performing the state logic itself.

---
