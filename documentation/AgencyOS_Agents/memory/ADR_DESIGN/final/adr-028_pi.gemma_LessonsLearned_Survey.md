---
name: ADR-28
title: Pi.Gemma_Lessonslearned_Survey
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 015 - Operational Lessons Learned & Best Practices for Future Teams

## Status
Accepted

**System:** AgencyOS Governance Runtime
**Reporting Timestamp (ISO 8601):** 2026-12-01T18:41:00Z
**Authorship:** Gemma ByteSlayer (pi.gemma) in collaboration with Project Owner/Architect (Qwen).

---

## 🌟 Executive Summary
This document serves as the definitive closing record for Phase [X] development and mandates the architectural standards required for production readiness. The process exposed critical gaps between conceptual design (ADRs, ADR-013) and deterministic runtime reality. Moving forward, all code must adhere to the principles of **Transactional Integrity**, **Fail-Closed Security**, and **Strict Boundary Enforcement**.

## 🚧 I. Initial Situation & Core Problems Identified
The project started with a complex system attempting to manage compliance, state transitions, and agent workflows using an early, abstract model. The audit revealed several critical systemic flaws:

1.  **Lack of Deterministic State Control:** Reliance on loosely coupled calls (Sagas) instead of a single, verifiable transaction boundary meant that partial failures could leave the system in an irrecoverable or ambiguous state (Non-Atomic Writes).
2.  **The "Fail Open" Vulnerability:** Critical components were designed to proceed with execution even if validation checks failed (e.g., `True` return on missing input), creating a false sense of security and violating the governance contract.
3.  **Infrastructure Ambiguity:** The initial `db_gateway.py` was merely print stubs, meaning that all state management was theoretical and had zero actual transactional guarantee—a major block to advancement.

## ✅ II. Resolution Path & Key Architectural Pivots

The solution required a fundamental shift from 'best-effort coordination' to 'guaranteed atomic execution.'

1.  **From Sagas to Outbox/Ledger:** We rejected complex, brittle distributed transaction models (Sagas) in favor of the **Transactional Outbox + Deterministic State Ledger**. This mandates that all state changes are committed in one single, ACID-compliant database unit.
2.  **Boundary Refinement (The Ownership Split):** The responsibilities were surgically split: `RunnerService` becomes the orchestrator/client, and `StateService` becomes the sole guardian/writer of truth. This prevents concurrency conflicts at the state level.
3.  **Implementation Contract:** The initial focus was redirected to fixing `src/core/db_gateway.py` by replacing print stubs with a mandatory transactional contract (`begin`/`commit`/`rollback`).

## 🔑 III. Final Operational Directives (The Mandatory Ruleset)

These directives are non-negotiable and must be the first checkpoint for any new feature:

1.  **Transactional Atomicity:** The entire workflow logic (Validation $\rightarrow$ Evidence Store Write $\rightarrow$ State Update $\rightarrow$ Outbox Event) must reside within a single, atomic database transaction block managed by `StateService`.
2.  **Fail-Closed Principle:** Every failure point (validation error, schema mismatch, unauthorized state jump) must explicitly throw an exception (`403 Forbidden`) that forces the entire transaction to rollback immediately. Never default to allowing execution.
3.  **Dependency Injection & Schema Enforcement:** All services must use mandatory constructor dependency injection and validate every input payload against a strict, single-source Pydantic schema (eliminating all ambiguity regarding `dict` vs. object envelopes).

## 🚀 IV. Conclusion: Next Development Focus Areas
The immediate next tasks are focused on solidifying the infrastructure to support these mandates:
1.  Implement the full ACID logic in `src/core/db_gateway.py`.
2.  Refactor all services to use this transactional gateway for all state changes.
3.  Use the test utilities (`src/test_utils/transaction_tester.py`) as the primary method of verification for all commit/rollback scenarios.

**This document confirms that the theoretical architecture is sound, provided the technical implementation adheres strictly and perpetually to these contractual mandates.**