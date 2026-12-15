---
name: WQ-UNI-211 structural design
wq_id: WQ-UNI-211
verdict: scope_decided
handoff_to: Product Steward (closure)
---

# WQ-UNI-211 — EU AI Act Article 52 / GPAI Scope Decision

## Architect — Structural Design Output

**Date:** 2026-04-16
**Signal:** `structural_design`
**Status:** `open` -> Architectural authority exercised
**Primary Owner:** Architect
**Depends on:** None
**Coordinate with:** WQ-UNI-189 (canonical capability doc — update scope statement), WQ-UNI-246 (feature lock / pre-launch gates)

---

## 1. Executive Summary

OBEXGATE is a **governance runtime / enforcement engine** — it does not interact with end users as an AI system, does not generate or process synthetic content in user-facing ways, and is not a general-purpose AI (GPAI) model provider.

**Verdict: ALL Art 52 and Art 53–56 provisions are formally OUT OF SCOPE for OBEXGATE.** No implementation work is required. The scope decision must be recorded in WQ-UNI-189 (canonical capability doc) to prevent ambiguous liability claims.

---

## 2. EU AI Act Article 52 — Scope Analysis

**Article 52** requires specific transparency obligations for AI systems that:
- (1) Interact with natural persons (synthetic content labeling)
- (2) Use emotion recognition systems
- (3) Use biometric categorization systems
- (4) Generate synthetic media / deepfakes

### OBEXGATE's Position

OBEXGATE operates **upstream of user interaction** — it is a governance runtime that evaluates, enforces, and logs AI governance decisions made by the customer's AI system. It does not:

- Generate synthetic content presented to users
- Perform emotion recognition or biometric categorization on user inputs
- Produce deepfakes or synthetic media
- Expose an AI-facing interface to natural persons

**Art 52 sub-clause applicability to OBEXGATE:**

| Sub-clause | Topic | OBEXGATE Status | Rationale |
|------------|-------|-----------------|-----------|
| Art 52(1) | Deepfake / synthetic content disclosure | OUT OF SCOPE | OBEXGATE does not generate or expose synthetic content to users |
| Art 52(2) | Emotion recognition disclosure | OUT OF SCOPE | OBEXGATE does not perform emotion recognition |
| Art 52(3) | Biometric categorization disclosure | OUT OF SCOPE | OBEXGATE does not perform biometric categorization |
| Art 52(4) | AI-generated text disclosure | OUT OF SCOPE | OBEXGATE does not generate text presented to users as AI-generated |
| Art 52(5) | Exemption for law enforcement / national security | OUT OF SCOPE | Not applicable to OBEXGATE's position as a B2B governance tool |

### Boundary Statement for WQ-UNI-189

> OBEXGATE is a governance runtime that enforces AI governance policies at the enforcement/evaluation layer. It does not constitute an AI system under the EU AI Act and does not perform any of the user-facing AI operations described in Article 52 (synthetic content generation, emotion recognition, biometric categorization, or deepfake production). Customers who deploy OBEXGATE remain responsible for compliance with Article 52 with respect to their own AI systems.

---

## 3. EU AI Act Articles 53–56 — GPAI Scope Analysis

**Articles 53–56** impose obligations on **providers of general-purpose AI models** (GPAI), including:
- Technical documentation requirements (Art 53)
- Transparency obligations for GPAI model providers (Art 53)
- EU AI Office registration (Art 53)
- Copyright and IP compliance (Art 53)
- Systemic risk assessment (Art 54)
- Incident reporting (Art 55)
- Cybersecurity measures (Art 56)

### OBEXGATE's Position

OBEXGATE is **not a GPAI model provider**:
- OBEXGATE does not train, fine-tune, or provide access to any AI model
- OBEXGATE does not expose model weights or inference endpoints
- OBEXGATE's function is policy enforcement, not model operation

| Article | Obligation | OBEXGATE Status | Rationale |
|---------|-----------|-----------------|-----------|
| Art 53 | GPAI provider obligations | OUT OF SCOPE | OBEXGATE is not a GPAI provider |
| Art 54 | Additional GPAI obligations (systemic risk) | OUT OF SCOPE | Not a GPAI provider |
| Art 55 | GPAI incident reporting | OUT OF SCOPE | Not a GPAI provider |
| Art 56 | GPAI transparency and cybersecurity | OUT OF SCOPE | Not a GPAI provider |

### Boundary Statement for WQ-UNI-189

> OBEXGATE is not a general-purpose AI (GPAI) model provider under the EU AI Act. Articles 53–56 impose obligations on GPAI model providers; these obligations do not apply to OBEXGATE.

---

## 4. WQ-UNI-189 Update Required

The canonical capability doc (WQ-UNI-189) must be updated to include an explicit EU AI Act scope section:

```
## EU AI Act Scope Statement

**Article 52 (Transparency for AI systems interacting with users):** OUT OF SCOPE
- Rationale: OBEXGATE is a governance runtime; it does not generate synthetic content, perform emotion recognition, perform biometric categorization, or expose AI-facing interfaces to natural persons.

**Articles 53–56 (GPAI provider obligations):** OUT OF SCOPE
- Rationale: OBEXGATE is not a GPAI model provider and does not train, fine-tune, or provide access to any AI model.

**Articles 9–29 (High-risk AI system obligations):** IN SCOPE for customers who deploy OBEXGATE as part of a high-risk AI system's governance infrastructure
- OBEXGATE provides governance enforcement surfaces (audit logs, incident reporting, exception handling) that support customer compliance with Art 9–29.
- OBEXGATE does not replace customer obligations as the "provider" under the EU AI Act.
```

---

## 5. External-Facing Claims Guidance

To prevent ambiguous liability claims:
- OBEXGATE's EU AI Act marketing claims must NOT reference Art 52 or GPAI obligations as surfaces OBEXGATE fulfills
- OBEXGATE may claim support for Art 9–29 governance infrastructure but must clarify the customer-as-provider relationship
- All external claims must be reviewed against this scope decision before publication

---

## 6. Conclusion

**WQ-UNI-211 is closed with scope decided.** No implementation artifacts are required. The scope decision is documented above and should be propagated to WQ-UNI-189 (canonical capability doc).

This ticket satisfies the admissibility basis: "Without an explicit scope decision, claims of 'EU AI Act coverage' are ambiguous." The scope is now explicit and recorded.
