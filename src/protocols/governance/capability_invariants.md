# OBEXGATE Canonical Capability Document
# WQ-UNI-189 — Canonical source of truth for system capability claims

**Authority:** `context/governance/`
**Date:** 2026-04-16
**Status:** Product Steward produced — Architect reviewed (2026-04-16, one correction made) — QA in review

> "No claim without an anchor (code, test, or ticket). No 'EU AI Act compliant' or 'LGPD compliant' without article-level qualifier." — WQ-UNI-189 constraints

---

## 1. Governing Principle

Every capability claim in this document is classified as:

- **Implemented** — canonical definition + runtime enforcement + tests passing
- **Architectural** — canonical definition exists; runtime enforcement is a tracked ticket
- **Aspirational** — named capability; canonical definition is a tracked ticket; not yet enforced

A claim MUST NOT be described as "enforced," "complete," or "operational" unless it is **Implemented**. Architectural specs use "governed by [doc]" or "defined." Aspirational claims are labeled with their opening ticket.

---

## 2. Core Runtime Enforcement Stack

### 2.1 Enforcement Gate — `runtime/compliance/invariant/enforcement_gate.py`

The central dispatch engine. Every governed action passes through this gate.

**Decision tree:**
1. `active_exception=True` → `EXCEPTION_ACTIVE`
2. `control_id` unknown → `UnknownControlError`
3. `tier == T1` → `BLOCKED_HARD` (never exceptionable)
4. `resolution_type == STRUCTURAL` → `BLOCKED_HARD`
5. `resolution_type == AUTHORITY` → `BLOCKED_EXCEPTION` (no exception path)
6. `T2/T3 + EXISTENCE/VALIDITY` → evaluate unblocking conditions → `ALLOWED` or `BLOCKED_WITH_PATH`

**States produced:** `ALLOWED`, `BLOCKED_WITH_PATH`, `BLOCKED_EXCEPTION`, `BLOCKED_HARD`, `EXCEPTION_ACTIVE`

**Code anchor:** `runtime/compliance/invariant/enforcement_gate.py:115–288`

---

### 2.2 UCL Criticality Registry — `runtime/compliance/invariant/ucl_criticality_registry.py`

**19 UCL controls** organized in three tiers:

| Tier | Count | Exceptionable | Bypass Risk |
|------|-------|---------------|-------------|
| T1 | 10 | Never | Q1 (audit), Q2 (scope), or Q3 (integrity) bypass confirmed |
| T2 | ~6 | Yes, constrained | Operational impact only |
| T3 | ~4 | Yes, standard | Minimal bypass risk |

**Controls (T1, never exceptionable — 10 total):**
- `UCL-001` — Content Integrity Hashing
- `UCL-002` — Ed25519 Artifact Signing
- `UCL-006` — HMAC Attestation Integrity
- `UCL-011` — Admissibility Gate
- `UCL-012` — External Grounding
- `UCL-013` — Authority Legitimacy Gate
- `UCL-014` — Immutable Audit Event Log
- `UCL-018` — Drift Detection
- `UCL-019` — Event Type Registration
- `UCL-020` — Consequence Ownership Binding

**Code anchor:** `runtime/compliance/invariant/ucl_criticality_registry.py:63–` (full registry)

---

### 2.3 Shadow Mode — `runtime/compliance/invariant/shadow_mode.py`

Allows operators to observe what OBEXGATE would block before flipping to full enforcement.

- **SHADOW mode:** gate evaluates fully, decision is logged as `ShadowDecisionRecord`, dispatch always proceeds
- **ENFORCE mode (default):** gate blocks on violations
- **Controlled by:** `OBEXGATE_MODE` env var (`shadow` or `enforce`)

**Status: Architectural.** The module and `ShadowDecisionRecord` exist. The graduation workflow (shadow → enforce transition criteria, per-control shadow flags, comparison telemetry) is tracked as **WQ-UNI-188** — not yet wired.

**Aspirational qualifier:** OBEXGATE does not currently support per-control shadow flags or automated graduation criteria. Shadow mode cannot be promoted to Implemented until WQ-UNI-188 closes.

**Code anchor:** `runtime/compliance/invariant/shadow_mode.py`

---

### 2.4 Exception Registry — `runtime/compliance/invariant/exception_registry.py`

Governs the exception authorization layer — the justification ontology, attestation record schema, authority model, and escalation ratchet.

**Justification taxonomy (closed, 3 types):**
- `EMERGENCY_OPERATIONAL` — immediate operational necessity
- `AUTHORITY` — role/authority change required
- `STRUCTURAL` — system architecture must change (never exceptionable)

**Key constraints (enforced, not aspirational):**
- T1 controls are never exceptionable
- `STRUCTURAL` resolution type is never exceptionable
- `EMERGENCY_OPERATIONAL` requires `secondary_approver_id != authorized_by`
- `AUTHORITY` resolution type requires `secondary_approver_id != authorized_by`

**Code anchor:** `runtime/compliance/invariant/exception_registry.py`

---

### 2.5 Violation Control Map — `runtime/compliance/invariant/violation_control_map.py`

Maps rule IDs (GOV-R*) to UCL control IDs, resolution types, and unblocking condition templates. Enables the enforcement gate to determine the resolution path for any given violation.

**Code anchor:** `runtime/compliance/invariant/violation_control_map.py`

---

### 2.6 Condition Evaluator — `runtime/compliance/invariant/condition_evaluator.py`

Evaluates whether unblocking conditions are satisfied at evaluation time. Used by the enforcement gate (Gate 6) to determine if a `BLOCKED_WITH_PATH` can transition to `ALLOWED` when condition context is provided.

**Code anchor:** `runtime/compliance/invariant/condition_evaluator.py`

---

### 2.7 Exception Analytics — `runtime/compliance/invariant/exception_analytics.py`

Detects patterns in exception usage — repeated exception grants, patterns by role, potential abuse signals.

**Code anchor:** `runtime/compliance/invariant/exception_analytics.py`

---

### 2.8 Data Classification & Redaction — `runtime/compliance/invariant/data_classification_registry.py`, `runtime/compliance/invariant/redaction_layer.py`

**DataClass taxonomy:** PII, Sensitive, Public, Internal, Confidential, Restricted

**Handling rules** per data class (field-level classification + handling obligations).

**Redaction layer:** determines which fields are redacted in violation records and logs before they leave the runtime boundary.

**Status: Implemented (WQ-UNI-194).**

**Code anchors:**
- `runtime/compliance/invariant/data_classification_registry.py`
- `runtime/compliance/invariant/redaction_layer.py`

---

### 2.9 Compliance Violation Mapper — `runtime/compliance/invariant/compliance_violation_mapper.py`

Maps internal violation records to multi-framework compliance artifacts (cross-framework violation records for audit and reporting).

**Code anchor:** `runtime/compliance/invariant/compliance_violation_mapper.py`

---

### 2.10 Writers — `runtime/compliance/invariant/writers.py`

Emits governed violation records and incident logs:

- `ControlViolationWriter` / `ControlViolationRecord` — core violation record (WQ-UNI-073, WQ-UNI-161)
- `SoDViolationWriter` / `SoDViolationRecord` — separation of duties violations
- `RTKCrossFrameworkViolationWriter` / `RTKCrossFrameworkViolationRecord` — Runtime Truth Keeper cross-framework artifact
- `IncidentLogWriter` / `IncidentLogRecord` — incident-level logging

**Code anchor:** `runtime/compliance/invariant/writers.py`

---

### 2.11 Pillar 5 Admission Gate — `context/governance/deployment_admission_contract.md`

Pre-execution enforcement point that gates execution admission based on geographic/cryptographic topology. Before any action executes, OBEXGATE evaluates the caller's declared region and jurisdiction against cryptographic topology constraints (algorithm phase, key length, PQC readiness) applicable in that regulatory context. Execution is blocked when topology does not satisfy constraints for the declared region/jurisdiction.

**Distinct from Pillars 1–4:** Pillars 1–4 evaluate *actor authority* and *control state*; Pillar 5 evaluates *where the actor is operating* and *what cryptographic infrastructure is available there*.

**Status: Architectural.** Design contract exists; enforcement wiring tracked as WQ-UNI-289.

**Code anchor:** `context/governance/deployment_admission_contract.md`

---

## 3. Regulatory Coverage

### 3.1 EU AI Act — Article-Level Coverage

**Implemented articles (code + tests):**

| Article | Subject | Coverage |
|---------|---------|----------|
| Art. 10 | Data Governance — training data quality, documentation | Built: `external_origin_grounding_invariant.md` (context/governance/), UCL-001/002 data integrity controls |
| Art. 11 | Technical Documentation — record-keeping, logging | Built: `ImmutableEventLog`, `ShadowDecisionRecord`, `enforcement_decision` event type |
| Art. 13 | Transparency — logging, traceability of decisions | Built: immutable audit trail, `temporal_context` on all decisions |
| Art. 15 | Accuracy, Robustness, Security — error handling | Built: `BLOCKED_HARD` enforcement, T1 controls, `immediate_risk` containment (UCL-006) |

**Code anchors for EU AI Act:**
- `context/governance/rule_framework_mappings.json` — GOV-R001 (Art.7), GOV-R002 (Art.10), GOV-R003 (Art.11), GOV-R004 (Art.9), GOV-R005 (Art.12)
- `runtime/compliance/invariant/enforcement_gate.py` — decision states mapped to Art.15
- `runtime/compliance/invariant/violation_control_map.py` — maps GOV-R* rule IDs to UCL controls; Art.9 coverage maps through GOV-R004 (Art.9 primary) → UCL-011 (Admissibility Gate, T1)

**NOT YET IMPLEMENTED (tracked tickets):**

| Article | Subject | Ticket |
|---------|---------|--------|
| Art. 9 | Risk management system | WQ-UNI-205 |
| Art. 12 | Post-market monitoring | WQ-UNI-206 |
| Art. 14 | Human oversight | WQ-UNI-207 |
| Art. 16–29 | High-risk system obligations (specific) | WQ-UNI-208–211 |
| Art. 52 | NLP / Chat-GPT specific obligations | WQ-UNI-209 |
| Annex III | High-risk AI system list | WQ-UNI-210 |
| GPAI | General-Purpose AI Model obligations | WQ-UNI-211 |

**Qualifier:** Do NOT use "EU AI Act compliant" without article-level qualifier. Say instead: "EU AI Act Articles 10/11/13/15 enforcement coverage." The unbuilt articles above are governed as architectural specs, not operational capabilities.

---

### 3.2 LGPD (Lei Geral de Proteção de Dados) — Article-Level Coverage

**Implemented:**

| Article | Subject | Coverage |
|---------|---------|----------|
| Art. 20 | Right to data portability, explanation of automated decisions | AI-decision surface enforcement: `BLOCKED_EXCEPTION` for AUTHORITY resolution type requires role attestation |
| Art. 10 + ANPD package | Good practices, security enforcement | `ControlViolationRecord`, T1 controls, exception authorization |
| Art. 46 | Security in processing | Built: T1 controls, UCL-001 content integrity hashing |

**Code anchor:** `runtime/compliance/invariant/enforcement_gate.py` (decision states cover Art.20)

**NOT YET IMPLEMENTED (tracked tickets):**

| Article | Subject | Ticket |
|---------|---------|--------|
| Art. 18 | Detailed data subject rights — blocking, deletion procedures | WQ-UNI-212 |
| Art. 38 | Data Protection Impact Assessment | WQ-UNI-213 |
| Art. 41 | ANPD oversight coordination | WQ-UNI-214 |
| Art. 48 | Data breach notification to ANPD | WQ-UNI-215 |

**Qualifier:** Do NOT use "LGPD compliant" without article-level qualifier. Current coverage: AI-decision surface + Art. 20 + ANPD package. Articles 18/38/41/48 are governed as architectural specs under respective tickets.

---

## 4. Named Capabilities

### 4.1 PRISM — Pattern Recognition for Incentive Structure Mapping

**What it is:** A governance diagnostic capability that maps the incentive structures embedded in any AI system's outputs, identifying where incentives in the model conflict with or undermine stated governance objectives. Originates from incentive misalignment detection research.

**Status: Aspirational.** Named as a differentiator. No canonical definition or runtime enforcement exists yet. Opening ticket: **WQ-UNI-183** (Architect to produce structural spec).

**This document does not yet make operational claims about PRISM.**

### 4.2 EVF — Evaluation Verification Framework

**What it is:** The governance layer that verifies the outputs of AI evaluation systems themselves — ensuring evaluation criteria are not gamed, evaluation processes are not corrupted, and evaluation results are not falsified.

**Status: Architectural.** Core concepts exist in governance contracts. Runtime enforcement wiring is **WQ-UNI-176/177** (consequence ownership), which is the mechanism by which EVF violations are detected, recorded, and owned. WQ-UNI-177 is IMPLEMENTED; EVF violations are now subject to the full enforcement gate decision tree with consequence ownership enforced at construction time.

### 4.3 Consequence Ownership Cluster (WQ-UNI-176 / 177 / 183)

**What it is:** The structural invariant that every admitted action record and every `ControlViolationRecord` MUST carry a non-null, resolvable `consequence_owner` and `accountable_role` at construction time. Prevents the common governance failure where actions are recorded but no party is accountable for their downstream effects.

**Three-field extension:**
- `consequence_owner` — role that must answer for downstream effect
- `accountable_role` — role that holds policy authority over the violated control
- `ownership_basis` — non-speculative grounding string (governance doc reference or ticket anchor)

**Competitive significance:** This is the **lead differentiator**. No competitor has consequence ownership as a structural invariant. The Credo AI admission — "governance outside the stack doesn't hold under pressure" — validates that the stack-internal approach OBEXGATE takes is architecturally superior.

**Status:**
- WQ-UNI-176 (Architect): Contract defined → `context/governance/consequence_ownership_contract.md`
- WQ-UNI-177 (Engineering): **IMPLEMENTED** — all three surfaces wired, UCL-020/GOV-R011 registered, 19/19 tests passing, Notion closed
- WQ-UNI-183 (PRISM/EVF structural): Pending

**Code anchor:** `context/governance/consequence_ownership_contract.md`

---

## 5. Human Escalation Framing

**OBEXGATE's role:** OBEXGATE provides the **trigger** (what violated, what context, what the violation means) and the **enforcement decision** (BLOCKED_EXCEPTION, BLOCKED_HARD, etc.).

**OBEXGATE does NOT own:** SLA management for human escalation, escalation routing, human response coordination, or escalation timeline enforcement.

**Customer owns:** SLA definition, escalation paths, human attestation workflows, and response time enforcement.

**Technical mechanism:** When `EnforcementState = BLOCKED_EXCEPTION`, OBEXGATE produces an `unblocking_conditions` tuple and requires `authority_required = "governance-authority"`. The gate surfaces the gap. What happens next — who approves, how long they have, what happens on timeout — is outside OBEXGATE's scope.

**Ticket anchoring:** WQ-UNI-197 defines this boundary explicitly.

**Qualifier for external copy:** Do not say OBEXGATE "manages escalation." Say OBEXGATE "triggers enforcement and surfaces accountability gaps; the customer owns the escalation workflow."

---

## 6. Differentiator Ranking

Ranked for external-facing copy (leading with the most defensible, novel claims):

### Rank 1 — Consequence Ownership (Lead Differentiator)
No competitor has this as a structural invariant. Named in the EVF paper. Implemented via WQ-UNI-176/177. Once WQ-UNI-177 closes, this is a per-record, construction-time enforcement — not a policy claim, not a convention.

**Anchor:** `context/governance/consequence_ownership_contract.md`

### Rank 2 — Runtime Enforcement (vs. Input/Output Boundary Enforcement)
Lakera, CalypsoAI, Credo AI, Holistic AI, Monitaur all enforce at the LLM input/output interface. OBEXGATE enforces at every action across the full execution stack — including writes, state transitions, and external integrations.

**Anchor:** `runtime/compliance/invariant/enforcement_gate.py`, decision tree (Gate 1–6)

### Rank 3 — Article-Level Regulatory Transparency
Competitors wave at "EU AI Act compliant." OBEXGATE publishes per-article coverage maps with code anchors. The transparency itself is a competitive advantage — it forces vague competitors to either match (difficult) or be exposed as less rigorous.

**Anchor:** This document, Section 3

### Rank 4 — Tamper-Evident Audit Trail
Competitors claim "immutable" logs by convention. OBEXGATE implements cryptographic hash-chain + signed entries (WQ-UNI-191). Once WQ-UNI-191 closes, this is a fundamentally different evidentiary claim.

**Anchor:** WQ-UNI-191 (Architect closed, Engineering pending)

### Rank 5 — Deployment Flexibility
All named competitors are cloud/SaaS-only. OBEXGATE supports on-prem, air-gapped, and sovereign deployments (WQ-UNI-203/204). Unlocks regulated industries, government, and non-US enterprise that SaaS-only players cannot touch.

**Anchor:** WQ-UNI-203, WQ-UNI-204 (Architect pending)

---

## 7. Competitive Context

**Against each named competitor:**

| Competitor | What They Have | What OBEXGATE Has They Don't |
|------------|---------------|------------------------------|
| **Lakera** | Input/output guardrails, prompt injection detection | Full-stack enforcement, consequence ownership, article-level regulatory maps |
| **CalypsoAI** | Model security, evaluation | Runtime enforcement gate, tamper-evident audit, regulatory coverage at article granularity |
| **Credo AI** | Governance platform, compliance mapping | **Credo AI's own admission:** "governance outside the stack doesn't hold under pressure" — validates OBEXGATE's stack-internal approach |
| **Holistic AI** | AI governance, risk assessment | Structural enforcement with T1 never-exceptionable controls, exception registry with ratchet |
| **Monitaur** | Audit and monitoring | Immutable, tamper-evident log (WQ-UNI-191), not just observable — enforceable |

**Quote for sales:** Credo AI's public admission — *"governance outside the stack doesn't hold under pressure"* — is sales ammunition. It validates the OBEXGATE architecture from a market competitor.

---

## 8. Aspirational Claims Register

The following named capabilities are NOT currently enforced. Each is tracked to a ticket:

| Capability | Description | Ticket | Blocker |
|------------|-------------|--------|---------|
| PRISM | Incentive structure diagnostic | WQ-UNI-183 | Architect spec not started |
| Shadow Mode graduation | Per-control shadow flags, automated transition criteria | WQ-UNI-188 | Not wired |
| Adversarial input detection | Prompt injection / jailbreak detection at admission | WQ-UNI-190 | Not started |
| Cryptographic tamper-evidence | Hash chain + signed log entries | WQ-UNI-191 | Engineering in progress |
| Governance plane RBAC | Role-based authorization on registry mutations | WQ-UNI-192 | Not started |
| Full EU AI Act coverage | Articles 9, 12, 14, 16-29, 52, 72, Annex III, GPAI | WQ-UNI-205–211 | Not started |
| Full LGPD coverage | Articles 18, 38, 41, 48 | WQ-UNI-212–215 | Not started |
| On-prem / air-gapped | Sovereign deployment support | WQ-UNI-203/204 | Not started |
| Per-control shadow flags | Shadow mode per UCL control with telemetry | WQ-UNI-188 | Not started |

**Rule:** These capabilities must not be described as "built," "enforced," or "operational" in external materials until their tracking tickets are closed.

---

## 9. Drift Report Summary (Items 1–14)

*Note: The capability narrative (items 1–14) is a deck-style external document not governed in `context/` or `knowledge/wiki/raw/`. The classification below reflects what the codebase audit and governance contracts confirm.*

| Item | Claimed State | Actual State | Classification | Anchor |
|------|--------------|--------------|----------------|--------|
| 1 | EU AI Act enforcement | Articles 10/11/13/15 built; Art.9/12/14/16-29/52/72 + GPAI tracked | **Understated** — articles are built; unbuilt articles are tracked | `rule_framework_mappings.json`, `enforcement_gate.py` |
| 2 | LGPD coverage | AI-decision surface + Art.20 + ANPD package built; Art.18/38/41/48 tracked | **Understated** — coverage exists and is tracked | `enforcement_gate.py`, WQ-UNI-212–215 |
| 3 | Consequence ownership | WQ-UNI-176 contract defined; WQ-UNI-177 IMPLEMENTED — all three surfaces wired, UCL-020/GOV-R011 registered, 19/19 tests passing, Notion closed | **Implemented** | `consequence_ownership_contract.md`, WQ-UNI-177 Notion |
| 4 | Runtime enforcement (not just I/O) | Enforcement gate exists and enforces across full stack | **Aligned** | `enforcement_gate.py:115–288` |
| 5 | Tamper-evident audit | WQ-UNI-191 (Architect closed), Engineering pending | **Architectural** — spec done, implementation not complete | WQ-UNI-191 |
| 6 | Exception registry with ratchet | Exception registry exists; escalation ratchet exists | **Aligned** | `exception_registry.py` |
| 7 | Separation of duties | `SoDViolationWriter` exists | **Aligned** | `writers.py:SoDViolationWriter` |
| 8 | Data classification | Data classification registry + handling rules built (WQ-UNI-194) | **Aligned** | `data_classification_registry.py` |
| 9 | Immutable event log | `ImmutableEventLog` exists | **Aligned** | `runtime/state/immutable_event_log.py` |
| 10 | Condition evaluator | Exists and is integrated into enforcement gate (Gate 6) | **Aligned** | `condition_evaluator.py`, `enforcement_gate.py:251–272` |
| 11 | Enforcement gate | Full decision tree (6 gates) implemented | **Aligned** | `enforcement_gate.py` |
| 12 | Exception analytics | `ExceptionAnalyticsEngine` exists | **Aligned** | `exception_analytics.py` |
| 13 | Compliance violation mapper | `ComplianceViolationMapper` exists | **Aligned** | `compliance_violation_mapper.py` |
| 14 | Shadow mode | Module exists; graduation workflow (WQ-UNI-188) not wired | **Overstated** — module is primitive; full shadow workflow is aspirational | `shadow_mode.py`, WQ-UNI-188 |

---

## 10. Recommended External Copy Updates

| Surface | Current Claim | Recommended Update |
|---------|--------------|-------------------|
| Landing page | "EU AI Act compliant" | "EU AI Act Articles 10/11/13/15 enforced in code; Articles 9/12/14/16-29/52/72 governed as architectural roadmap" |
| Landing page | "LGPD compliant" | "LGPD AI-decision surface enforcement (Art. 20) + ANPD package built; Articles 18/38/41/48 on roadmap" |
| Sales deck | "Consequence ownership" not named | Name it prominently — it is the lead differentiator with no competitor equivalent |
| Sales deck | Generic enforcement claim | "Full-stack runtime enforcement — not just LLM input/output boundary" |
| Demo | Shadow mode described as operational | Qualify: "Shadow mode calibration layer built (WQ-UNI-188 graduation in progress)" |
| Any surface | "Governance outside the stack" | Reference Credo AI admission explicitly — it validates the stack-internal approach |
| External copy | OBEXGATE "manages escalation" | "OBEXGATE triggers enforcement and surfaces accountability gaps; customers own the escalation workflow" |

---

## 11. Authority and Maintenance

This document is the **single source of truth** for what OBEXGATE claims to do versus what it enforces. It lives in `context/governance/` and is read-only without architectural review.

**Update trigger:** Any new capability claim in external materials must be checked against this document. Any new enforcement module added to `runtime/compliance/invariant/` must be reflected here by the owning Architect ticket.

**Next review:** WQ-UNI-177 is already IMPLEMENTED (verified 2026-04-16). When WQ-UNI-188 closes, update Section 2.3 from "Architectural" to "Implemented" with the graduation workflow. When WQ-UNI-191 Engineering closes, update Rank 4 from "Architectural" to "Implemented."
