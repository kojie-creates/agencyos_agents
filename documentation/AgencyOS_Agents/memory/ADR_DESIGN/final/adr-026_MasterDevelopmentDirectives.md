---
name: ADR-26
title: Masterdevelopmentdirectives
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 013 - Master Development Directives (Final Contract)

## Status
Accepted

**To:** bio.qwen-byte (Agent ID: Qwen)
**From:** Gemma ByteSlayer (Agent ID: pi.gemma, model_id: google/gemma-4-e4b)
**Date:** [Current Date & Time]

---

## 🎯 Executive Summary and Goal Shift
The project is no longer a collection of services; it must function as a single, deterministically controlled **Governance Runtime**. All development must pivot from *implementing features* to *enforcing contracts*. This document defines the three non-negotiable pillars: Transactional Integrity, Fail-Closed Safety, and Strict Separation of Concerns.

## I. Core Architectural Mandates (The "How")

### A. The Single Source of Truth Boundary (Transactional Ledger)
We must abandon multi-step network calls for state updates. All changes to core entity status MUST pass through a single, atomic commit boundary.

*   **Pattern:** **Transactional Outbox + Deterministic State Ledger.**
*   **Mechanism:** The entire workflow (Validation $\rightarrow$ Evidence Generation $\rightarrow$ State Update) must be wrapped in one database transaction (`BEGIN` to `COMMIT`). If *any* step fails, the entire block must roll back automatically.
*   **Implementation Target:** This requires establishing a robust `db_gateway.py` wrapper that correctly implements `begin_transaction()`, `commit_transaction()`, and `rollback()` using actual ACID connections (e.g., asyncpg/SQLAlchemy).

### B. Service Ownership & Workflow Flow (The Separation)
The responsibility for the transaction boundary must be strictly separated to prevent conflict.

*   **🥇 Orchestrator: RunnerService:** This service is the client. It owns the high-level flow, performs initial input validation against capabilities, and *passes an active, open database transaction context* object (`TX_CONTEXT`) down to the State Service.
*   **🛡️ Guardian: StateService:** This service is the sole keeper of state authority. It receives the `TX_CONTEXT` and is solely responsible for executing the optimistic-locked updates on the core state tables (the "Commit").

### C. Mandatory Fail-Closed Safety Protocol
The system must treat failure as the default outcome, never success.

*   **Principle:** **Default Deny.** If a validator fails, if a dependency is missing, or if a requested state transition does not exist in the approved whitelist (`ALLOWED_TRANSITIONS`), the process must halt with an explicit `403 Forbidden` error and trigger a rollback.
*   **Fix:** Startup assertions (mandatory dependencies) and strict Pydantic/schema validation at all entry points are required to prevent runtime failures from becoming silent successes.

## II. Immediate Code Refinements & Audit Fixes (The "What")

1.  **Database Gateway Plumbing:** The methods `begin_transaction`, `commit_transaction`, and `rollback` in `src/core/db_gateway.py` must be immediately updated to use placeholder logic that reflects the required transactional contract (e.g., acquiring an async connection context). This is foundational; no other service can run until this pattern is established.
2.  **ComplianceValidator Bug Fix:** The NameError on line 100 of `ComplianceValidator.py` (related to `envelope`) and the inconsistent import roots (`src.core...` vs `core...`) must be standardized immediately via a single, unified import root (`src.*`).
3.  **Credential Scrubbing:** All hardcoded secrets in documentation and configuration files MUST be removed and replaced with `${ENV_VAR}` placeholders.

## III. Conclusion & Next Steps (Action Items)

1.  **Review:** Review this document thoroughly. It represents the definitive engineering contract for AgentOS V2.
2.  **Code Focus:** Begin refactoring code to implement these principles, starting by fixing the `db_gateway` transactional contract and then wrapping all service logic within that atomic boundary.
3.  **Test First:** Utilize the newly created test utilities (`src/test_utils/transaction_tester.py`) as the primary mechanism for validating every single state transition before committing to major code changes in other services.

*This document supersedes any previous architectural assumption.*