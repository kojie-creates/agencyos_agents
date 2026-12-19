---
name: ADR-13
title:  System Implementation Signoff
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 007 - System Implementation Sign-Off Checklist

## Status

Accepted

## Goal

To serve as a single source of truth checklist that translates all architectural decisions, contracts, and schemas into actionable development tasks. This document transitions the project from the _design_ phase to the _implementation_ phase.

## Summary of Architectural Achievements (The Governance Stack)

We have successfully defined an enterprise-grade, fully auditable system architecture governed by seven core concepts:

1.  **CSMM (ADR-001):** The central source of truth for entity state and compliance.
2.  **Runner Pattern (ADR-002):** Decouples execution from logic via the Agent Runner Service.
3.  **Regulatory Compliance (ADR-004):** Mandatory validation based on rulesets, proving regulatory adherence at the time of change.
4.  **Interaction Logging (ADR-006):** Establishes a mandatory record for every communication attempt (Intent $\rightarrow$ Action $\rightarrow$ Result) using `ticket_id` and `correlation_id`.

## 🔮 Expanded Capabilities (The Three Pillars) - The Vision

We are expanding the platform to include:

1.  **Predictive Governance:** Shifting from reactive state checking to proactively warning of _potential_ future violations before an agent or user commits a change.
2.  **Provenance/Trust Scoring:** Enhancing compliance evidence by tracking and hashing the trustworthiness score of the source data itself (Data Lineage).
3.  **Policy Mapping:** Creating a centralized, adaptable mapping layer that translates changes in one regulation into required updates across dozens of internal services—allowing the system to adapt to new laws without rewriting core business logic.

## Implementation Checklist (Actionable Tasks - Priority Order)

### Phase 1: Infrastructure Setup & Foundation (Highest Priority)

- [ ] **Database Schema:** Execute the schema migration from `database/schema_migrations/001_create_state_machine.sql` against Supabase. This must be completed first.
- [ ] **Service Stubbing:** Update `docker-compose.yml` to properly include and link the `compliance_validator` and `evidence_store`.

### Phase 2: Core Logic Implementation (Critical Path)

- [ ] **Trust Scoring Service:** Implement service that ingests source metadata and assigns a quantifiable Trust Score, returning it as part of the evidence proof package.

* What it is: Currently, we hash the proof of compliance. We can extend this to track the Trustworthiness Score of the Input Data itself. This addresses the concept of data lineage and source reliability.
* How it uses our foundation:
  - We update the compliance_evidence_hash in the SSOT (ADR-001). Instead of just hashing the policy document, we hash a metadata package that includes: Source System ID, Last Updated Date, and Trust Score.
  - The Evidence Store Service becomes responsible not only for storage but also for running DataQualityChecks on ingestion.
* Functionality Unlocked: If an entity's state is derived from data with a low Source Trust Score (e.g., the input came from a deprecated legacy system), the CSMM can automatically assign a lower "Trust Tier" to the resulting state, flagging it for mandatory human review regardless of compliance passing.

- [ ] **Policy Mapping Service:** Implement dedicated mapping logic to cross-reference regulations and generate required rule sets dynamically for all services.

* What it is: The current model enforces rules within its own scope (e.g., ComplianceRecord). This opportunity formalizes the mapping between different regulatory frameworks.
* How it uses our foundation:
  - We create a Policy Mapping Service. When a request comes in, it first determines which regulations apply globally (EU_AI_Act, DORA, etc.) and then translates that into local enforcement requirements for the specific entity type.
  - This means we can take a single international regulatory change (e.g., "New GDPR Amendment") and programmatically map its impact across dozens of internal service rules, updating multiple ADRs simultaneously.
* Functionality Unlocked: The system becomes highly adaptable. When a law changes, you update the Policy Mapping Service once, and the entire compliance ecosystem updates automatically without changing core business logic in compliance_engine or compliance_validator.

- **Predictive Layer Integration:** Integrate Predictive Logic into `compliance_validator`. This logic runs simulations on the proposed transition to check for future violations _before_ committing a state change.

* What it is: Moving from Reactive Compliance ("Did this action follow the rules?") to Predictive Compliance ("Based on current state and incoming data, what rule will be violated next?").
* How it uses our foundation:
  - Our CSMM (ADR-001) provides the "current state."
  - The Interaction Log (ADR-006) gives us the historical trajectory of intent.
  - The Validator Service (ADR-004) can be upgraded to run predictive models against the next potential transition, alerting us before the user/agent tries an illegal move.
* Functionality Unlocked: The system could proactively issue a "Governance Warning" during Phase 2 execution: "Warning: Attempting to transition from PENDING to ACTIVE now, while insufficient documentation (required by EU_AI_Art9) is logged in the Interaction Log."

### Phase 3: End-to-End Testing & Validation (Final Acceptance)

- [ ] **E2E Test Harness:** Develop sophisticated test scenarios that simulate external regulatory changes, prove that the Policy Mapping Service updates all dependent services, and confirm that the Predictive layer correctly issues a pre-emptive warning.

## Next Development Focus Area

The immediate, highest-impact task is to write functional code for the `compliance_validator` service, as it sits at the nexus of all governance rules.
