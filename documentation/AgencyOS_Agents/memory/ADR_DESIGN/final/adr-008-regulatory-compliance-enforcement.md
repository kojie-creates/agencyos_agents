---
name: ADR-8
title:  Regulatory Compliance Enforcement
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 004 - Regulatory Compliance Enforcement (RCE)

## Status
Proposed / Under Development

## Context
The innerlight_agencyos system is designed for highly regulated environments, dealing with domains like healthcare, finance, and national security (as evidenced by the Orin project review). Merely tracking a state transition (e.g., 'PENDING' to 'APPROVED') is insufficient; we must prove that **every single transition** adheres to specific regulatory standards at the moment it occurs. The CSMM (ADR-001) provides *what* changed, but this ADR defines *why* that change was allowed.

## Decision
We are adopting a **Regulatory Compliance Enforcement (RCE)** layer. This layer sits logically between the domain logic and the operational Runner Service. Before any state transition is committed to the canonical_state_machine table, it must pass through a mandatory `ComplianceValidationService`.

This service will:
1.  Identify all applicable regulations/articles based on the entity type (e.g., if Entity='HealthcarePatient', apply EU AI Act Articles 9-12).
2.  Check if the proposed transition violates any regulatory constraint defined in the system's knowledge base (the 'Ruleset').
3.  If compliant, it not only records the state change but also requires an explicit **Proof of Compliance** artifact attached to the event log, confirming which rules were satisfied and by what evidence.

## Impact
1.  **CSMM Enhancement:** The `canonical_state_machine` table (ADR-001) must be updated to include fields for compliance proof:
    *   `regulatory_articles_met`: An array of strings listing the satisfied articles/rules (e.g., `["EU_AI_Act_Art9", "DORA_Art5"]`).
    *   `compliance_evidence_hash`: A cryptographic hash (SHA-256) pointing to external evidence that proves compliance for this transition.
2.  **Runner Enhancement:** The Runner Service must now interact with a `EvidenceStoreService` and use the results of the `ComplianceValidationService` before committing an event.
3.  **Domain Logic Shift:** Domain services cannot simply request "transition X"; they must request "transition X, **because** it satisfies Regulation Y, which is proven by Z."

## Consequences
- **Positive:** Elevates the system from merely tracking state to providing *provable compliance* at every step of the process. This fulfills the highest standards required for regulated industries.
- **Negative:** Significantly increases complexity and latency per transaction. The cost of failing a validation check is extremely high (must block operation completely).

## Implementation Plan (Integration)
1.  **Phase 0: Schema Update:** Modify `database/schema_migrations/001_create_state_machine.sql` to include compliance fields.
2.  **Phase 1: Evidence Store:** Build the dedicated service for storing and hashing evidence artifacts, fulfilling the `compliance_evidence_hash` requirement.
3.  **Phase 2: Validation Engine:** Implement the core logic of the `ComplianceValidationService`, allowing it to take `(entity_type, requested_state)` and return a list of *required* rules that must be checked.

---