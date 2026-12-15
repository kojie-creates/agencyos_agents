# OBEXGATE Product Architecture Declaration

**WQ Reference:** WQ-UNI-236
**Status:** Canonical design record
**Date:** 2026-04-17
**Owner:** Architect

---

## Governing Rule

> OBEXGATE, Niti Logic, PRISM, and EVF are four distinct systems with distinct purposes. OBEXGATE is the runtime enforcement engine. Niti Logic is the company, brand, and compliance output layer. PRISM is the decision trace and explanation engine. EVF is the execution verification framework. Each name has specific contexts where it appears and contexts where it does not appear.

---

## System Definitions

### 2.1 OBEXGATE

**Full name:** OBEXGATE
**Type:** Runtime enforcement engine
**Purpose:** Evaluates governance decisions, enforces UCL controls, maintains the ImmutableEventLog, enforces tier, and produces EnforcementDecision records.
**Customer-facing?** YES — OBEXGATE is the product name.

**Name appears in:**
- Product UI (as the service name)
- Marketing materials
- Sales contracts ("OBEXGATE runtime" or "OBEXGATE enforcement engine")
- API documentation (OBEXGATE API reference)
- Support communications

**Name does NOT appear in:**
- Audit reports (audit reports use "the runtime" or cite specific WQ items)

**Relationship to others:**
- OBEXGATE consumes PRISMDecisionPackage from PRISM for compliance reporting.
- OBEXGATE is the runtime that EVF verifies.
- OBEXGATE does not depend on Niti Logic for its core function.

---

### 2.2 Niti Logic

**Full name:** Niti Logic
**Type:** Company name, brand, and compliance output layer
**Purpose:** The legal company name and brand for commercial outputs. Compliance reports and certificates issued under the Niti Logic brand. Marketing materials and legal agreements are under the Niti Logic name.
**Customer-facing?** YES — as the company/brand name.

**Name appears in:**
- Legal agreements (contracts, DPAs, SLAs)
- Compliance certificates issued to customers
- Marketing materials and landing page
- Invoices and billing (if billing is a separate entity)
- Privacy policy and terms of service

**Name does NOT appear in:**
- Runtime enforcement decisions (those are OBEXGATE)
- Technical API documentation (that is OBEXGATE)
- Engineering internal documentation

**Relationship to others:**
- Niti Logic is the company that owns OBEXGATE, PRISM, and EVF.
- Niti Logic provides commercial agreements and compliance certificates.
- Niti Logic is the counterparty in customer contracts.

---

### 2.3 PRISM

**Full name:** PRISM (PRISM Decision Evaluation System)
**Type:** Decision trace and explanation engine
**Purpose:** Evaluates evidence submissions from EVF Intake across five governance domains, detects evidence gaps relative to regulatory criteria, prioritizes remediation actions, packages the decision record, and renders it as a PDF report.
**Customer-facing?** PARTIAL — PRISM appears in some customer-facing contexts.

**Name appears in:**
- Compliance reports (as the evaluation engine that produced the report)
- Audit evidence packages (PRISM report section titles)
- Technical documentation for compliance engineers
- EU AI Act documentation (PRISM as the evaluation engine)

**Name does NOT appear in:**
- Marketing materials (customers do not buy "PRISM" — they buy OBEXGATE)
- Sales contracts
- Support communications (customers contact Niti Logic support, not PRISM support)
- Product UI as a named product

**Relationship to others:**
- PRISM is a pure consumer of EVF outputs — it does not collect evidence.
- PRISM produces PRISMDecisionPackage which is consumed by OBEXGATE for compliance reporting.
- PRISM is part of the OBEXGATE compliance infrastructure but is not the primary product name.

---

### 2.4 EVF

**Full name:** EVF (Execution Verification Framework)
**Type:** Execution verification framework
**Purpose:** A framework for verifying the correctness and completeness of governance decision execution. EVF defines the schema for evidence intake and the verification criteria used by PRISM.
**Customer-facing?** NO — EVF is an internal framework.

**Name appears in:**
- Engineering internal documentation
- Academic publications (EVF paper — see WQ-UNI-238b)
- Technical architecture documentation
- WQ item references (EVF as a subsystem)

**Name does NOT appear in:**
- Marketing materials
- Sales contracts
- Customer-facing compliance reports (customers see "OBEXGATE verification" or "compliance evaluation")
- Product UI
- Audit reports

**Relationship to others:**
- EVF provides the intake schema consumed by PRISM.
- OBEXGATE is the runtime that EVF verifies.
- EVF is the conceptual foundation for OBEXGATE's verification model.
- See WQ-UNI-238b for the IP lineage from EVF paper to runtime implementation.

---

## Name Usage Matrix

| Context | OBEXGATE | Niti Logic | PRISM | EVF |
|---|---|---|---|---|
| Marketing / Landing page | YES | YES | NO | NO |
| Sales contracts | YES | YES | NO | NO |
| Product UI | YES | NO | NO | NO |
| Technical API docs | YES | NO | NO | NO |
| Compliance certificates | NO | YES | NO | NO |
| Compliance reports (PDF) | YES | YES | YES | NO |
| Audit evidence packages | YES | NO | YES | NO |
| Engineering docs | YES | NO | YES | YES |
| WQ items | YES | NO | YES | YES |
| Academic publications | YES | YES | YES | YES |
| Legal agreements | NO | YES | NO | NO |
| Support communications | YES (runtime) / Niti Logic (contracts) | YES | NO | NO |

---

## System Relationship Diagram

```
                    +------------------+
                    |   Customer UI   |
                    | (customer-owned)|
                    +--------+--------+
                             |
                             v
            +----------------+----------------+
            |                                 |
            v                                 v
   +-----------------+              +------------------+
   | OBEXGATE       |              | Identity Provider|
   | Enforcement    |<-------------| (customer-owned) |
   | Runtime        |              +------------------+
   +-------+----+----+
           |    |
           v    v
   +-------+    +--------+
   |PRISM  |    | EVF     |
   |Decision|    |Execution|
   |Eval.   |    |Verif.   |
   +---+---+    +----+-----+
       |            |
       v            v
   PRISMDecision  EVFSubmission
   Package        (intake schema)
```

**Key points:**
- OBEXGATE is the runtime that sits between the customer UI and the identity provider.
- PRISM and EVF are subsystems of the compliance infrastructure.
- EVF provides the schema; PRISM consumes it and produces reports.
- OBEXGATE consumes PRISMDecisionPackage for compliance reporting.

---

## Brand Usage Rules

### OBEXGATE Brand Rules

- OBEXGATE is always capitalised as "OBEXGATE" — not "Obexgate," "obexgate," or "OBEXgate."
- OBEXGATE is the runtime — it is not a person, company, or team.
- In customer-facing docs: "OBEXGATE" appears as "OBEXGATE enforcement engine" or "OBEXGATE runtime."
- In engineering docs: "OBEXGATE" appears as "OBEXGATE" or "the OBEXGATE runtime."

### Niti Logic Brand Rules

- Niti Logic is the company name — use exactly as "Niti Logic" (with a space).
- Niti Logic appears in legal contexts (contracts, DPAs, SLAs) and compliance certificates.
- Niti Logic does NOT appear in technical runtime documentation.

### PRISM Brand Rules

- PRISM is always capitalised as "PRISM."
- PRISM appears in compliance reports and audit evidence as the evaluation engine.
- PRISM does NOT appear in sales contracts or marketing materials.
- When citing PRISM in a report, cite as "PRISM Decision Evaluation System."

### EVF Brand Rules

- EVF is always capitalised as "EVF."
- EVF is for internal use and academic citations only.
- EVF does NOT appear in any customer-facing document without explicit Architect approval.

---

## Bind-Time Admissibility Vocabulary

Per WQ-UNI-275, **bind-time admissibility** is the single authoritative external-facing
term for the concept previously referred to internally as: admissibility gate,
enforcement gate, commit boundary gate, and dispatch clearance. Those internal
fragments remain valid in engineering contexts but must not appear in external-facing
documents. External documents use "bind-time admissibility" exclusively.

**Bind-time admissibility** means: OBEXGATE evaluates governance decisions at the
moment of enforcement — bind time — against criteria that are fixed at that moment.
The decision cannot be re-interpreted later. Every governance decision resolves to
exactly one of three buyer-facing outcomes:

| Outcome | Meaning |
|---|---|
| **Allow** | The action meets admissibility criteria; execution proceeds |
| **Escalate** | A named consequence owner must resolve the decision before execution proceeds |
| **Refuse** | The action is blocked; a structured remediation path is recorded |

These three outcomes map to the internal 5-state enforcement machine. External communication
does not expose the 5-state machine directly.

**Four structural differentiators** are the correct depth claims for technical buyers:

1. **Consequence ownership** — every governance decision names the consequence owner at write time; the role is resolved, not inferred
2. **Blocked-with-path** — every refusal includes a structured remediation path; there are no dead ends
3. **Temporal re-evaluation and never-exceptionable tier** — some controls re-evaluate at each enforcement event; the highest tier cannot be overridden by escalation
4. **CI-enforced audit completeness** — the ImmutableEventLog is verified for completeness in CI, not by post-hoc audit alone

The following terms have precise meanings in OBEXGATE and are authoritative across
product documentation, sales, and customer communication.

### Governance decision

A decision made by OBEXGATE at enforcement time that determines whether an
action is admissible, blocked, or held. Governance decisions are recorded in
the ImmutableEventLog and carry a resolved region, jurisdiction, and
enforcement outcome.

### Consequence owner

The party responsible for the outcome of a governance decision. Every record
emitted by OBEXGATE that has downstream effects must name its consequence
owner (per WQ-UNI-183). The consequence owner is a resolvable role, not an
inferred actor.

### Admissible

A claim, evidence artifact, or action that meets bind-time admissibility
criteria — the criteria the system will evaluate against at enforcement
time. Admissibility is determined at bind time and is not re-evaluated later.

### Binding

Enforceable at decision time and not subject to later reinterpretation. A
binding record is one whose fields cannot be changed retroactively — its
consequence_owner, accountable_role, region, and jurisdiction are fixed at
write time.

---

## Cross-References

### System Design Invariants

| Invariant | Applied Here |
|---|---|
| Invariant 1: Null Is a Construction Failure | Each system must have a defined scope — "unknown" scope is a construction failure |
| Invariant 5: No Parallel Resolution Logic | OBEXGATE is the single runtime; PRISM and EVF are subsystems, not parallel systems |

### Related WQ Items

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-248b | PRISM design — already closed |
| WQ-UNI-121 | EVF unified design — already closed |
| WQ-UNI-238b | IP lineage — documents EVF paper to OBEXGATE implementation |
| WQ-UNI-235 | Product boundary contract — defines what OBEXGATE vs. customer owns |
| WQ-UNI-217 | Tier routing — OBEXGATE owns the enforcement gate |

---

## Authority

This document is the canonical product architecture declaration for OBEXGATE. It defines the four systems, their relationships, and the correct name to use in each context.

- **Architect** owns this document and the naming rules.
- **Product Steward** uses this document for marketing and sales materials.
- **Engineering** uses this document for documentation and customer-facing communications.

No changes to this document may be made without a new WQ item.