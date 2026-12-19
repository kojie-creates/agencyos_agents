---
name: ADR-14
title:  Stateservice_Implementation
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# innerlight_agencyos/DESIGN_DECISIONS/ADR-008-StateService_Implementation.md

## Status

Accepted

## Purpose

This document details the implementation of the Canonical State Machine Model (CSMM), moving the system from state _awareness_ to state _enforcement_. This pattern mandates that all entity changes must pass through the `StateService` gatekeeper, ensuring transactional integrity across all components.

## Key Architectural Changes & Principles Enforced

### 1. Single Source of Truth (SSOT)

The database table `canonical_state_machine` is now the sole record of truth for any entity's state history. Direct writes to status fields in other tables are forbidden; all changes must be logged here first.

### 2. Domain Expert Control (Decoupling Logic)

By implementing the `csmm_rules` table, we have decoupled business logic from code deployment. Changes to transition rules (e.g., "A record can now move from PENDING $\rightarrow$ REVIEWED via an 'AUTOMATED_CHECK'") are now a database/business process change, not a codebase commit.

### 3. Resilience & Atomicity

- **Retry Logic:** The `StateService` implements exponential backoff (5 attempts) in `commit_transition`. This makes the system robust against transient network or deadlocks errors during high-load operation.
- **Transactional Safety:** All state commits are wrapped in a single database transaction, ensuring that either _all_ writes succeed (state log + entity update) or _none_ happen.

## Technical Dependencies & Operational Requirements

1.  **Dependencies:** The `supabase` Python client and the necessary environment variables (`SUPABASE_URL`, `SUPABASE_KEY`) must be correctly configured in the deployment container/environment.
2.  **Operational Flow:** All services must update their workflow to: **(Read Current State $\rightarrow$ Call `StateService().process_transition()` $\rightarrow$ Act on Result).**

## Next Steps & Finalization

1.  The next phase is to execute the comprehensive integration tests, using mocks for dependencies that are hard to simulate (like the database connection).
2.  Once tests pass, we confirm deployment by executing the final sequence of manual/automated actions via `docker-compose up --build -d`.
