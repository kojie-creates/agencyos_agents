# OBEXGATE Commercial Infrastructure Specification

**WQ Reference:** WQ-UNI-246
**Status:** Canonical design record
**Date:** 2026-04-17
**Owner:** Architect

---

## Governing Rule

> OBEXGATE's commercial infrastructure is the set of systems that enable paid operation: billing and tier enforcement, usage metering and billing, SOC 2 Type II evidence, the accessibility statement, and the production deployment topology. All five components must be in place before public commercial claims are made. Pre-launch gates WQ-UNI-190/191/192/184/189 are the compliance prerequisite for all five components.

---

## Pre-Launch Gate Status (as of 2026-04-17)

All pre-launch gates are closed:

| Gate | WQ-UNI | Status |
|---|---|---|
| Adversarial input boundary | WQ-UNI-190 | CLOSED |
| Cryptographic tamper-evidence | WQ-UNI-191 | CLOSED |
| Authorization on governance plane | WQ-UNI-192 | CLOSED |
| Tier-1 exception rejection | WQ-UNI-184 | CLOSED |
| Capability narrative reconciliation | WQ-UNI-189 | CLOSED |

The closure of these gates is a prerequisite for the commercial infrastructure components listed in this document. No component may rely on gates that are not closed.

---

## Component Inventory

### 3.1 Stripe / Billing Tier Logic

**WQ Reference:** WQ-UNI-217 (tier routing already designed and closed)

Stripe/billing tier logic maps subscription levels to Stripe price IDs and entitlement checks. The tier routing from WQ-UNI-217 is the source of truth for what each tier entitles; Stripe is the payment mechanism.

**Interface to tier routing:**
- `SubscriptionLevel` enum values from WQ-UNI-217 map to Stripe Price IDs.
- `FeatureFlag` values from WQ-UNI-217 map to Stripe feature flags or add-on price IDs.
- The `ClaimsToken` (WQ-UNI-217 §3) is the runtime representation of the Stripe-purchased entitlement.

**Required work:**
- Map each `SubscriptionLevel` value to a Stripe Price ID.
- Map each `FeatureFlag` to a Stripe feature flag or add-on.
- Implement Stripe webhook handler that updates the `ClaimsToken` issuer's tier on subscription change events.
- Implement billing tier validation at the admission gate (WQ-UNI-217 §5).

---

### 3.2 Usage Metering Model

**WQ Reference:** WQ-UNI-218 (usage metering — depends on WQ-UNI-217 tier events)

Usage metering is the recording of billable events for metering-based billing. It consumes the following ImmutableEventLog events from WQ-UNI-217:
- `tier_token_issued` — valid token presented (billable session)
- `tier_access_denied` — access denied (metered for capacity planning)

The metering model is not yet designed (WQ-UNI-218 is separate). This document declares that WQ-UNI-218 must:
- Consume events exclusively from the ImmutableEventLog (not direct database queries).
- Produce per-subscriber usage records for billing integration.
- Be compatible with the `SubscriptionLevel` and `FeatureFlag` schema from WQ-UNI-217.

**Required work:**
- WQ-UNI-218 consumption of WQ-UNI-217 events.
- Usage record schema with `subscriber_id`, `event_type`, `quantity`, `period`.
- Integration point with Stripe for metered billing.

---

### 3.3 SOC 2 Type II Scope

**WQ Reference:** WQ-UNI-226 (SOC 2 Type II certification scope)

SOC 2 Type II scope is declared in WQ-UNI-226. That design defines:
- Which Trust Services Criteria (TSC) apply to OBEXGATE.
- What controls map to each criterion.
- What runtime evidence already exists.
- What gaps remain for the audit period.

This spec's role: declare that SOC 2 scope is part of commercial infrastructure and that WQ-UNI-226 is the authoritative scope document.

**Required work:**
- WQ-UNI-226 must be completed before the SOC 2 audit period begins.
- OBEXGATE may not make commercial SOC 2 claims until WQ-UNI-226 is closed.

---

### 3.4 Accessibility Statement

**WQ Reference:** WQ-UNI-230 (accessibility statement — being designed concurrently)

The accessibility statement is the public-facing WCAG 2.2 AA compliance declaration. WQ-UNI-230 defines the structure, placement, and dating protocol.

**Required work:**
- WQ-UNI-230 completion.
- Statement published on product UI and landing page.
- Known limitations from WQ-UNI-233 (colour contrast) incorporated before publication.

---

### 3.5 Deployment Topology

Deployment topology is the production infrastructure configuration: regions, failover, data residency, and SLA tier mapping. This is not yet designed as a separate WQ item (scope TBD — may be part of infrastructure setup).

For this spec, the following must be resolved before commercial launch:

| Decision | Question | Owner |
|---|---|---|
| Primary region | Where is the primary deployment? | Product Steward |
| Failover region | Is there a failover region for Enterprise tier? | Product Steward |
| Data residency commitment | Which regions does OBEXGATE commit to for data residency? | Product Steward + Architect |
| SLA tier | What SLA (uptime, support response) corresponds to each tier? | Product Steward |

---

## Component Dependency Graph

```
Pre-launch Gates (190, 191, 192, 184, 189) — ALL CLOSED
        |
        v
+---+---+---+---+---+
|   |   |   |   |   |
v   v   v   v   v   v
Stripe  Metering  SOC 2  Accessibility  Deployment
 |         |        |        |              |
 |<--------+--------+--------+------------->|
 |         |        |        |              |
 v         v        v        v              v
ClaimsToken (WQ-UNI-217) <-- tier enforcement
        |
        v
 Commercial Claims (Tier, SOC 2, Accessibility, SLA)
```

**Key dependencies:**
- Stripe tier logic depends on WQ-UNI-217 ClaimsToken.
- Usage metering depends on WQ-UNI-217 ImmutableEventLog events.
- SOC 2 evidence depends on ImmutableEventLog (WQ-UNI-191 tamper-evidence closed).
- Accessibility statement depends on WQ-UNI-233 colour contrast results.
- Deployment topology determines data residency for ImmutableEventLog region/jurisdiction binding (WQ-UNI-204).

---

## Commercial Claims Readiness Checklist

Before OBEXGATE makes any public commercial claims (website, sales materials, contractual commitments), the following must be confirmed:

| # | Item | WQ Reference | Status as of 2026-04-17 |
|---|---|---|---|
| 1 | Tier enforcement (claims token + gate) | WQ-UNI-217 | CLOSED |
| 2 | Adversarial input boundary | WQ-UNI-190 | CLOSED |
| 3 | Cryptographic tamper-evidence | WQ-UNI-191 | CLOSED |
| 4 | RBAC on governance plane | WQ-UNI-192 | CLOSED |
| 5 | Tier-1 exception rejection | WQ-UNI-184 | CLOSED |
| 6 | Capability narrative reconciliation | WQ-UNI-189 | CLOSED |
| 7 | Stripe/billing tier mapping | WQ-UNI-246 (this spec) | IN PROGRESS |
| 8 | Usage metering model | WQ-UNI-218 | NOT STARTED |
| 9 | SOC 2 Type II scope | WQ-UNI-226 | IN DESIGN |
| 10 | Accessibility statement | WQ-UNI-230 | IN DESIGN |
| 11 | Deployment topology | WQ-UNI-246 (this spec) | NOT STARTED |

Items 7-11 are what this spec declares as remaining work.

---

## Cross-References

### System Design Invariants

| Invariant | Applied Here |
|---|---|
| Invariant 4: Every Mutation Is Audited | Stripe webhook mutations must emit ImmutableEventLog events; billing tier changes are governed mutations |
| Invariant 5: No Parallel Resolution Logic | Tier is resolved exclusively via ClaimsToken (WQ-UNI-217) — Stripe webhook does not bypass this |

### Related WQ Items

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-217 | Tier routing — already closed; Stripe maps to its enum values |
| WQ-UNI-237 | Feature lock — commercial infrastructure is post-lock work |
| WQ-UNI-226 | SOC 2 Type II scope — component of commercial infrastructure |
| WQ-UNI-230 | Accessibility statement — component of commercial infrastructure |
| WQ-UNI-218 | Usage metering — consumes WQ-UNI-217 events |

---

## Authority

This document is the canonical commercial infrastructure specification for OBEXGATE. It declares what remains to be built and how the components relate.

- **Architect** owns this document and the dependency graph defined herein.
- **Product Steward** owns the Stripe mapping, deployment topology decisions, and SLA tier definitions.
- **Engineering** implements each component according to its sub-WQ item.

No changes to this document may be made without a new WQ item.