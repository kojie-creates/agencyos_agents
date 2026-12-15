# SOC 2 Type II — Trust Services Criteria (TSC) Mapping
## OBEXGATE Control-to-TSC Linkage

**Scope:** WQ-UNI-226
**Audit Type:** SOC 2 Type II
**Assessment Period:** TBD
**Generated:** 2026-04-17

---

## Overview

This document maps each in-scope AICPA Trust Services Criterion (TSC) to the
OBEXGATE UCL control(s) that satisfy it, the evidence the runtime produces,
and the evidence location (ImmutableEventLog event type, report type, or API endpoint).

This is the operational artifact the SOC 2 auditor works from.

---

## TSC Criteria Coverage Map

### CC1 — Control Environment

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC1.1 | COSO Principle 1 | UCL-001, UCL-021 | event_log | `determinism_check_passed` / `determinism_violation` |
| CC1.2 | COSO Principle 2 | UCL-002, UCL-013 | event_log | `rule_applied` / `ucl_control_violation` |

### CC2 — Communication and Information

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC2.1 | COSO Principle 13 | UCL-014, UCL-019 | event_log | `audit_export` / `state_snapshot` |
| CC2.2 | COSO Principle 14 | UCL-011, UCL-017 | event_log | `boundary_check` / `governance_decision` |

### CC3 — Risk Assessment

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC3.1 | COSO Principle 6 | UCL-010, UCL-018 | event_log | `governance_incident` / `enforcement_decision` |
| CC3.2 | COSO Principle 7 | UCL-012, UCL-016 | event_log | `governance_decision` / `sod_violation` |

### CC4 — Monitoring Activities

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC4.1 | COSO Principle 16 | UCL-014, UCL-003 | event_log | `audit_export` / `governance_decision` |
| CC4.2 | COSO Principle 17 | UCL-005, UCL-008 | event_log | `enforcement_decision` / `ucl_control_violation` |

### CC5 — Control Activities

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC5.1 | COSO Principle 10 | UCL-006, UCL-015 | event_log | `ucl_control_violation` / `override_applied` / `rule_applied` |
| CC5.2 | COSO Principle 11 | UCL-007, UCL-009 | event_log | `rule_applied` |
| CC5.3 | COSO Principle 12 | UCL-020, UCL-021 | event_log | `actor_attribution` / `human_override` |

### CC6 — Logical and Physical Access Controls

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| CC6.1 | Logical Access Security | UCL-011, UCL-013 | event_log | `boundary_check` / `ucl_control_violation` |
| CC6.2 | Authorization Automation | UCL-012, UCL-017 | event_log | `governance_decision` |
| CC6.3 | Role Provisioning | UCL-019, UCL-020 | event_log | `enforcement_decision` / `actor_attribution` |
| CC6.4 | Access Revocation | UCL-013, UCL-021 | event_log | `ucl_control_violation` / `human_override` |
| CC6.5 | Physical Access | UCL-018, UCL-010 | event_log | `governance_incident` |
| CC6.6 | Confidentiality Obligations | UCL-004, UCL-016 | event_log | `governance_decision` / `sod_violation` |
| CC6.7 | Security for Remote Access | UCL-010, UCL-031 | event_log | `enforcement_decision` |
| CC6.8 | Malware Detection | UCL-002, UCL-008 | event_log | `rule_applied` / `ucl_control_violation` |
| CC6.9 | Network Security | UCL-031, UCL-032 | event_log | `enforcement_decision` |

### A1 — Availability

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| A1.1 | Availability Tolerance | UCL-030, UCL-036 | event_log | `enforcement_decision` / `topology_version` |
| A1.2 | Recovery Planning | UCL-032, UCL-036 | event_log | `enforcement_decision` |
| A1.3 | Incident Recovery | UCL-033, UCL-035 | event_log | `enforcement_decision` / `alert_dispatched` |

### PI1 — Processing Integrity

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| PI1.1 | Transaction Processing | UCL-001, UCL-002 | event_log | `determinism_check_passed` / `rule_applied` |
| PI1.2 | Incident Identification | UCL-003, UCL-005 | event_log | `governance_decision` / `enforcement_decision` |
| PI1.3 | Error Handling | UCL-006, UCL-007 | event_log | `ucl_control_violation` / `rule_applied` |

### C1 — Confidentiality

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| C1.1 | Confidential Information | UCL-004, UCL-016 | event_log | `governance_decision` / `sod_violation` |
| C1.2 | Information Disposal | UCL-014, UCL-033 | event_log | `audit_export` / `enforcement_decision` |

### P3/P4/P6 — Privacy

| Criterion | Criterion Name | OBEXGATE Control(s) | Evidence Type | Evidence Location |
|---|---|---|---|---|
| P3.1 | Privacy Notice | UCL-018, UCL-019 | event_log | `governance_incident` / `enforcement_decision` |
| P4.1 | Privacy Consent | UCL-020, UCL-021 | event_log | `actor_attribution` / `human_override` |
| P6.1 | Privacy Redress | UCL-003, UCL-004 | event_log | `governance_decision` |

---

## Evidence Location Types

| Type | Description | Examples |
|---|---|---|
| event_log | ImmutableEventLog event type | `governance_decision`, `enforcement_decision`, `ucl_control_violation` |
| report | Named report artifact | `compliance_posture`, `violation_summary`, `exception_activity`, `ownership_coverage` |
| api_endpoint | Exposed API endpoint | `/api/v1/governance/status`, `/api/v1/compliance/posture` |

---

## Machine-Readable Mapping

The authoritative machine-readable mapping is in:
`context/governance/rule_framework_mappings_tsc.json`

This markdown document is derived from that JSON and is the human-readable reference.

---

## UCL Control Registry

OBEXGATE controls are registered in `runtime/compliance/invariant/ucl_criticality_registry.py`.
The TSC mapping reads from this registry programmatically.

---

*WQ-UNI-227 — Trust Services Criteria Mapping — 2026-04-17*
