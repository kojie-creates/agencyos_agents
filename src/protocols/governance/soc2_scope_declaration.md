# SOC 2 Type I Scope Declaration — OBEXGATE
## WQ-UNI-354

**Authority:** context/governance/
**Depends on:**
  - context/governance/product_boundary_contract.md (WQ-UNI-235)
  - team/handoffs/WQ-UNI-236_architect_design.md (product architecture declaration)
  - context/governance/system_design_invariants.md (WQ-UNI-179)
**Date:** 2026-04-23
**Status:** canonical — do not modify without a new WQ item

---

## Governing Rule

> **OBEXGATE is the system under evaluation for SOC 2 Type I.
> EVF and PRISM are Niti Logic-owned components that plug into OBEXGATE
> as verified inputs. They are explicitly out of scope for this declaration.
> The OBEXGATE SOC 2 boundary ends at every interface to a Niti Logic component.**
>
> Hard lines:
> - EVF and PRISM are never in scope for the OBEXGATE SOC 2 attestation.
> - Niti Logic's internal controls are not asserted or inherited here.
> - The OBEXGATE auditor must not evaluate EVF or PRISM internals.
> - If EVF or PRISM outputs are consumed, OBEXGATE attests to correct consumption,
>   not to EVF/PRISM internal correctness.

---

## 1. System Under Evaluation

**System name:** OBEXGATE Enforcement Runtime
**System owner:** Kojie (Felix Montanez)
**Evaluation type:** SOC 2 Type I
**Evaluation period:** Point-in-time declaration (not a Type II continuous period)

OBEXGATE is the AI governance enforcement runtime. It evaluates governance
decisions, enforces UCL controls, maintains an ImmutableEventLog, and produces
EnforcementDecision records. See WQ-UNI-236 for the full product architecture.

---

## 2. In-Scope Systems

The following OBEXGATE runtime components are within scope for this SOC 2 Type I
declaration.

### 2.1 OBEXGATE Core Runtime

| Component | Module path | Rationale |
|-----------|------------|-----------|
| Enforcement engine | `runtime/compliance/invariant/` | Primary enforcement surface |
| Admissibility layer | `runtime/admissibility/` | Controls what enters the enforcement surface |
| Tier enforcement | `runtime/compliance/invariant/tier_enforcement.py` | Access control per subscription level |
| Shadow mode / graduation | `runtime/compliance/invariant/shadow_mode.py`, `shadow_graduation.py` | Controlled rollout surface |
| Egress layer | `runtime/compliance/invariant/egress/` | Output boundary control |

### 2.2 Audit and Attribution

| Component | Module path | Rationale |
|-----------|------------|-----------|
| Immutable event log | `runtime/state/immutable_event_log.py` | Audit trail integrity |
| Attribution writer | `runtime/attribution/writer.py` | Authorship chain for decisions |
| Authorization log | `runtime/authorization/log.py` | Access decision audit |

### 2.3 Compliance Subsystems

| Component | Module path | Rationale |
|-----------|------------|-----------|
| HIPAA disclosure accounting | `runtime/compliance/hipaa_disclosure_accounting.py` | PHI boundary control |
| HIPAA NPP | `runtime/compliance/hipaa_npp.py` | Notice obligation fulfillment |
| HIPAA security rule | `runtime/compliance/hipaa_security_rule.py` | Security controls mapping |
| Privacy governance engine | `runtime/compliance/privacy_governance/engine.py` | Cross-regulation privacy enforcement |
| Secure disposal engine | `runtime/compliance/secure_disposal/engine.py` | Data lifecycle control |
| Audit markers | `runtime/compliance/audit_markers.py` | Audit evidence attachment |
| Control alert | `runtime/compliance/control_alert.py` | Control failure notification |
| Availability engine | `runtime/compliance/availability/engine.py` | Availability TSC evidence |

### 2.4 Usage Metering

| Component | Module path | Rationale |
|-----------|------------|-----------|
| Metering service | `runtime/metering/metering_service.py` | Billing surface export; tenant isolation |
| Metering models | `runtime/metering/metering_models.py` | Data model for metered events |

### 2.5 SOC 2 Mapping Layer

| Component | Module path | Rationale |
|-----------|------------|-----------|
| SOC 2 TSC mapper | `runtime/compliance/invariant/soc2_tsc_mapper.py` | Programmatic TSC criterion mapping |
| UCL criticality registry | `runtime/compliance/invariant/ucl_criticality_registry.py` | Control inventory basis |

---

## 3. Out-of-Scope Systems

The following are explicitly excluded from this SOC 2 attestation.

### 3.1 Niti Logic Components (EVF and PRISM)

| Component | Reason for exclusion |
|-----------|---------------------|
| EVF (Execution Verification Framework) | Owned by Niti Logic; separate IP boundary per WQ-UNI-236 and WQ-UNI-238b |
| PRISM (Decision Evaluation System) | Owned by Niti Logic; separate IP boundary per WQ-UNI-236 |
| Niti Logic internal controls | Niti Logic's own SOC 2 scope; not OBEXGATE's to assert |
| EVF diagnostic summary generation | Internal to EVF; OBEXGATE consumes output only |
| PRISM decision package rendering | Internal to PRISM; OBEXGATE consumes output only |

The OBEXGATE boundary with EVF and PRISM is an interface boundary, not a shared
system. OBEXGATE attests to correct consumption of these interfaces; it does not
attest to the correctness of EVF or PRISM internals. Per the product architecture
declaration (WQ-UNI-236), EVF is internal/academic and PRISM is a peer subsystem
— neither is part of the OBEXGATE product and neither is covered by this scope.

### 3.2 Customer-Owned Components

Per the product boundary contract (WQ-UNI-235):

| Component | Reason for exclusion |
|-----------|---------------------|
| Customer identity provider | Customer-owned interface per WQ-UNI-235 §1.4 |
| Customer SLA obligations | Customer-owned per WQ-UNI-235 §1.5 |
| Customer on-call rotation | Customer-owned per WQ-UNI-235 §1.8 |
| Customer branding / UI | Customer-owned per WQ-UNI-235 §1.9 |
| Customer DPO decisions | Customer-owned per WQ-UNI-235 §1.7 |
| Customer artifact signing | Customer-owned per WQ-UNI-235 §1.2 |

### 3.3 Infrastructure (deferred)

| Component | Reason for exclusion |
|-----------|---------------------|
| Cloud hosting provider controls | Inherited controls; covered by provider's own attestation |
| Stripe billing infrastructure | Stripe holds its own SOC 2 attestation |
| Network perimeter controls | Deployment-topology-specific; declared in deployment design, not this scope |

---

## 4. TSC Criteria Addressed

This declaration covers three Trust Services Criteria categories directly
evidenced by in-scope OBEXGATE components.

### 4.1 CC6 — Logical and Physical Access Controls

| Sub-criterion | OBEXGATE evidence |
|---------------|-------------------|
| CC6.1 — Logical access security software, infrastructure, and architectures | `tier_enforcement.py` — SubscriptionLevel gates all feature access |
| CC6.2 — New internal and external users | Admissibility layer (`runtime/admissibility/`) controls all new ingress |
| CC6.3 — Internal user access removed upon termination | Secure disposal engine (`runtime/compliance/secure_disposal/`) |
| CC6.6 — Logical access security measures against threats from outside | Egress layer (`runtime/compliance/invariant/egress/`) bounds outbound surface |
| CC6.7 — Transmission and movement of information | Immutable event log enforces append-only, tamper-evident record |
| CC6.8 — Unauthorized or malicious software | Admissibility invariants reject malformed or unauthorized inputs |

OBEXGATE does NOT attest CC6 coverage for customer-owned identity providers.
Customer attests their side per WQ-UNI-235 §1.4.

### 4.2 CC7 — System Operations

| Sub-criterion | OBEXGATE evidence |
|---------------|-------------------|
| CC7.1 — Detection and monitoring of new vulnerabilities | Control alert system (`runtime/compliance/control_alert.py`) |
| CC7.2 — Monitoring of system performance | Availability engine (`runtime/compliance/availability/engine.py`) |
| CC7.3 — Evaluation of security events | Audit markers + authorization log surface security events |
| CC7.4 — Response to security incidents | Control alert + escalation routing (WQ-UNI-197 trigger surface) |
| CC7.5 — Disclosure of privacy breaches | HIPAA disclosure accounting; privacy governance engine |

### 4.3 CC9 — Risk Mitigation

| Sub-criterion | OBEXGATE evidence |
|---------------|-------------------|
| CC9.1 — Risk mitigation activities | Shadow mode / shadow graduation — controlled rollout reduces blast radius |
| CC9.2 — Vendor risk assessment | Niti Logic interface boundary declared here; OBEXGATE does not inherit EVF/PRISM risk unassessed |

---

## 5. Niti Logic Interface Boundary

This section states the precise interface boundary between OBEXGATE and
Niti Logic (EVF + PRISM) for audit purposes.

### 5.1 What OBEXGATE receives from Niti Logic

| Input | Source | How consumed |
|-------|--------|--------------|
| EVF diagnostic summary | EVF intake schema | Read-only; OBEXGATE validates schema conformance, does not re-execute |
| PRISM decision package | PRISM evaluation output | Read-only; OBEXGATE routes for compliance reporting |
| Recommended tier (from EVF) | `evf_diagnostic_summary.recommended_tier` | TierMapper reads this field; OBEXGATE does not re-derive tier logic from EVF internals |

### 5.2 What OBEXGATE does NOT receive or inherit from Niti Logic

- EVF internal control logic
- PRISM internal scoring logic
- Niti Logic SOC 2 controls
- Any attestation from Niti Logic's infrastructure

### 5.3 Auditor Instruction

An auditor scoping the OBEXGATE SOC 2 Type I must:
1. Treat EVF and PRISM as external vendor inputs — test OBEXGATE's handling of these inputs, not the inputs' internal logic.
2. Request Niti Logic's own SOC 2 attestation separately if EVF/PRISM coverage is required.
3. Confirm that OBEXGATE's boundary ends at the interface described in §5.1.

---

## 6. Evidence Location Map

| TSC criterion | Evidence artifact | Location |
|---------------|------------------|----------|
| CC6.1 | Tier enforcement implementation | `runtime/compliance/invariant/tier_enforcement.py` |
| CC6.1 | Tier enforcement tests | `runtime/compliance/invariant/tests/test_wq_uni_217_tier_enforcement.py` |
| CC6.2 | Admissibility test suite | `runtime/admissibility/test_admissibility_coverage.py` |
| CC6.3 | Secure disposal engine | `runtime/compliance/secure_disposal/engine.py` |
| CC6.6 | Egress layer | `runtime/compliance/invariant/egress/egress_layer.py` |
| CC6.7 | Immutable event log | `runtime/state/immutable_event_log.py` |
| CC7.1 | Control alert | `runtime/compliance/control_alert.py` |
| CC7.2 | Availability engine | `runtime/compliance/availability/engine.py` |
| CC7.3 | Authorization log | `runtime/authorization/log.py` |
| CC7.5 | HIPAA disclosure accounting | `runtime/compliance/hipaa_disclosure_accounting.py` |
| CC7.5 | Privacy governance engine | `runtime/compliance/privacy_governance/engine.py` |
| CC9.1 | Shadow mode + graduation | `runtime/compliance/invariant/shadow_mode.py`, `shadow_graduation.py` |
| CC9.2 | This document + WQ-UNI-236 | `context/governance/soc2_scope_declaration.md` |

---

## 7. Constraints for Future Work

- Any new runtime component that handles tenant data or access decisions must be
  added to the in-scope table in §2 before the next SOC 2 assessment.
- Any change to the Niti Logic interface (§5.1) requires updating this document
  via a new WQ item before the interface is deployed to production.
- This document does not assert that OBEXGATE is fully SOC 2 compliant — it
  declares the scope boundary for the Type I evaluation. A Type I evaluation
  requires an independent auditor's point-in-time assertion over this scope.

---

## 8. Authority

- **Architect** owns this document and the scope boundary.
- **Product Steward** uses this document for customer and auditor-facing communications.
- **Engineering** references this document to confirm which runtime components
  fall under SOC 2 controls obligations.
- **QA Tester** verifies that tests exist for each evidence artifact in §6.
- Changes to this document require a new WQ item — do not amend in place.
