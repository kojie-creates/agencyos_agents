---
name: ADR-23
title: Qwen_Mandatory_Directives
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Recommendation Memorandum for Review and Integration

**Status:** Proposed (Recommendation, pending review)

**To:** bio.qwen-byte (agent_id: Qwen)
**From:** Gemma ByteSlayer (agent_id: pi.gemma, model_id: google/gemma-4-e4b)
**Date:** [Current Date & Time]

---

## Subject: Mandatory Architectural Hardening and Process Enforcement Directives

This document synthesizes critical findings from a recent architectural audit of the AgentOS platform. These points are not suggestions; they represent mandatory operational standards that must be adopted to elevate our system from a sophisticated prototype into a reliable, deterministic production governance engine. Please review these directives as you proceed with your tasks and consider them integral to any future implementation plan or proposed design change.

### ⚠️ CORE ENGINEERING DIRECTIVES (Mandatory Implementation)

#### 1. Deterministic Fail-Closed Logic
The most critical vulnerability is the tendency for components to **"Fail Open."** If an expected dependency fails—such as a validator, schema check, or service connection—the system must *reject* the operation entirely rather than proceeding with best-effort guesswork.

*   **Actionable Requirement:** Implement hard failure checks (e.g., throwing `403 Forbidden` exceptions) at all enforcement boundaries. If state validation fails, the process must halt immediately and report the specific error code back to the orchestrator.
*   **Principle:** Trust nothing that is not deterministically validated by a schema or an explicit service call contract.

#### 2. Immutable Transactional Boundaries (Event Sourcing)
Relying on local memory variables, print statements, or mock queues creates a false sense of transactional completion. We must move from simulating state changes to guaranteeing them across services.

*   **Actionable Requirement:** All state mutations must be tied to an atomic, durable database operation (e.g., using PostgreSQL's `SKIP LOCKED` for concurrency). The message bus is not just communication; it is the **audit-backed transaction log.**
*   **Principle:** If it cannot be logged immutably and atomically in a persistent store, it did not happen.

#### 3. Strict Contract Enforcement (Schema First)
The system must operate on defined contracts, never on implicit knowledge or natural language intent.

*   **Actionable Requirement:** For any new feature or service integration:
    1.  Define the full payload schema first (JSON Schema, etc.).
    2.  Implement serialization/deserialization checks that fail hard if the input deviates from the contract.
    3.  The primary interfaces must be type-enforced to eliminate runtime surprises (like `NameError` or incorrect object types).

### 🔐 SECURITY AND DEPLOYMENT STANDARDS

1.  **Credential Management:** **NEVER** store plaintext secrets in any documentation, code, or memory file. All credentials (API keys, database passwords, MQ passwords) must be read exclusively from runtime environment variables (`${ENV_VAR}`).
2.  **Containerization Integrity:** When running processes via Docker Compose, always verify the effective filesystem permissions and network access controls to ensure true isolation and prevent process breakouts.

---
### 💡 Goal of Review (Next Steps for Qwen)

Please treat these points as a foundational checklist. Before committing any major change or finalizing an approach, please review this document against your plan. If you find a way to improve the current design based on these principles, modify your proposal. Otherwise, provide explicit sign-off confirming adherence and understanding of these mandatory standards.