---
name: Regulatory map — current displayed state (unverified)
description: Snapshot of what the interactive regulatory/compliance map currently claims per jurisdiction (Brazil/EU/US/Canada). NOT yet confirmed against live build — publish gate still in effect.
type: reference
originSessionId: 09272d94-70f0-4b65-af70-c6f21640d7d2
---
Snapshot provided by Kojie 2026-04-20. This is what the map **currently shows**, not what is verified live. Publish gate (`project_regulatory_map_gate.md`) remains until Kojie confirms each line against actual build state.

## Brazil (LGPD + AI Framework) — 4 / 5 / 1

**Implemented (green):**
- LGPD Art 20 — Right to Explanation
- AI Framework: Risk Classification, AIA Engine, ANPD Package

**In Progress (yellow):**
- LGPD Art 18 (Data Subject Rights)
- LGPD Art 33 (Cross-Border Transfer)
- LGPD Art 48 (Breach Notification)
- PL-2338/2023 (AI law)

**Roadmap (gray):**
- DPO Registration

Takeaway: AI-specific explainability/lifecycle ahead; core data protection obligations still completing.

## European Union (AI Act + GDPR + DORA + NIS2 + eIDAS) — 13 / 11 / 5

**Implemented (green):**
- AI Act: Art 10, 11, 13, 15
- GDPR: Art 5 (Principles), Art 13–14 (Transparency), Art 22 (Automated Decisions), Art 25 (Privacy by Design), Art 32 (Security)
- DORA: ICT Risk Mgmt, Incident Classification
- NIS2: Risk Mgmt, Incident Reporting

**In Progress (yellow):**
- AI Act: Art 9, 12, 14, 16–29, Annex III
- GDPR: Art 17 (Erasure), Art 20 (Portability), Art 35 (DPIA)
- DORA: Resilience Testing, Third-Party Risk
- NIS2: Supply Chain

**Roadmap (gray):**
- AI Act: Art 52, 72, GPAI
- eIDAS 2.0: Digital Identity, Qualified Signatures

Takeaway: Broad core compliance foundation implemented; high-risk AI controls + identity infra still in progress.

## United States (HIPAA + NIST + SOC 2 + FTC + ONC/FDA) — 10 / 6 / 1

**Implemented (green):**
- HIPAA: Privacy, Security, Breach Notification Rules
- NIST AI RMF: Govern, Map, Measure, Manage (full)
- SOC 2: Security, Availability, Confidentiality

**In Progress (yellow):**
- 42 CFR Part 2
- SOC 2: Privacy CC
- FTC: Section 5, Health Breach Notification
- ONC: HTI-1 Rule
- FDA: Information Blocking

**Roadmap (gray):**
- FDA: SaMD Framework

Takeaway: Strong operational/security baseline; health-specific + AI explainability evolving.

## Canada (PIPEDA + AIDA) — 0 / 1 / 1

**In Progress (yellow):**
- PIPEDA Principles

**Roadmap (gray):**
- AIDA (AI and Data Act)

Takeaway: Early-stage. Foundational privacy building; AI regulation pending legislation.

## Overall pattern
- EU = most mature (broad coverage, deep implementation)
- US = operationally strong (security + frameworks, fragmented regulation)
- Brazil = emerging hybrid (AI ahead of core privacy completion)
- Canada = early stage (policy catching up)

## How to apply
- Treat every "Implemented" line as a **claim to verify**, not ground truth — Kojie has not yet confirmed any of these against the actual runtime/build.
- When Kojie confirms live state, diff against this snapshot to surface which lines move (green→yellow reclassification is expected for at least some).
- Do not publish the map until reconciliation complete (see `project_regulatory_map_gate.md`).
