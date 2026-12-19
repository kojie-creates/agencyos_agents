---
name: ADR-12
title:  Mandatory Interaction Logging Receipt
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# Architectural Decision Record: 006 - Mandatory Interaction Logging & Governance Receipt

## Status
Accepted

## Context
The previous architectural decisions (ADR-001 through ADR-005) have established a robust system for tracking *state changes* within the core domain model. However, we are observing that many high-level business interactions—especially those involving external actors or human-initiated workflows—require logging of the initial communication intent, which is not solely captured by a state change.

The example flow provided (e.g., `pi.gemma` sends message to `hobo.omni`, yielding a receipt) demonstrates that every interaction must be logged as an atomic "governance event" or "message receipt." This provides the definitive audit trail of *who spoke to whom, why*, independent of whether a state was successfully changed.

## Decision
We mandate the use of the **Governance Receipt Contract**. Every single service component (Logic Service, Validator, Runner) must now be designed to:
1.  **Accept:** An input message/request that is pre-populated with, or generates, this receipt structure.
2.  **Pass Through:** This receipt structure through all internal processing steps.
3.  **Log:** Record the final outcome (success, failure, or state change) *alongside* this structured receipt in a dedicated `interaction_log` table within Supabase.

The mandatory fields are:
1.  **`ticket_id`**: The overarching workflow/case identifier (the main process ID).
2.  **`correlation_id`**: A step-by-step internal transaction tracker for debugging and auditability.
3.  **`from`**: The service or agent that initiated the message payload.
4.  **`to`**: The intended recipient service/component (the target of the action).
5.  **`message_content`**: A summary or transcript of the core information being exchanged (e.g., "Request for compliance review on entity X").

## Impact
1.  **SSOT Extension:** We must add a new table, `interaction_log`, to Supabase that stores these receipts. The `canonical_state_machine` only records *results*, while this log records the *communication intent*.
2.  **Service Entry Points:** All exposed service APIs (the entry points for our services) must now accept and validate these structured receipt payloads as their primary input, forcing compliance with governance from day one.
3.  **Traceability:** This provides a perfect link: A `ticket_id` can lead you to the initial message in the log, which then leads to state transitions recorded in the CSMM, which finally links to the physical proof of compliance hashes.

## Consequences
- **Positive:** Creates an unassailable, complete audit trail from intent $\rightarrow$ action $\rightarrow$ result. This is mandatory for regulated industries.
- **Negative:** Every single service interaction now requires boilerplate code to handle and propagate this structured metadata.

## Final Roadmap Adjustment (ADR-007)
The next phase must include:
*   Creating the `interaction_log` table in Supabase.
*   Updating all service entry points (the Runner, Validator) to enforce receipt validation at input.