---
name: ADR-35
title:  Human Approval Gate
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-035: HumanApprovalGate (Step 2 of ADR-020 Token Engine)
Status: Accepted

## Problem Statement

The Single-Use Token Engine defined in ADR-020 (`adr-020_Tokenization_Engine_SingleUse_Implementation.md`) automates authorization: tokens are created, validated, and consumed without human intervention. ADR-020's gap analysis marks Human Approval Gates as PARTIAL — VERITAS OS provides "Explicit approval gate per action," while the current platform relies on the exception authority chain (4-role workflow). ADR-020's implementation checklist has an unchecked item, "Step 2: Human Approval Gate Service," and its Next Actions list "Step 2 Implementation - Human Approval Gate Service for privileged operations."

Without this gate, privileged operations can execute with automated authorization alone. Automated actions require human oversight for high-risk decisions: there is currently no explicit human approval step blocking privileged operations before execution.

## Decision

Implement a HumanApprovalGate service that requires explicit human approval before privileged actions execute, integrated with the Single-Use Token Engine from ADR-020 (ADR-020 Step 2).

The gate sits between token creation and consumption: privileged operations must receive a recorded human approval before the action's authorization token can be consumed. Approval decisions align with the WHY ledger defined in ADR-020 (`authority_decisions`), whose schema records `approving_entity_type` including `'user'` — a human approver can be recorded as the approving entity for a decision.

## Status

Accepted — approved decision.

## Consequences

**Positive:**
- Safety: high-risk privileged actions cannot execute without explicit human review, closing the PARTIAL gap in the ADR-020 gap analysis.
- Auditability: human approvals are recorded as approving entities in the WHY ledger (`authority_decisions`), producing an auditable record of who authorized each privileged action.

**Negative:**
- Added latency: privileged actions must wait for human approval before execution, slowing automated flows.
- Human dependency: throughput is bounded by approver availability; automated operations cannot proceed unattended for privileged paths.