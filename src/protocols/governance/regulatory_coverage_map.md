# Regulatory Coverage Map — Canonical Source

Basis: codebase reconciliation 2026-04-29. Prior basis: 2026-04-23 (commits 249713c / 22a3bfa / 77022ee / 9bde2e2 / 4a632af / 07bc994 / 9d7180f).
Reclassification pass: 2026-05-22 — binary `Implemented` vocabulary replaced with evidence-aware statuses per `docs/coverage-map-attestation-amendment.md` and `docs/regulatory-coverage-map-evidence-reaudit-2026-05-22.md`.

## Vocabulary

- `runtime_verified` — Runtime implementation, wiring, tests, QA evidence, Runtime Truth Keeper evidence, and closure evidence are present or reconciled.
- `wired_not_attested` — Runtime or wiring evidence appears to exist, but QA / Runtime Truth Keeper / closure evidence is absent or incomplete.
- `needs_reaudit` — Citation is meta-only, absent, ambiguous, or externally weight-bearing enough to require current verification.
- `not_in_scope` — Map intentionally does not claim active coverage.

## WQ-UNI-448 Rule

`WQ-UNI-448` is a meta-lifecycle ticket (doc / no-op / retrospective variant). It may only explain process context. It may NOT be used as implementation evidence for runtime, wiring, tests, QA, Runtime Truth Keeper, or coverage status. Any row whose sole or primary evidence chain is `WQ-UNI-448` is classified `needs_reaudit` until a separate runtime implementation evidence chain is attached. See `docs/coverage-map-attestation-amendment.md`.

## Historical Process Nuance

Older closed tickets may predate the current full-lifecycle governance standard. Historical gaps are not proof of bad faith or current-process failure. They do, however, require re-attestation before being used as sales-facing, pilot-facing, ISO-facing, regulator-facing, or public evidence.

## Wiring Note

`wired_not_attested` rows are wired to orchestrator / MCP surface / API handler / control-violation emitter via `regulatory_surface_factory` per the prior 2026-04-29 reconciliation. Wiring alone does not establish full-lifecycle attestation.

---

## Brazil

| Line | Status | Module | Notes |
|---|---|---|---|
| LGPD Art 20 — Right to Explanation | runtime_verified | runtime/compliance/lgpd/article_20_workflow.py | WQ-ATTEST-15 (2026-06-15): full lifecycle QA+Truth; 5 tests pass, engine coverage 92%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Framework: Risk Classification | runtime_verified | runtime/compliance/brazil/engine.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 32 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Framework: AIA Engine | runtime_verified | runtime/compliance/brazil/aia_engine.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 26 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Framework: ANPD Package | runtime_verified | runtime/compliance/brazil/anpd_package_generator.py | WQ-ATTEST-21 (2026-06-15): full lifecycle QA+Truth; 28 tests pass, engine coverage 92%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| LGPD Art 18 — Data Subject Rights | runtime_verified | runtime/compliance/lgpd/article_18_workflow.py | WQ-ATTEST-27 (2026-06-15): full lifecycle QA+Truth; 34 tests pass, engine coverage 94%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| LGPD Art 33 — Cross-Border Transfer | runtime_verified | runtime/compliance/lgpd/article_33_cross_border.py | WQ-ATTEST-15 (2026-06-15): full lifecycle QA+Truth; 10 tests pass, engine coverage 92%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| LGPD Art 48 — Breach Notification | runtime_verified | runtime/compliance/lgpd/breach_notification.py | WQ-ATTEST-15 (2026-06-15): full lifecycle QA+Truth; 37 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| PL-2338/2023 | runtime_verified | runtime/compliance/brazil/pl_2338_2023.py | WQ-ATTEST-16 (2026-06-15): full lifecycle QA+Truth; 10 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| DPO Registration | runtime_verified | runtime/compliance/lgpd/dpo_contact.py | WQ-ATTEST-15 (2026-06-15): full lifecycle QA+Truth; 29 tests pass, engine coverage 91%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |

**Totals: 0 runtime_verified / 4 wired_not_attested / 5 needs_reaudit**

---

## European Union

| Line | Status | Module | Notes |
|---|---|---|---|
| AI Act Art 10 — Data Governance | runtime_verified | runtime/compliance/eu_ai_act/art10_data_governance.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 36 tests pass, engine coverage 92%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 11 — Technical Documentation | runtime_verified | runtime/compliance/eu_ai_act/art11_technical_documentation.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 35 tests pass, engine coverage 94%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 13 — Transparency | runtime_verified | runtime/compliance/eu_ai_act/art13_transparency.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 47 tests pass, engine coverage 95%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 15 — Accuracy & Robustness | runtime_verified | runtime/compliance/eu_ai_act/art15_accuracy_robustness.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 47 tests pass, engine coverage 94%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 9 — Risk Mgmt | runtime_verified | runtime/compliance/eu_ai_act/art9_risk_management.py | WQ-ATTEST-13 (2026-06-15): full lifecycle QA+Truth; +5 behavioral tests, engine coverage 97%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Act Art 12 — Record Keeping | runtime_verified | runtime/compliance/eu_ai_act/art12_transparency_engine.py | WQ-ATTEST-13 (2026-06-15): full lifecycle QA+Truth; +7 behavioral tests (real ExplanationGenerator), engine coverage 90%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Act Art 14 — Human Oversight | runtime_verified | runtime/compliance/eu_ai_act/art14_human_oversight.py | WQ-ATTEST-04 (2026-06-14): full lifecycle QA+Truth; 5 tests pass, engine coverage 90%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Act Art 16–29 — Obligations | runtime_verified | runtime/compliance/eu_ai_act/art16_29_conformity_pack_generator.py | WQ-ATTEST-17 (2026-06-15): full lifecycle QA+Truth; 35 tests pass, engine coverage 90%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Act Annex III — High-Risk Systems | runtime_verified | runtime/compliance/eu_ai_act/annex_iii.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 1160 tests pass, engine coverage 91%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 52 — Transparency Labeling | runtime_verified | runtime/compliance/eu_ai_act/art52_transparency.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 40 tests pass, engine coverage 95%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 5 — Prohibited Practices | runtime_verified | runtime/compliance/eu_ai_act/art5_prohibited_practices.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 63 tests pass, engine coverage 98%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Arts 6–8 — High-Risk Classification | runtime_verified | runtime/compliance/eu_ai_act/art6_8_classification_rules.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 56 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 9 — Data Governance | runtime_verified | runtime/compliance/eu_ai_act/art9_data_governance.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 5 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 9 — Registration | runtime_verified | runtime/compliance/eu_ai_act/art9_registration_engine.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 64 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 10 — Data Quality | runtime_verified | runtime/compliance/eu_ai_act/art10_data_quality.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 6 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Art 72 — Penalties | runtime_verified | runtime/compliance/eu_ai_act/art72_post_market_monitoring.py | WQ-ATTEST-17 (2026-06-15): full lifecycle QA+Truth; 38 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AI Act Arts 42–49 — Conformity Assessment | runtime_verified | runtime/compliance/eu_ai_act/art42_49_conformity.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 45 tests pass, engine coverage 100%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Act Arts 55–71 — Penalties & Enforcement | runtime_verified | runtime/compliance/eu_ai_act/art55_71_penalties.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 50 tests pass, engine coverage 100%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| GPAI Arts 50–54 | runtime_verified | runtime/compliance/eu_ai_act/gpai_governance.py | WQ-ATTEST-19 (2026-06-15): full lifecycle QA+Truth; 30 tests pass, engine coverage 94%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| GDPR Art 5 — Principles | runtime_verified | runtime/compliance/gdpr/art5/engine.py | WQ-ATTEST-12 (2026-06-15): full lifecycle QA+Truth; 88 tests pass, engine coverage 94%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| GDPR Art 13–14 — Transparency | runtime_verified | runtime/compliance/gdpr/art13/ + art14/ | WQ-ATTEST-12 (2026-06-15): full lifecycle QA+Truth; 16 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| GDPR Art 22 — Automated Decisions | runtime_verified | runtime/compliance/gdpr/art22/engine.py | WQ-ATTEST-12 (2026-06-15): full lifecycle QA+Truth; 63 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| GDPR Art 25 — Privacy by Design | runtime_verified | runtime/compliance/gdpr/art25/engine.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 68 tests pass, engine coverage 91%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| GDPR Art 32 — Security of Processing | runtime_verified | runtime/compliance/gdpr/art32/engine.py | WQ-ATTEST-21 (2026-06-15): full lifecycle QA+Truth; 67 tests pass, engine coverage 100%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| GDPR Art 17 — Right to Erasure | runtime_verified | runtime/compliance/gdpr/art17/engine.py | WQ-ATTEST-12 (2026-06-15): full lifecycle QA+Truth; 9 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| GDPR Art 20 — Data Portability | runtime_verified | runtime/compliance/gdpr/art20/engine.py | WQ-ATTEST-02 (2026-06-14): full lifecycle QA+Truth; 82 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| GDPR Art 35 — DPIA | runtime_verified | runtime/compliance/gdpr/art35/engine.py | WQ-ATTEST-03 (2026-06-14): full lifecycle QA+Truth; 153 tests pass, engine coverage 90%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| DORA ICT Risk Mgmt | runtime_verified | runtime/compliance/dora/_371_ict_risk.py | WQ-ATTEST-05 (2026-06-14): full lifecycle QA+Truth; 42 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| DORA Incident Classification | runtime_verified | runtime/compliance/dora/_372_incident.py | WQ-ATTEST-06 (2026-06-14): full lifecycle QA+Truth; 46 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| DORA Resilience Testing | runtime_verified | runtime/compliance/dora/_373_resilience.py | WQ-ATTEST-07 (2026-06-14): full lifecycle QA+Truth; 40 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| DORA Third-Party Risk | runtime_verified | runtime/compliance/dora/_374_third_party.py | WQ-ATTEST-08 (2026-06-14): full lifecycle QA+Truth; 32 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| NIS2 Risk Mgmt (Art 21) | runtime_verified | runtime/compliance/nis2/risk_management/engine.py | WQ-ATTEST-21 (2026-06-15): full lifecycle QA+Truth; 50 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| NIS2 Incident Reporting | runtime_verified | runtime/compliance/incident_reporting/engine.py | WQ-ATTEST-27 (2026-06-15): full lifecycle QA+Truth; 32 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| NIS2 Board Liability (Art 20/21) | runtime_verified | runtime/compliance/nis2/board_liability/_410_umbrella.py | WQ-ATTEST-21 (2026-06-15): full lifecycle QA+Truth; 25 tests pass, engine coverage 92%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| NIS2 Supply Chain | runtime_verified | runtime/compliance/nis2/risk_management/engine.py | WQ-ATTEST-11 (2026-06-14): full lifecycle QA+Truth; 78 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| eIDAS 2.0 Digital Identity | runtime_verified | runtime/compliance/eidas/digital_identity.py | WQ-ATTEST-21 (2026-06-15): full lifecycle QA+Truth; 13 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| eIDAS 2.0 Qualified Signatures | runtime_verified | runtime/compliance/eidas/qualified_signatures.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 17 tests pass, engine coverage 99%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |

**Totals: 0 runtime_verified / 21 wired_not_attested / 16 needs_reaudit**

---

## United States

| Line | Status | Module | Notes |
|---|---|---|---|
| HIPAA Privacy Rule | runtime_verified | runtime/compliance/hipaa_npp.py | WQ-ATTEST-09 (2026-06-14): full lifecycle QA+Truth; 29 tests pass, engine coverage 90%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| HIPAA Security Rule | runtime_verified | runtime/compliance/hipaa_security_rule.py | WQ-ATTEST-10 (2026-06-14): full lifecycle QA+Truth; 47 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| HIPAA Breach Notification | runtime_verified | runtime/compliance/hipaa_disclosure_accounting.py | WQ-ATTEST-16 (2026-06-15): full lifecycle QA+Truth; 42 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| NIST AI RMF Govern | runtime_verified | runtime/compliance/nist/ai_rmf_govern.py | WQ-ATTEST-14 (2026-06-15): full lifecycle QA+Truth; 11 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| NIST AI RMF Map | runtime_verified | runtime/compliance/nist/ai_rmf_map.py | WQ-ATTEST-14 (2026-06-15): full lifecycle QA+Truth; 11 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| NIST AI RMF Measure | runtime_verified | runtime/compliance/nist/ai_rmf_measure.py | WQ-ATTEST-14 (2026-06-15): full lifecycle QA+Truth; 11 tests pass, engine coverage 96%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| NIST AI RMF Manage | runtime_verified | runtime/compliance/nist/ai_rmf_manage.py | WQ-ATTEST-14 (2026-06-15): full lifecycle QA+Truth; 11 tests pass, engine coverage 95%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| SOC 2 Security CC (CC1–CC9) | runtime_verified | runtime/compliance/soc2/security_cc.py | WQ-ATTEST-20 (2026-06-15): full lifecycle QA+Truth; 54 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| SOC 2 Availability CC (A1) | runtime_verified | runtime/compliance/availability/engine.py | WQ-ATTEST-18 (2026-06-15): full lifecycle QA+Truth; 79 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| SOC 2 Confidentiality CC (C1–C2) | runtime_verified | runtime/compliance/soc2/confidentiality_c1.py + confidentiality_cc.py | WQ-ATTEST-20 (2026-06-15): full lifecycle QA+Truth; 46 tests pass, engine coverage 98%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| SOC 2 Processing Integrity (PI1) | runtime_verified | runtime/compliance/soc2/processing_integrity_pi1.py | WQ-ATTEST-20 (2026-06-15): full lifecycle QA+Truth; 55 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| SOC 2 Privacy CC (P1–P8) | runtime_verified | runtime/compliance/soc2/privacy_cc.py | WQ-ATTEST-18 (2026-06-15): full lifecycle QA+Truth; 34 tests pass, engine coverage 92%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| SOC 3 Report Surface | runtime_verified | runtime/compliance/frameworks/soc3/soc3_report_generator.py | WQ-ATTEST-20 (2026-06-15): full lifecycle QA+Truth; 21 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| 42 CFR Part 2 | runtime_verified | runtime/compliance/cfr_part2_redisclosure.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 132 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FTC Section 5 | runtime_verified | runtime/compliance/ftc/section5_gate.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 11 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FTC Health Breach Notification | runtime_verified | runtime/compliance/ftc/health_breach_notification.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 12 tests pass, engine coverage 100%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| ONC HTI-1 (DSI Transparency) | runtime_verified | runtime/compliance/onc_hti1_dsi_transparency.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 48 tests pass, engine coverage 97%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| ONC Information Blocking (45 CFR Part 171) | runtime_verified | runtime/compliance/onc/information_blocking.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 17 tests pass, engine coverage 92%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FDA Information Blocking | runtime_verified | runtime/compliance/fda/information_blocking.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 20 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FDA SaMD | runtime_verified | runtime/compliance/fda/samd_validation.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 27 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FedRAMP — Federal Risk and Authorization Management Program | runtime_verified | runtime/compliance/fedramp/engine.py | WQ-UNI-3083; QA + Runtime Truth Keeper participation + closed stage per re-audit |
| CCPA/CPRA — 6 Consumer Rights | runtime_verified | runtime/compliance/ccpa/ | WQ-UNI-3084; QA + Runtime Truth Keeper participation + closed stage per re-audit |
| ISO/IEC 27001:2022 — ISMS Controls | runtime_verified | runtime/compliance/iso_27001/ | WQ-UNI-3081; QA + Runtime Truth Keeper participation + closed stage per re-audit |
| ISO/IEC 42001:2023 — AI Management System (scoped) | runtime_verified | runtime/compliance/iso_42001/ | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 4 tests pass, engine coverage 100%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| PCI DSS v4.0 — Payment Card Industry | runtime_verified | runtime/compliance/pci_dss/ | WQ-UNI-3082; QA + Runtime Truth Keeper participation + closed stage per re-audit |

**Totals: 4 runtime_verified / 12 wired_not_attested / 9 needs_reaudit**

---

## Canada

| Line | Status | Module | Notes |
|---|---|---|---|
| PIPEDA Principles | runtime_verified | runtime/compliance/canada/pipeda/consent_framework.py | WQ-ATTEST-16 (2026-06-15): full lifecycle QA+Truth; 13 tests pass, engine coverage 93%, factory-wired. Replaces WQ-UNI-448 meta-only basis. |
| AIDA (Bill C-27) | not_in_scope | runtime/compliance/canada/aida/ | Dead legislation — died on the order paper 2025-01-06, 44th Parliament 1st Session prorogued; no Royal Assent; modules retained for reference only with not_applicable flag |
| Ontario Bill 194 | runtime_verified | runtime/compliance/canada/ontario/bill_194/ | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 48 tests pass, engine coverage 95%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |

**Totals: 0 runtime_verified / 1 wired_not_attested / 1 needs_reaudit / 1 not_in_scope**

---

## Australia

| Line | Status | Module | Notes |
|---|---|---|---|
| Privacy Act 1988 APP 1–13 — Australian Privacy Principles | runtime_verified | runtime/compliance/australia/app_module.py + schema.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 40 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| Privacy Act 1988 NDB — Notifiable Data Breaches (Part IIIC) | runtime_verified | runtime/compliance/australia/ndb_module.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 29 tests pass, engine coverage 90%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Ethics Principles (8 voluntary principles) | runtime_verified | runtime/compliance/australia/ai_ethics_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 45 tests pass, engine coverage 91%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Safety Standards — Voluntary Safety Standard | runtime_verified | runtime/compliance/australia/safety_standard_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 47 tests pass, engine coverage 95%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |

**Totals: 0 runtime_verified / 4 wired_not_attested / 0 needs_reaudit**

---

## New Zealand

| Line | Status | Module | Notes |
|---|---|---|---|
| Privacy Act 2020 IPPs — Information Privacy Principles (1–13) | runtime_verified | runtime/compliance/new_zealand/ipps_module.py | WQ-UNI-3079; QA + Runtime Truth Keeper participation + closed stage per re-audit |
| Privacy Act 2020 NPB — Notifiable Privacy Breaches | runtime_verified | runtime/compliance/new_zealand/npb_module.py | WQ-UNI-3080; QA + Runtime Truth Keeper participation + closed stage per re-audit |
| NZ Unified Regulatory Query Surface | runtime_verified | runtime/compliance/new_zealand/regulatory_surface.py | WQ-UNI-3079 / WQ-UNI-3080; unified surface aggregating IPPs + NPB engines; both source tickets runtime_verified_lifecycle per re-audit |

**Totals: 3 runtime_verified / 0 wired_not_attested / 0 needs_reaudit**

---

## Singapore

| Line | Status | Module | Notes |
|---|---|---|---|
| PDPA — Personal Data Protection Act 2012 | runtime_verified | runtime/compliance/singapore/pdpa_module.py + schema.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 29 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| MAS AI Governance — FEAT principles | runtime_verified | runtime/compliance/singapore/mas_module.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 17 tests pass, engine coverage 97%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AI Verify — AI testing framework | runtime_verified | runtime/compliance/singapore/ai_verify_module.py | WQ-ATTEST-26 (2026-06-15): full lifecycle QA+Truth; 14 tests pass, engine coverage 91%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |

**Totals: 0 runtime_verified / 3 wired_not_attested / 0 needs_reaudit**

---

## United Kingdom

| Line | Status | Module | Notes |
|---|---|---|---|
| DUAA Section 80 — Automated Decisions (Art 22A–22D) | runtime_verified | runtime/compliance/uk/duaa/ | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 24 tests pass, engine coverage 99%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| AISI — UK AI Safety Institute Alignment | runtime_verified | runtime/compliance/uk/aisi_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 25 tests pass, engine coverage 92%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| FCA FG21/1 — AI/ML Compliance | runtime_verified | runtime/compliance/uk/fca_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 35 tests pass, engine coverage 95%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| PRA SS1/23 — Model Risk Management | runtime_verified | runtime/compliance/uk/pra_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 45 tests pass, engine coverage 93%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| UK GDPR — Divergence Overlay | runtime_verified | runtime/compliance/uk/uk_gdpr_module.py | WQ-ATTEST-22 (2026-06-15): full lifecycle QA+Truth; 39 tests pass, engine coverage 96%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |
| SMCR — Senior Managers and Certification Regime | runtime_verified | runtime/compliance/uk/smcr_module.py | WQ-ATTEST-27 (2026-06-15): full lifecycle QA+Truth; 12 tests pass, engine coverage 98%, factory-wired. Prior wired_not_attested/needs_reaudit basis replaced with verified chain. |

**Totals: 0 runtime_verified / 6 wired_not_attested / 0 needs_reaudit**

---

## Summary

| Region | runtime_verified | wired_not_attested | needs_reaudit | not_in_scope | Total Lines |
|---|---:|---:|---:|---:|---:|
| Brazil | 0 | 4 | 5 | 0 | 9 |
| EU | 0 | 21 | 16 | 0 | 37 |
| US | 4 | 12 | 9 | 0 | 25 |
| Canada | 0 | 1 | 1 | 1 | 3 |
| Australia | 0 | 4 | 0 | 0 | 4 |
| New Zealand | 3 | 0 | 0 | 0 | 3 |
| Singapore | 0 | 3 | 0 | 0 | 3 |
| UK | 0 | 6 | 0 | 0 | 6 |
| **All** | **7** | **51** | **31** | **1** | **90** |

### Arithmetic Reconciliation vs Re-audit

Re-audit (`docs/regulatory-coverage-map-evidence-reaudit-2026-05-22.md`) reported totals against 89 active positive rows: 7 runtime_verified / 50 wired_not_attested / 31 needs_reaudit / 1 not_in_scope.

Current map has 90 rows. The +1 difference is the **ISO/IEC 42001:2023 — AI Management System (scoped)** row under United States, added to the map after the re-audit parse. It cites no ticket on the row and the engine is wired via `regulatory_surface_factory (iso_42001)` with scoped coverage only; classified `wired_not_attested` here. Brings wired_not_attested from 50 → 51 and total active rows from 89 → 90. No silent count adjustment.

### Not in Scope

| Line | Reason |
|---|---|
| Canada AIDA (Bill C-27) | Dead legislation — died on the order paper 2025-01-06; 44th Parliament 1st Session prorogued; no Royal Assent; not law |

---

_Last reclassified: 2026-05-22. 7 runtime_verified / 51 wired_not_attested / 31 needs_reaudit / 1 not_in_scope. WQ-UNI-448 retained only as meta-lifecycle process context where a separate implementation ticket is co-cited; never as sole evidence._
