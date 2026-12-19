---
name: ADR-6
title: Evidence_Store_Interface
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-004: EvidenceStore and Proof Chain Contract v1.0
**Status:** Proposed
**Related Contracts:** AgencyOSMessageEnvelope, canonical_state_machine, interaction_log

## 📝 Context and Problem Statement
In a highly governed system, every state transition or functional outcome must be traceable back to irrefutable evidence. The **EvidenceStore** is the dedicated mechanism for capturing proof (hashes, receipts, external attestations) that justifies why an action was taken or why a rule violation was mitigated/exempted.

## ✅ Decision: Service Interface Definition
The EvidenceStore operates as a write-heavy, immutable repository of *justification*. It does not validate rules; it merely records the successful outcome and its supporting evidence chain, thereby creating the **Provenance** required for an auditable state change.

**Service Signature:** `store_evidence(transaction: dict) -> ProofReceipt`

### Input Contract Requirements:
The service requires a detailed transaction object which must include:
1.  **`source_message_id`**: The `message_id` from the initiating message (links to `interaction_log`).
2.  **`state_diff`**: A map detailing the exact change being proposed for the state machine (`entity_type`, `field`, `old_value`, `new_value`). This allows for precise diffing and proof generation.
3.  **`evidence_attachments`**: A list of raw proofs (e.g., external document hashes, human attestations, query results) that justify the transition. Each attachment must be cryptographically hashed (SHA-256).

### Output Contract Requirements:
The service returns a `ProofReceipt` object, which is crucial for anchoring future state transitions. The receipt must contain:
1.  **`receipt_uuid`**: A unique identifier for this specific set of proofs.
2.  **`proof_chain_hash`**: A hash calculated over *all* inputs (source message ID, state diff, and all attachment hashes). This makes the evidence cryptographically immutable from its moment of recording.
3.  **`justification`**: A structured text field providing human-readable rationale for the transition, which must explicitly reference the governing ADR or rule being followed/overridden.

### Internal Process Flow Mandate:
1.  **Input Validation:** Check if `source_message_id` exists in the `interaction_log`. If not, reject the transaction with a "Missing Provenance" error.
2.  **Hash Chain Generation:** Calculate and store the `proof_chain_hash`. This hash is what future services must reference to prove they are acting on *this specific* set of justified proofs.
3.  **Storage:** All receipts and underlying evidence hashes are written to a dedicated, append-only Evidence Ledger (conceptually separate but linked by UUIDs).

## 🔑 Rationale and Governance Alignment (The 'Why')
This service directly implements the **Provable AI** mandate. It ensures that state changes (`canonical_state_machine` writes) are not magic; they must be justified, evidenced, and immutably receipted *before* they can occur.

**Dependency:** This service is mandatory for Step 3 of the ADR-009 process flow ($\text{StateService} \rightarrow$ Compliance Engine $\rightarrow$ Regulatory Gate).
