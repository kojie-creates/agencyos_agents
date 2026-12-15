# OBEXGATE — Regulatory Coverage Map
**Prepared for:** Niti Logic LLC (Amelie Kingsbury Barry)  
**Date:** 29 April 2026  
**Basis:** Codebase reconciliation 2026-04-29. Publish gate confirmed.

---

## Overview

| Metric | Count |
|---|---|
| Total enforcement engines | 88 |
| Enforce mode (blocking gate) | 85 |
| Observer mode (voluntary frameworks) | 3 |
| Jurisdictions covered | 8 |
| Regulatory lines Implemented | 87 |
| Not in Scope | 1 (Canada AIDA — dead legislation) |

OBEXGATE scores each framework from 100 using the EVF risk-signal deduction
matrix (Niti Logic EVF→PRISM Scoring Map, April 2026). Verdict tiers:
**Compliant** ≥ 85 · **Substantially Compliant** ≥ 70 · **Material Concerns** ≥ 55 · **Non-Compliant** < 55.

---

## Brazil — 9 lines

| Framework | Coverage |
|---|---|
| LGPD Art 18 — Data Subject Rights | Right to access, correction, deletion, portability, confirmation, opposition |
| LGPD Art 20 — Right to Explanation | Automated-decision explanation obligation |
| LGPD Art 33 — Cross-Border Transfer | International transfer restrictions and safeguards |
| LGPD Art 48 — Breach Notification | ANPD and data-subject notification workflow |
| PL-2338/2023 — Brazilian AI Bill | Risk classification, transparency, accountability obligations |
| AI Framework: Risk Classification | ANPD AI risk tiers |
| AI Framework: AIA Engine | AI impact assessment workflow |
| AI Framework: ANPD Package | Regulatory submission package generation |
| DPO Registration | Data Protection Officer registration and contact surface |

---

## European Union — 36 lines

### EU AI Act
| Framework | Coverage |
|---|---|
| Art 5 — Prohibited Practices | Unacceptable-risk system prohibition gate |
| Arts 6–8 — High-Risk Classification | Annex III categories + Art 25 substantial modification detection |
| Art 9 — Risk Management System | Continuous risk management lifecycle |
| Art 9 — Data Governance | Training/validation/testing data quality obligations |
| Art 9 — Registration | EU AI Act registration requirements |
| Art 10 — Data Governance | Data set requirements for high-risk AI |
| Art 10 — Data Quality | Bias, relevance, completeness checks |
| Art 11 — Technical Documentation | Annex IV documentation requirements |
| Art 12 — Record Keeping | Automatic logging for high-risk systems |
| Art 13 — Transparency | User-facing disclosure requirements |
| Art 14 — Human Oversight | Human oversight measures and controls |
| Art 15 — Accuracy & Robustness | Accuracy, robustness, cybersecurity requirements |
| Art 16–29 — Provider/Deployer Obligations | Full obligations bundle for providers and deployers |
| Art 16(b) — Technical Documentation (Inventory) | Annex IV §1(b) system inventory populated by Shadow AI Discovery scanner (`runtime/discovery/`) — `ShadowAgentDiscoveryReport` is the deployer-side inventory artefact |
| Art 16(c) — Record-Keeping (Inventory Log) | `shadow_agent.discovered` Witness events (`runtime/witness/emitter.py:148`) form the immutable inventory log; surfaced via `/api/discovery/last` + dashboard `/discovery` |
| Art 26(5) — Deployer Monitoring (Shadow Agents) | Discovery is the read-side that detects ungoverned AI agents requiring Witness registration; CLI `/discover scan <env>` |
| Arts 42–49 — Conformity Assessment | Harmonised standards, notified body designation, certificate lifecycle |
| Annex III — High-Risk Systems | High-risk classification gate; wired into operator surface |
| Art 52 — Transparency Labeling | Chatbot/deepfake disclosure obligations |
| Arts 55–71 — Penalties & Enforcement | Financial penalties, enforcement actions, governance oversight |
| GPAI Arts 50–54 | General-purpose AI governance, systemic risk obligations |

### GDPR
| Framework | Coverage |
|---|---|
| Art 5 — Data Processing Principles | Lawfulness, fairness, transparency, purpose limitation, minimisation, accuracy, storage limitation, integrity |
| Art 13–14 — Transparency Notices | Privacy-notice generation for direct/indirect collection |
| Art 17 — Right to Erasure | Deletion workflow with downstream propagation |
| Art 20 — Data Portability | Machine-readable export surface |
| Art 22 — Automated Decisions | Profiling and automated-decision safeguards |
| Art 25 — Privacy by Design | PbD and data minimisation controls |
| Art 32 — Security of Processing | Encryption, incident response, processor assessment, log retention, secure disposal |
| Art 35 — DPIA | Data Protection Impact Assessment workflow |

### DORA (Digital Operational Resilience Act)
| Framework | Coverage |
|---|---|
| ICT Risk Management | ICT risk management framework requirements |
| Incident Classification | Major incident identification and classification |
| Resilience Testing | TLPT and standard testing programme |
| Third-Party Risk | ICT third-party risk management |

### NIS2
| Framework | Coverage |
|---|---|
| Risk Management (Art 21) | All 10 Art 21(2) security measures (a–j) |
| Incident Reporting | 24-hour early warning, 72-hour notification, final report |
| Board Liability (Art 20/21) | Management body accountability and training |
| Supply Chain Security | Third-party and supply chain risk obligations |

### eIDAS 2.0
| Framework | Coverage |
|---|---|
| Digital Identity | European Digital Identity Wallet obligations |
| Qualified Electronic Signatures | QES creation, validation, trust service requirements |

---

## United States — 24 lines

### Healthcare
| Framework | Coverage |
|---|---|
| HIPAA Privacy Rule | PHI handling, minimum necessary, patient rights |
| HIPAA Security Rule | Administrative, physical, technical safeguards |
| HIPAA Breach Notification | Breach risk assessment and notification timelines |
| 42 CFR Part 2 | Substance use disorder record redisclosure restrictions |
| FDA Information Blocking | Interoperability and information blocking prohibitions |
| FDA SaMD | Software as a Medical Device validation requirements |
| ONC HTI-1 (DSI Transparency) | 31-attribute decision support transparency schema, FAVES evaluation |
| ONC Information Blocking (45 CFR Part 171) | 8 recognised exceptions; health IT developers, HINs, HIEs |

### Federal / Cross-Sector
| Framework | Coverage |
|---|---|
| NIST AI RMF — Govern | Governance function |
| NIST AI RMF — Map | Risk mapping function |
| NIST AI RMF — Measure | Risk measurement function |
| NIST AI RMF — Manage | Risk management function |
| FTC Section 5 | Unfair or deceptive AI practices gate |
| FTC Health Breach Notification | Health data breach notification (non-HIPAA covered) |
| FedRAMP | NIST SP 800-53 controls; Low/Moderate/High baselines; cross-ref SOC 2 + ISO 27001 |
| CCPA/CPRA | 6 consumer rights engines (access, deletion, portability, opt-out, correction, limit sensitive data use) |
| ISO/IEC 27001:2022 | 93 Annex A controls across 4 domains; cross-ref SOC 2 + FedRAMP |
| PCI DSS v4.0 | Payment card data security requirements |

### SOC 2 / SOC 3
| Framework | Coverage |
|---|---|
| SOC 2 Security (CC1–CC9) | Full security trust service category; RBAC + crypto + incident response wired |
| SOC 2 Availability (A1) | Availability trust service category |
| SOC 2 Confidentiality (C1–C2) | Identification and secure disposal |
| SOC 2 Processing Integrity (PI1.1–PI1.5) | Completeness, accuracy, timeliness, authorisation, unauthorised-change prevention |
| SOC 2 Privacy (P1–P8) | Full privacy trust service category |
| SOC 3 Report Surface | Unqualified/qualified/adverse opinion; all 5 TSC categories |

---

## Canada — 2 lines + 1 Not in Scope

| Framework | Coverage | Status |
|---|---|---|
| PIPEDA — 10 Fair Information Principles | Consent framework, accountability, openness, individual access | Implemented |
| Ontario Bill 194 | AI accountability, children's data protection, privacy impact assessment, cybersecurity, breach notification | Implemented |
| AIDA (Bill C-27) | — | **Not in Scope** — died on the order paper 2025-01-06; 44th Parliament prorogued; no Royal Assent |

---

## Australia — 4 lines

| Framework | Coverage |
|---|---|
| Privacy Act 1988 — APPs 1–13 | 13 Australian Privacy Principles; register, assess, query, cross-border transfer (APP 8) |
| Privacy Act 1988 — NDB (Part IIIC) | Notifiable Data Breaches; 30-day OAIC notification enforcement |
| AI Ethics Principles (8 principles) | Voluntary 8-principle assessment (scored 1–5); Observer mode |
| AI Safety Standards | Voluntary safety standard assessment; Observer mode |

---

## New Zealand — 3 lines

| Framework | Coverage |
|---|---|
| Privacy Act 2020 — IPPs 1–13 | 13 Information Privacy Principles |
| Privacy Act 2020 — NPB | Notifiable Privacy Breach reporting obligations |
| NZ Unified Query Surface | Aggregated IPP + NPB compliance surface |

---

## Singapore — 3 lines

| Framework | Coverage |
|---|---|
| PDPA — Personal Data Protection Act 2012 | Deemed consent, 72-hour breach notification, data portability, transfer restrictions |
| MAS AI Governance (FEAT) | Fairness, Ethics, Accountability, Transparency principles; financial services sector |
| AI Verify | AI testing framework; voluntary — Observer mode |

---

## United Kingdom — 6 lines

| Framework | Coverage |
|---|---|
| DUAA Section 80 — Automated Decisions (Art 22A–22D) | Automated decision safeguards, significant decisions restrictions |
| AISI — UK AI Safety Institute Alignment | UK AI Safety Institute voluntary alignment surface |
| FCA FG21/1 — AI/ML Compliance | Financial Conduct Authority AI/ML model risk guidance |
| PRA SS1/23 — Model Risk Management | Prudential Regulation Authority model risk management standard |
| UK GDPR — Divergence Overlay | UK-specific post-Brexit GDPR divergence surface |
| SMCR — Senior Managers and Certification Regime | Senior manager accountability and certification obligations |

---

## Coverage Summary

| Jurisdiction | Lines | Mode |
|---|---|---|
| European Union | 36 | Enforce |
| United States | 24 | Enforce |
| Brazil | 9 | Enforce |
| United Kingdom | 6 | Enforce |
| Australia | 4 | Enforce (2) + Observer (2) |
| New Zealand | 3 | Enforce |
| Singapore | 3 | Enforce (2) + Observer (1) |
| Canada | 2 Implemented + 1 Not in Scope | Enforce |
| **Total** | **87 Implemented + 1 Not in Scope** | **85 Enforce / 3 Observer** |

---

## Notes for Niti Logic

**EVF→PRISM scoring:** OBEXGATE now implements the Niti Logic EVF→PRISM Scoring Map
(dev handoff spec, 29 April 2026). Each PRISM framework is scored by deducting from 100
per the 10×5 risk-signal weight matrix. Hard floor rules (5+ indicator_present → Material
Concerns cap; D6/D9/EQ-specific floors) are enforced. Overall posture = worst framework
across all five. Thornhill validation confirmed: pre-fix output was 81/COMPLIANT; post-fix
output is Material Concerns across all frameworks.

**EVF diagnostic extraction:** Parser now extracts Diagnostic Summary page from v3 PDFs —
`priority_action` per domain, `practitioner_notes`, and `recommended_next_steps` are
populated from the form. C-Suite report now surfaces `recommended_next_steps` as the
recommendation text rather than a static fallback.

**OBEXGATE as enforcement floor:** These 88 engines operate as a blocking gate under
methodology-layer products. EVF is the assessment instrument; OBEXGATE translates EVF
signal into framework-specific compliance verdicts with hard floors.

---

_Prepared by InnerLight / OBEXGATE project. Confidential — for Niti Logic partner use only._
_Last updated: 2026-04-29._
