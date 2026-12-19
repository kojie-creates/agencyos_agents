---
name: ADR-36
title:  Compliance Data Retention
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-036: ComplianceDataRetention (Data Governance — Pillar 3)
Status: Accepted

## Problem Statement

AgencyOS operates in regulated environments (healthcare, finance, national security) and must satisfy GDPR/CCPA-style data governance requirements. The system accumulates permanent compliance data — evidence receipts in the append-only Evidence Ledger (ADR-006, Evidence Store Interface), proof-of-compliance artifacts on `canonical_state_machine` records (ADR-008, RCE), and interaction logs (ADR-012, Mandatory Interaction Logging Receipt) — with no unified retention policy governing them.

This creates three specific problems:

1. **Regulatory mismatch.** GDPR-style frameworks require defined retention periods and deletion obligations. Without a retention policy, the system cannot demonstrate that its data lifecycle matches the regulations it enforces.
2. **Audit trail preservation vs deletion conflict.** The Evidence Ledger and interaction logs must remain auditable, but retention obligations (deletion schedules) conflict with the need to keep proof chains immutable and traceable for audit. A policy that deletes too aggressively breaks provenance; one that retains forever violates deletion obligations.
3. **No storage tiering.** Compliance data is written into a single append-only ledger with no defined tiers, so storage cost and retention complexity are unmanaged.

The registry (ADR_REGISTRY.md) lists ADR-036 as the missing pillar for "Data Governance (Pillar 3) — TTL/retention policy, GDPR/CCPA compliance lifecycle".

## Decision

Adopt a **ComplianceDataRetention** policy as Pillar 3 of the governance stack. The policy defines, for each class of compliance data (evidence receipts, compliance proofs, interaction logs):

1. **Retention periods** aligned with the applicable regulatory requirements (GDPR/CCPA lifecycle obligations), expressed using Universal Time conventions (ADR-021, UTC/ISO 8601) so retention windows are comparable across systems.
2. **Storage tiers** for the Evidence Ledger and related artifacts, so active audit data is kept accessible while older data is moved to lower-cost tiers.
3. **Deletion schedules** for data past its retention period, executed in a way that preserves the audit trail — the deletion record itself (what was removed, when, and why) is retained, so auditability is not silently broken.

The policy sits alongside the existing governance stack (CSMM, RCE, Evidence Store, Interaction Logging) rather than modifying them: retention rules are applied to the data these services produce.

## Status

Accepted — approved decision. The open items tracked in AGENTS.md note that a TTL change deployment has no record of running, so retention policy enforcement is not yet verified against deployed services.

## Consequences

**Positive:**

- The system can demonstrate GDPR/CCPA-style compliance across its full data lifecycle, closing the retention gap in Pillar 3.
- Auditability is preserved even under deletion schedules: the audit trail records what was retained and deleted, so proof chains remain traceable.
- Storage tiers bound long-term cost and make retention complexity manageable.

**Negative:**

- Retention periods and deletion schedules add configuration and lifecycle complexity across Evidence Store, RCE records, and interaction logs.
- Deletion schedules in tension with immutable evidence chains require careful design to avoid breaking provenance for audits that still need old receipts.
- Long-term storage cost is managed but not eliminated; the policy must be re-reviewed as regulatory requirements change.