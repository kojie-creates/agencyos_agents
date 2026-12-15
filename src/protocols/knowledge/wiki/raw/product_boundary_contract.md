# OBEXGATE Product Boundary Contract

**WQ Reference:** WQ-UNI-235
**Status:** Canonical design record
**Date:** 2026-04-17
**Owner:** Architect

---

## Governing Rule

> OBEXGATE's product boundary is the enforcement runtime. OBEXGATE provides the runtime, the governance contract, the immutable event log, the enforcement trigger, and the output artifact. Everything else — the UI, identity provider, SLA, signing authority, escalation chain, and org-binding — is owned by the customer.

---

## Purpose

This document declares the product boundary for OBEXGATE. It makes explicit what OBEXGATE provides and what the customer owns, for each external surface. The purpose is to prevent scope drift and to provide a clear reference for what is and is not OBEXGATE's responsibility.

---

## External Surface Inventory

### 3.1 OBEXGATE Enforcement Runtime

**Surface:** The OBEXGATE enforcement runtime (`runtime/compliance/invariant/`)

| OBEXGATE Provides | Customer Owns |
|---|---|
| `EnforcementGate.evaluate()` — the deterministic decision engine | How the customer invokes the runtime (API call frequency, batch vs. real-time) |
| UCL criticality registry — the control definitions | The customer's UCL rule content (authored by customer) |
| `ImmutableEventLog` — the append-only event log | The customer's event log retention policy |
| `EnforcementDecision` — the deterministic output | What the customer does with the decision (OBEXGATE does not enforce downstream) |
| `ControlViolationRecord` — the violation record | The customer's remediation workflow |

---

### 3.2 Claims Token / Identity (Shared)

**Surface:** The subscriber identity and tier system

| OBEXGATE Provides | Customer Owns |
|---|---|
| `ClaimsToken` schema (WQ-UNI-217) — the tier contract | The identity provider (IdP) that issues tokens |
| `SubscriptionLevel` enum — tier classification | The token issuance process and policy |
| Tier enforcement gate — admission pipeline enforcement | Which tier a subscriber is assigned (business decision) |
| `FeatureFlag` enum — feature entitlement | The add-on features to offer at each tier (business decision) |
| `ClaimsToken` validation — signature verification | The JWKS endpoint and key rotation schedule |

**Boundary note:** OBEXGATE validates the token; the customer issues it. OBEXGATE does not manage subscriber identity — it only enforces tier.

---

### 3.3 Governance Plane Authorization (OBEXGATE owns)

**Surface:** The governance plane RBAC (WQ-UNI-192)

| OBEXGATE Provides | Customer Owns |
|---|---|
| `governance_plane_authorization_gate()` — RBAC enforcement | Who holds the Architect role in the customer's organization |
| Authorization matrix for registry mutations | The customer's internal role assignment process |
| Separation of duties (SoD) rules | Whether the customer adopts the OBEXGATE SoD model or defines their own |
| Exception registry — exception registration workflow | Who can register exceptions in the customer's organization |

**Boundary note:** OBEXGATE enforces the governance plane RBAC for its own registries. The customer's governance plane is the customer's own concern.

---

### 3.4 Alert Delivery Transport (Customer owns)

**Surface:** Alert delivery to human operators (WQ-UNI-201)

| OBEXGATE Provides | Customer Owns |
|---|---|
| `alert_dispatched` event — the trigger to ImmutableEventLog | The alert delivery transport (email, Slack, PagerDuty, etc.) |
| `AlertType` enum — alert classification | The alert routing rules (who receives which alerts) |
| The alert delivery contract (WQ-UNI-201) | The alert content template and escalation chain |
| Alert endpoint registration API | The alert endpoint availability and SLA |

**Boundary note:** OBEXGATE emits the governance action; the customer chooses how to deliver alerts to humans.

---

### 3.5 Compliance Evidence / Audit Export (Shared)

**Surface:** Audit evidence for compliance reporting

| OBEXGATE Provides | Customer Owns |
|---|---|
| `ImmutableEventLog` — the cryptographically signed event log | The audit export retrieval process |
| `audit_integrity()` — hash chain verification | Choosing which events to include in an audit package |
| `audit_completeness()` — WAL and sequence gap detection | Formatting the evidence package for a specific auditor |
| `ControlViolationRecord` — governance violation records | Which auditor to submit evidence to |
| `PRISMDecisionPackage` — compliance evaluation report | Interpreting the evidence for the auditor |

---

### 3.6 EU AI Act Compliance Engine (OBEXGATE owns)

**Surface:** EU AI Act compliance controls (WQ-UNI-175)

| OBEXGATE Provides | Customer Owns |
|---|---|
| ART9/10/11/14/15 engines — violation detection | The customer's high-risk AI system classification |
| `ControlViolationRecord` emission for Art. 9/10/11/13/14/15 | Which of the customer's AI systems are high-risk under EU AI Act |
| Transparency and technical documentation outputs | The customer's Article 10 data quality documentation |
| Human oversight mechanisms (WQ-UNI-208) | The customer's human oversight procedures |

**Boundary note:** OBEXGATE provides the enforcement engine. The customer determines which of their AI systems are high-risk and bears the Article 9 data governance obligations.

---

### 3.7 User Interface (Customer owns)

**Surface:** The subscriber-facing UI

| OBEXGATE Provides | Customer Owns |
|---|---|
| Enforcement runtime — the underlying engine | All UI components, pages, and flows |
| `ImmutableEventLog` — event data for display | UI design, copy, accessibility (WCAG 2.2 AA per WQ-UNI-230) |
| `EnforcementDecision` — decision data for display | Data visualization and dashboards |
| The enforcement trigger API | Integration with the customer's identity provider |
| The `ClaimsToken` validation API | The customer's authentication flow |

---

### 3.8 Onboarding and Content (Shared)

**Surface:** Onboarding content tracks (WQ-UNI-234)

| OBEXGATE Provides | Customer Owns |
|---|---|
| Onboarding routing logic — tier-based track selection | SMB track content (plain language) |
| Enterprise track content structure | Enterprise track content authorship |
| Documentation of OBEXGATE's enforcement model | Customizing onboarding for the customer's use case |

---

### 3.9 Escalation and Exception Clustering (OBEXGATE owns)

**Surface:** The escalation contract (WQ-UNI-186)

| OBEXGATE Provides | Customer Owns |
|---|---|
| `ClusteringDetector` — pattern detection | The human authority who reviews clustering recommendations |
| `TierReevaluationEngine` — recommendation generation | The decision to approve or reject a tier change |
| `TierReevaluationRecommendation` — the advisory output | The organizational approval process for tier changes |
| `ImmutableEventLog` event emission | What to do with a tier change approval (Organizational implementation) |

---

### 3.10 Product Architecture Names (OBEXGATE owns)

**Surface:** The OBEXGATE, Niti Logic, PRISM, and EVF system names

| OBEXGATE Provides | Customer Owns |
|---|---|
| OBEXGATE — the enforcement runtime | Using the OBEXGATE name in customer-facing materials (requires agreement) |
| Niti Logic — company/brand/compliance output | Marketing and branding decisions |
| PRISM — decision trace/explanation engine | What name appears in customer-facing contexts |
| EVF — execution verification framework | Attribution requirements for EVF paper citation |

See WQ-UNI-236 for the full product architecture declaration.

---

## Boundary Principles

### OBEXGATE Never Owns

These are explicitly outside OBEXGATE's scope:
- The subscriber's UI (any web, mobile, or desktop interface)
- The subscriber's identity provider (token issuance, SSO, SCIM)
- The subscriber's SLA (uptime commitments, support response times)
- The subscriber's signing authority (who signs compliance attestations)
- The subscriber's escalation chain (who escalates, when, how)
- The subscriber's org-binding (which users belong to which subscriber account)
- The subscriber's remediation workflow (what happens after a violation)

### Customer Never Owns

These are explicitly outside the customer's scope:
- The enforcement gate decision tree
- The UCL criticality registry tier assignments
- The `ImmutableEventLog` append-only invariant
- The cryptographic tamper-evidence mechanism (WQ-UNI-191)
- The RBAC authorization matrix for OBEXGATE registries
- The enforcement decision determinism guarantees

### Shared Boundaries

These are shared with clear responsibility splits:
- **Identity/ClaimsToken:** Customer issues, OBEXGATE validates
- **Alert Delivery:** OBEXGATE emits, customer delivers
- **EU AI Act Compliance:** OBEXGATE provides engine, customer provides AI system classification
- **Compliance Evidence:** OBEXGATE provides evidence, customer formats for auditor

---

## Cross-References

### System Design Invariants

| Invariant | Applied Here |
|---|---|
| Invariant 1: Null Is a Construction Failure | Every surface must have an explicit owner — no "unknown" ownership |
| Invariant 5: No Parallel Resolution Logic | Tier resolution is via ClaimsToken only — no separate tier lookup by onboarding |

### Related WQ Items

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-217 | ClaimsToken — boundary between customer IdP and OBEXGATE |
| WQ-UNI-192 | Governance plane RBAC — OBEXGATE-owned boundary |
| WQ-UNI-201 | Alert delivery transport — customer-owned boundary |
| WQ-UNI-186 | Escalation contract — shared boundary |
| WQ-UNI-230 | Accessibility statement — UI is customer-owned |
| WQ-UNI-234 | Onboarding content — shared boundary |
| WQ-UNI-236 | Product architecture names — OBEXGATE owns the naming contract |

---

## Authority

This document is the canonical product boundary contract for OBEXGATE. It defines what OBEXGATE provides and what the customer owns, for each external surface.

- **Architect** owns this document and the boundary definitions.
- **Product Steward** uses this document to scope new features.
- **Engineering** uses this document to determine scope for customer integrations.

No changes to this document may be made without a new WQ item.