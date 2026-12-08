# ✨ AgencyOS Agent Kernel Architecture & Design Specification (v1.0)

**Date:** 2024-06-19
**Author:** AI Coding Assistant
**Signatory:** The System Architecture Consensus Team (AI-Generated Contract Model)

***

## 📜 Overview and Mandate

This document serves as the single source of truth for the AgencyOS Agent Kernel. Its primary goal is to enforce **Formal System Specification Engineering**, defining all mandatory contracts, schemas, and process flows that govern how agents interact with system state. All development must be anchored by external laws or frameworks ("The Anchor") and cannot be self-grounding.

**Core Principle:** *Provable AI* and *Forensic Verifiability*. Every state change must be traceable, auditable, and justifiable through defined contracts and processes.

## 🎯 Architectural Goal & Workflow (ADR-009)

All core logic is mandated to pass through a single, atomic processing gate:

$$\text{Input} \xrightarrow{\text{ComplianceValidator}} \text{StateService} \xrightarrow{\text{EvidenceStore}} \text{CMSM Write}$$

The **StateService** maintains ownership of the transaction boundary for state mutation (ACID), ensuring atomicity and mandatory rollback on failure.

### Key Components:
1.  **Input:** The raw message from an originating agent (`AgencyOSMessageEnvelope`).
2.  **Validator ($\text{ADR-003}$):** Checks incoming data against established governance rules. *Mandatory Gate.* Failure raises `ComplianceValidationError`.
3.  **EvidenceStore ($\text{ADR-004}$):** Generates a cryptographically verifiable proof receipt, hashing the state difference and attaching required evidence.
4.  **StateService:** Orchestrates Steps 2 & 3; manages the database transaction boundary (BEGIN $\rightarrow$ COMMIT/ROLLBACK).
5.  **CMSM Write:** The final atomic write to the canonical record of truth (`canonical_state_machine`).

## 🧱 System Contracts & Data Models

### 1. Canonical Message Envelope (`AgencyOSMessageEnvelope`)
(Source: `src/contracts/agencyos_contracts.py`)
Defines mandatory metadata for *all* inter-service communication, ensuring context is never lost.

| Field | Type | Mandate | Purpose |
| :--- | :--- | :--- | :--- |
| `envelope_version` | String | Mandatory | Ensures forward compatibility. |
| `message_id` | UUID/String | Generated | Unique ID for this specific message instance. |
| `correlation_id` | UUID/String | Provided | Links all related messages (The Transaction Group). |
| `from_service` | String | Mandatory | The originating service actor. **Crucial for rule lookup.** |
| `to_service` | String | Mandatory | The intended recipient service. |

### 2. State Management Contracts
*   **CMSM (`canonical_state_machine`):** The single, authoritative source of truth (the current state).
*   **Interaction Log:** An immutable audit log recording every raw message and metadata transaction attempt.
*   **Evidence Ledger:** A non-repudiable record of justification for *why* a state change was allowed, linked via `ProofReceipt`.

## 🛡️ Security & Reliability Mandates (Non-Negotiable)

1.  **Least Privilege Access ($\text{RBAC}$):** All database interactions must use restricted Role-Based Access Control, limiting writes only to controlled RPC/Stored Function calls. Direct DML/DDL access is forbidden for services.
2.  **Failure Closed:** Any exception or failure at *any* point in the ADR-009 flow (Validation, EvidenceStore) **MUST** trigger a full database transaction rollback and rejection of the change.
3.  **Abstraction Layer ($\text{DI}$):** All business logic must interact solely with `DatabaseGateway` to guarantee full unit testability via mocking.

## 💻 Implementation Summary & Gatekeepers

### 1. The Database Gateway (`src/core/db_gateway.py`)
The abstract layer separating business logic from persistence concerns. Contains two concrete implementations:
*   **MockDBGateway:** Used for Unit Testing (Isolation).
*   **SupabaseDatabaseGateway:** Used for Integration Testing (Live Connection).

### 2. ComplianceValidator (`src/services/ComplianceValidator.py`)
The first line of defense. It fetches rules using `db_gateway` and validates the payload against them. **Crucially, it raises `ComplianceValidationError` upon failure, halting the entire process.**

### 3. EvidenceStore (`src/services/EvidenceStore.py`)
Creates a tamper-proof record (`ProofReceipt`). Uses cryptographic hashing to guarantee that any state change can be traced back to verifiable evidence and justification. Writes necessary ledger entries via `db_gateway`.

### 4. StateService (`src/services/StateService.py`)
The orchestrator. It manages the transactional boundary:
*   `await self.db.begin_transaction()` $\rightarrow$ Execute Validator $\rightarrow$ Execute EvidenceStore $\rightarrow$ Commit CMSM & Log.
*   Handles `try...except ComplianceValidationError`, ensuring a mandatory rollback if any step fails.

## 🧪 Testing Strategy (Verification Phase)

The system is validated using a multi-layered testing approach:

1.  **Unit Tests (`tests/unit`):** Test *internal logic* of each service in isolation, relying entirely on `MockDBGateway`. (E.g., Does the Validator correctly detect missing UUIDs?)
2.  **Integration Tests (`tests/integration`):** Test the *system flow* across services by utilizing a live connection to `SupabaseDatabaseGateway`. This proves transactional integrity and contract adherence in a near-production environment.

***
*This document is an evolving artifact. Any changes to the core contracts or ADRs must be accompanied by a formal review and update of this specification.*