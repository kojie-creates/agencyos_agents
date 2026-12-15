---
name: Regulatory map recolor — 2026-04-20 reconciliation
description: Recommended per-line recolor table for the interactive regulatory/compliance map, derived from codebase reconciliation 2026-04-20. Uses the 4-status vocabulary (Implemented / In Progress / Roadmap / Not in Scope). Nothing removed — only reclassified.
type: reference
originSessionId: 09272d94-70f0-4b65-af70-c6f21640d7d2
---
Basis: codebase reconciliation + EU AI Act wiring audit, 2026-04-20. Companion to `reference_regulatory_map_current_state.md` (pre-recolor snapshot) and `project_regulatory_map_gate.md` (publish gate).

**Vocabulary rule:** only 4 statuses — Implemented / In Progress / Roadmap / Not in Scope. If no implementation exists, downgrade to Roadmap rather than remove.

**Wiring rule:** "Implemented" requires runtime enforcement (wired to an orchestrator, MCP surface, API handler, or control-violation emitter). Isolated modules + tests only = In Progress, not Implemented.

## Brazil

| Line | Current | Recolor |
|---|---|---|
| LGPD Art 20 (Right to Explanation) | Implemented | In Progress |
| AI Framework: Risk Classification | Implemented | Implemented |
| AI Framework: AIA Engine | Implemented | Implemented |
| AI Framework: ANPD Package | Implemented | Implemented |
| LGPD Art 18 | In Progress | Implemented (upgrade) |
| LGPD Art 33 | In Progress | In Progress |
| LGPD Art 48 | In Progress | In Progress |
| PL-2338/2023 | In Progress | In Progress |
| DPO Registration | Roadmap | In Progress (upgrade) |

## EU

| Line | Current | Recolor |
|---|---|---|
| AI Act Art 10 | Implemented | Implemented |
| AI Act Art 11 | Implemented | Implemented |
| AI Act Art 13 | Implemented | Implemented |
| AI Act Art 15 | Implemented | Implemented |
| AI Act Art 9 | In Progress | **In Progress** (module isolated — not wired to orchestrator) |
| AI Act Art 12 | In Progress | Roadmap (not found) |
| AI Act Art 14 | In Progress | In Progress (event emission wired via operator surface; dedicated engine unused) |
| AI Act Art 16–29 | In Progress | In Progress (generator isolated — no call sites) |
| AI Act Annex III | In Progress | Implemented (wired into operator_surface_service.py gate) |
| AI Act Art 52 | Roadmap | Roadmap (not found) |
| AI Act Art 72 | Roadmap | In Progress (engine isolated — no call sites) |
| GPAI | Roadmap | Roadmap |
| GDPR Art 5 | Implemented | Roadmap (no module) |
| GDPR Art 13–14 | Implemented | Roadmap (no module) |
| GDPR Art 22 | Implemented | Roadmap (no module) |
| GDPR Art 25 | Implemented | In Progress (implicit via AI Act Art 9/10) |
| GDPR Art 32 | Implemented | Implemented (verified via crypto_compliance_binding.py) |
| GDPR Art 17 | In Progress | Roadmap (no module) |
| GDPR Art 20 | In Progress | Roadmap (no module) |
| GDPR Art 35 (DPIA) | In Progress | Roadmap (no module) |
| DORA ICT Risk Mgmt | Implemented | Roadmap (name in registry only) |
| DORA Incident Classification | Implemented | Roadmap (no module) |
| DORA Resilience Testing | In Progress | Roadmap (no module) |
| DORA Third-Party Risk | In Progress | In Progress (Vendor Risk module exists, not DORA-bound) |
| NIS2 Risk Mgmt | Implemented | Implemented |
| NIS2 Incident Reporting | Implemented | Implemented |
| NIS2 Supply Chain | In Progress | In Progress |
| eIDAS 2.0 Digital Identity | Roadmap | Roadmap |
| eIDAS 2.0 Qualified Signatures | Roadmap | Roadmap |

## US

| Line | Current | Recolor |
|---|---|---|
| HIPAA Privacy Rule | Implemented | In Progress |
| HIPAA Security Rule | Implemented | In Progress (only Contingency §164.308(a)(7)) |
| HIPAA Breach Notification | Implemented | In Progress |
| NIST AI RMF Govern | Implemented | Roadmap (test mock only) |
| NIST AI RMF Map | Implemented | Roadmap (test mock only) |
| NIST AI RMF Measure | Implemented | Roadmap (test mock only) |
| NIST AI RMF Manage | Implemented | Roadmap (test mock only) |
| SOC 2 Security | Implemented | Implemented |
| SOC 2 Availability | Implemented | In Progress (CC mapping not explicit) |
| SOC 2 Confidentiality | Implemented | Implemented |
| SOC 2 Privacy CC | In Progress | In Progress |
| 42 CFR Part 2 | In Progress | Implemented (upgrade) |
| FTC Section 5 | In Progress | Roadmap |
| FTC Health Breach Notification | In Progress | Roadmap |
| ONC HTI-1 | In Progress | Implemented (upgrade — WQ-UNI-093 verified) |
| FDA Information Blocking | In Progress | Roadmap |
| FDA SaMD | Roadmap | Roadmap |

## Canada

| Line | Current | Recolor |
|---|---|---|
| PIPEDA Principles | In Progress | Roadmap (registry stub only) |
| AIDA | Roadmap | Roadmap |

## Net totals (post-recolor)

- Brazil: Impl 4 / InProg 5 / Roadmap 0 (DPO upgraded)
- EU: Impl 9 / InProg 7 / Roadmap 13
- US: Impl 5 / InProg 5 / Roadmap 7
- Canada: Impl 0 / InProg 0 / Roadmap 2

## How to apply

- Use this as the authoritative diff target when Kojie approves publish.
- If a "Wired" fix lands (e.g. Art 9/16–29/72 getting orchestrator hooks), re-promote to Implemented.
- `Not in Scope` not used here — every listed line is tracked; add only when Kojie explicitly descopes.
- Do NOT publish the map without Kojie's explicit per-line confirmation (see `project_regulatory_map_gate.md`).
