# Product Boundary Contract
# WQ-UNI-235 — OBEXGATE provides / customer owns

Authority: context/governance/
Depends on:
  context/governance/consequence_ownership_contract.md (WQ-UNI-176)
  context/governance/system_design_invariants.md (WQ-UNI-179)
  context/governance/surface_registry_enforcement.md (WQ-159)
Date: 2026-04-15

---

## Governing Rule

> **OBEXGATE and the customer occupy opposite sides of every external surface.
> There are no shared zones. Every boundary is one side or the other.**
>
> **Hard lines — OBEXGATE never crosses these:**
> - OBEXGATE never signs on behalf of the customer.
> - OBEXGATE never owns the customer SLA.
> - OBEXGATE never attests customer identity.
>
> Violation of any hard line is a non-conformant implementation.

---

## Purpose

Without a declared product boundary, every ticket that touches an external surface
re-derives where OBEXGATE stops and the customer starts. This produces inconsistent
boundaries across tickets and confuses buyers, auditors, and implementers.

This contract declares the boundary once. All current and future tickets inherit
the boundary by reference rather than re-derivation.

Tickets that re-derive a boundary covered by this contract are non-conformant.

---

## 1. Boundary Matrix

The matrix uses three values per cell:
- **OBEXGATE** — OBEXGATE owns and provides this surface element
- **CUSTOMER** — customer owns and provides this surface element
- **INTERFACE** — a defined API/contract boundary; one side provides, the other consumes

### 1.1 Enforcement Triggers

| Surface Element | Owner | Basis |
|---|---|---|
| Trigger evaluation runtime | OBEXGATE | WQ-UNI-197 |
| Trigger condition definition | CUSTOMER | WQ-UNI-197 |
| Trigger firing logic | OBEXGATE | WQ-UNI-197 |
| SLA obligations triggered by fire | CUSTOMER | WQ-UNI-197 |
| Escalation chain triggered by fire | CUSTOMER | WQ-UNI-197 |
| Trigger audit log | OBEXGATE | WQ-UNI-197 |

### 1.2 Compliance Artifacts

| Surface Element | Owner | Basis |
|---|---|---|
| Artifact production runtime | OBEXGATE | surface_registry_enforcement.md |
| Artifact content (generated) | OBEXGATE | WQ-UNI-197 |
| Artifact content (customer-supplied) | CUSTOMER | WQ-UNI-197 |
| Artifact storage | OBEXGATE | surface_registry_enforcement.md |
| Artifact signing | CUSTOMER | This contract hard line |
| Artifact delivery | OBEXGATE | Artifact lifecycle contract |
| Artifact authenticity verification | OBEXGATE | Boundary reentry contract |

### 1.3 Oversight Surfaces

| Surface Element | Owner | Basis |
|---|---|---|
| Oversight runtime | OBEXGATE | surface_registry_enforcement.md |
| Oversight data collection | OBEXGATE | WQ-UNI-208 |
| Oversight dashboard UI | OBEXGATE | WQ-UNI-208 |
| Oversight policy configuration | CUSTOMER | WQ-UNI-208 |
| Oversight data retention | OBEXGATE | Persistence layer governance |
| Oversight access control | CUSTOMER | WQ-UNI-208 |

### 1.4 Identity Verification

| Surface Element | Owner | Basis |
|---|---|---|
| Identity verification logic | OBEXGATE | WQ-UNI-212 |
| Identity provider integration | INTERFACE | WQ-UNI-212 |
| Identity attestations | CUSTOMER | This contract hard line |
| Org-binding decisions | CUSTOMER | WQ-UNI-212 |
| Identity resolution output | OBEXGATE | WQ-UNI-212 |
| Identity dispute resolution | CUSTOMER | WQ-UNI-212 |

### 1.5 Escalation / SLA

| Surface Element | Owner | Basis |
|---|---|---|
| Escalation routing logic | OBEXGATE | WQ-UNI-197 |
| SLA terms | CUSTOMER | This contract hard line |
| SLA monitoring | OBEXGATE | WQ-UNI-197 |
| SLA breach response | CUSTOMER | WQ-UNI-197 |
| Escalation chain definition | CUSTOMER | WQ-UNI-197 |
| Escalation notification delivery | OBEXGATE | WQ-UNI-197 |

### 1.6 Declarations of Conformity

| Surface Element | Owner | Basis |
|---|---|---|
| Conformity assessment runtime | OBEXGATE | WQ-UNI-209 |
| Conformity criteria definition | CUSTOMER | WQ-UNI-209 |
| Declaration content production | OBEXGATE | WQ-UNI-209 |
| Declaration signing | CUSTOMER | This contract hard line |
| Declaration submission | CUSTOMER | WQ-UNI-209 |
| Declaration audit trail | OBEXGATE | WQ-UNI-209 |

### 1.7 DPO Authority

| Surface Element | Owner | Basis |
|---|---|---|
| Data processing oversight runtime | OBEXGATE | WQ-UNI-215 |
| DPO notification delivery | OBEXGATE | WQ-UNI-215 |
| DPO authority decisions | CUSTOMER | WQ-UNI-215 |
| DPO role definition | CUSTOMER | WQ-UNI-215 |
| DPO audit access | OBEXGATE | WQ-UNI-215 |

### 1.8 On-Call Rotation

| Surface Element | Owner | Basis |
|---|---|---|
| On-call notification delivery | OBEXGATE | This contract |
| On-call rotation schedule | CUSTOMER | This contract |
| On-call responder list | CUSTOMER | This contract |
| On-call escalation routing | OBEXGATE | This contract |
| On-call SLA response obligations | CUSTOMER | This contract |

### 1.9 User Interface

| Surface Element | Owner | Basis |
|---|---|---|
| Compliance dashboard | OBEXGATE | surface_registry_enforcement.md |
| Dashboard user authentication | CUSTOMER | WQ-UNI-208 |
| Dashboard user authorization | CUSTOMER | WQ-UNI-208 |
| Custom branding / white-label | CUSTOMER | This contract |
| UI configuration preferences | CUSTOMER | This contract |
| Compliance report rendering | OBEXGATE | WQ-UNI-208 |
| Report distribution | OBEXGATE | WQ-UNI-208 |

---

## 2. Principles Derived from the Boundary Matrix

### 2.1 OBEXGATE Side

OBEXGATE owns:
- Runtime execution surfaces (trigger evaluation, oversight runtime, artifact production)
- Logic and evaluation (identity verification logic, conformity assessment, escalation routing)
- Data collection and storage (oversight data, audit trails, trigger logs)
- Delivery mechanisms (notification delivery, report rendering, artifact delivery)

### 2.2 Customer Side

The customer owns everything that requires:
- Signing authority (compliance artifacts, declarations of conformity)
- SLA ownership (SLA terms, breach response, escalation chain definition)
- Identity attestations (org-binding decisions, identity disputes)
- DPO decisions (DPO authority, DPO role definition)
- On-call obligations (rotation schedule, responder list, SLA response)
- UI ownership (custom branding, user management, authorization)

### 2.3 Interface Boundary

Where OBEXGATE and customer interact through a defined contract:
- Identity provider integration (INTERFACE — customer configures provider, OBEXGATE consumes assertions)
- Artifact content (customer-supplied data enters OBEXGATE as external input, OBEXGATE produces output)

---

## 3. Surface Registration Alignment

Each surface element in the matrix maps to one or more surface declarations in the
surface registry (per surface_registry_enforcement.md). The owner field in the matrix
determines which side may modify the surface declaration.

Surfaces owned by OBEXGATE: declared by Architect in surface_registry.yaml.
Surfaces owned by CUSTOMER: declared by CUSTOMER (outside OBEXGATE's registry scope).

---

## 4. Future Ticket Inheritance

Every future ticket that touches an external surface listed in section 1 must:
1. Cite this contract in its `depends_on` or `constraints` field
2. Not re-derive a boundary already covered by section 1
3. If the ticket expands the matrix (new surface elements), it must update this contract

Re-derivation is a non-conformant ticket. QA Tester must flag it as such.

---

## 5. Violation Detection

### 5.1 Silent Default or Auto-Fill

If OBEXGATE auto-fills a customer-owned field (signing, SLA terms, identity attestation),
the behavior is a construction failure per system_design_invariants.md Invariant 2
(No Silent Defaults).

### 5.2 Shared Zone Ambiguity

If a boundary cannot be classified as OBEXGATE or CUSTOMER, the ticket must be
returned to Product Steward for resolution before proceeding. Ambiguity is not
a shared zone — it is an unresolved boundary.

### 5.3 Cross-Side Invocation

OBEXGATE may invoke customer-owned surfaces only through defined interface contracts.
Direct mutation of customer-owned state is prohibited.

---

## 6. Relationship to Other Contracts

| Contract | Relationship |
|---|---|
| consequence_ownership_contract.md (WQ-UNI-176) | Consequence owner is always a role on one side of this boundary |
| surface_registry_enforcement.md (WQ-159) | Surface declarations must reflect owner from this matrix |
| boundary_reentry_contract.md (WQ-156) | Applies to artifacts crossing the delivery boundary |
| system_design_invariants.md (WQ-UNI-179) | Hard lines (signing, SLA, identity) are invariants |

---

## 7. Constraints

- OBEXGATE never signs on behalf of the customer.
- OBEXGATE never owns the customer SLA.
- OBEXGATE never attests customer identity.
- No shared zones — every boundary is one side or the other.
- Future tickets cite this contract instead of re-deriving.
- Unresolved boundaries return to Product Steward before proceeding.

---

## 8. Success Criteria

- [x] Boundary matrix: surface x OBEXGATE-provides x customer-owns
- [x] Covers: enforcement triggers, compliance artifacts, oversight surfaces, identity verification, escalation/SLA, declarations of conformity, DPO authority, on-call rotation, UI
- [x] Each boundary cites the ticket(s) that implement it
- [x] Document committed to context/governance/
- [ ] Future tickets reference this contract instead of re-deriving boundaries

Criterion 5 (future ticket inheritance) is verified by QA on future tickets.

---

## Authority

This document is the canonical declaration of the OBEXGATE / customer product
boundary for WQ-UNI-235.

Product Steward owns this contract and resolves any ambiguities.
Architect maintains the boundary matrix as new surfaces are introduced.
Engineering implements to this contract.
QA Tester validates boundary conformance on every ticket touching external surfaces.
Runtime Truth Keeper verifies no cross-boundary violations in delivered code.