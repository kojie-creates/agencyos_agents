---
name: ADR-15
title: State_Service_Rpc_Contract
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-009: StateService Remote Procedure Call (RPC) Contract v1.0
**Status:** Proposed
**Mandate:** Defines the single, atomic transaction boundary for all state mutations in AgencyOS. All core business logic must execute through this gate.

## 📝 Context and Problem Statement
The system's primary vulnerability is race conditions or partial updates where one component (e.g., the Validator) succeeds but another fails to commit its changes (e.g., EvidenceStore). To ensure data integrity, all state mutations must be wrapped into a single, ACID-compliant transaction executed by the StateService. This RPC call acts as the final atomic gatekeeper for the entire AgencyOS process flow ($\text{Input} \rightarrow$ Validator $\rightarrow$ StateService $\rightarrow$ Compliance Engine...).

## ✅ Decision: The Transactional Flow Contract
The `StateService` must implement a single, guarded method that coordinates all necessary external services and database writes in sequence. Failure at any step must trigger an immediate transaction rollback, ensuring atomicity.

**Primary Service Signature:** `process_transition(message: AgencyOSMessageEnvelope) -> TransitionReceipt`

### Input Contract Requirements:
1.  **`message`**: The incoming `AgencyOSMessageEnvelope`. This object contains the entire context (source, target, payload, correlation\_id).

### Output Contract Requirements:
The service must return a `TransitionReceipt` confirming the outcome of the transaction attempt:
*   **Success:** `{ "success": true, "new_state": {...}, "proof_receipt_uuid": "...", "message": "State updated successfully." }`. Includes the necessary pointers for auditing.
*   **Failure:** `{ "success": false, "reason": "Rule Violation (GOV-R001)", "violation_details": [...] }`. Provides immediate, actionable feedback on why the transition was blocked or rejected.

### Internal Process Flow Mandate (The Transactional Sequence):
The StateService RPC must execute the following steps *atomically* within a database transaction block:

**Phase 0: Pre-Check & Isolation:**
1.  Validate `message` authenticity against known issuers (`from_service`).
2.  Begin Database Transaction Block.

**Phase 1: Validation (The Gatekeeper):**
1.  Call **ComplianceValidator**: Validate the incoming message payload using `ADR-003`.
    *   **If Failed:** Rollback and return failure. Do not proceed.
    *   **If Warning:** Log warning, but allow continuation if authorized by the contract (e.g., minor metadata gaps).

**Phase 2: Evidence & State Change Preparation:**
1.  Call **EvidenceStore**: Store the necessary proofs and generate the `proof_chain_hash` using `ADR-004`. This hash is critical; it ties the state change to auditable proof *before* the state is committed.
    *   If this fails, Rollback and return failure (The evidence must precede the claim).

**Phase 3: State Commitment (The Write):**
1.  Use `V_current_entity_state` to find the current authoritative record.
2.  Apply the state diff provided in the message payload, generating the new state JSON structure.
3.  Insert a record into `canonical_state_machine`, using the transaction's successful `correlation_id`. This is the only write that modifies CMSM.
4.  Log the entire process (input and output) to `interaction_log`.

**Phase 4: Finalization:**
1.  Commit Database Transaction Block. Return the `TransitionReceipt`.
2.  If a rollback occurred, commit failure status (logging the attempted transition details for post-mortem analysis).

## 🔑 Rationale and Governance Alignment (The 'Why')
This RPC contract solidifies the entire governance model by making the system's logic **enforced at the data layer**, not merely advised via code. By wrapping all interactions in a single, atomic unit, we guarantee that either the state is updated completely AND proven, or nothing changes at all—achieving absolute transactional integrity required for an auditable AI kernel.

**Dependency:** This service relies entirely on the successful contract definitions from ADR-003 and ADR-004, and it writes to the tables defined in `001_create_csmm.sql` and `002_add_csmm_rules.sql`.
