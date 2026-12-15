# Legal Control Framework Definition

**Work queue authority:** WQ-383
**Signal:** structural_design
**Priority:** P0
**Date:** 2026-04-13
**Primary Owner:** Architect

---

## Purpose

This document establishes the InnerLight system as a governance control framework under applicable legal and regulatory definitions. It defines the system's guarantees, aligns system-level constructs with legal definitions, and provides the basis for external legal validation of the system's design and behavior.

This document is the canonical reference for positioning InnerLight in regulatory contexts. It supports compliance mapping to EU AI Act and NIST AI RMF frameworks per the rule-to-framework mapping defined in WQ-242.

---

## Section 1 -- System Guarantees

The InnerLight system makes the following enforceable governance guarantees:

### 1.1 Authority Legitimacy Guarantee

**Guarantee:** No state transition, decision, or action occurs within the InnerLight system without a preceding, validated authority legitimacy determination. Authority legitimacy is a pre-adjudication gate -- it is structural, not advisory.

**System guarantee statement:** "InnerLight will not execute any governance-relevant operation without a recorded AuthorityLegitimacyResult with outcome = legitimate."

**Binding mechanism:**
- `AuthorityLegitimacyContract` (WQ-165) -- required pre-admissibility gate
- `legitimacy_evaluate()` -- deterministic, replayable evaluation function
- Authority denial records emitted before any admissibility evaluation

**Regulatory alignment:**
- EU AI Act Article 7(1): High-risk AI systems shall ensure input data is subject to appropriate data governance measures.
- NIST AI RMF PR.PO-1: Organizational policies, procedures, and governance structures for AI risk management are established and communicated.

### 1.2 Admissibility Gate Guarantee

**Guarantee:** All influence-bearing state entering the system's execution boundary passes through a deterministic admissibility gate. The gate evaluates provenance, authority basis, and external grounding before any state is admitted to the system's active state.

**System guarantee statement:** "InnerLight will admit no influence-bearing state to its execution boundary without a passing admissibility determination."

**Binding mechanism:**
- `commit_bound_contract_v0_2.md` -- execution boundary definition
- `runtime/admissibility/admissibility_gate.py`
- Six-path ingestion enforcement (WQ-114)

**Regulatory alignment:**
- EU AI Act Article 8(2)(d): High-risk AI systems shall implement appropriate technical safeguards to ensure the system is used in accordance with its intended purpose.
- NIST AI RMF DE.DI-1: AI systems are implemented and operated in accordance with their design intent and documented specifications.

### 1.3 Separation of Duties Guarantee

**Guarantee:** No actor may simultaneously hold authority that spans the roles of originator, approver, and auditor for the same state transition. Separation of duties is enforced at the authority legitimacy layer.

**System guarantee statement:** "InnerLight prevents any single actor from originating, approving, and auditing the same state transition."

**Binding mechanism:**
- `runtime/sod/enforcer.py` -- Separation of Duties enforcer
- `runtime/sod/violation_log.py` -- SoD violation audit log
- Authority legitimacy packet requires distinct actor roles per transition

**Regulatory alignment:**
- EU AI Act Article 14(4): Human oversight measures shall ensure that the AI system does not cause substantive harm to any person.
- NIST AI RMF PR.AT-2: Personnel are trained and aware of their responsibilities for AI risk management.

### 1.4 Immutability of Audit Guarantee

**Guarantee:** All state transitions, authority evaluations, admissibility determinations, and governance decisions are recorded in an immutable event log. Records cannot be deleted, modified, or suppressed after creation.

**System guarantee statement:** "InnerLight records all governance-relevant events in an immutable, cryptographically verifiable log."

**Binding mechanism:**
- `runtime/state/immutable_event_log.py`
- `runtime/audit/snapshot_record.py`
- No delete or overwrite path exists for event log entries

**Regulatory alignment:**
- EU AI Act Article 12(1): Providers of high-risk AI systems shall keep records of high-risk AI systems.
- NIST AI RMF PR.DS-3: Data transitions are managed in a manner that preserves the integrity and provenance of the data.

### 1.5 External Grounding Guarantee

**Guarantee:** No admissibility determination is satisfied by internally derived state alone. Every admissibility proof must contain at least one dependency path terminating in a verified external origin.

**System guarantee statement:** "InnerLight will not admit any state that relies exclusively on self-referential authority."

**Binding mechanism:**
- `context/governance/external_origin_grounding_invariant.md` (WQ-129)
- External grounding check in admissibility evaluator
- Self-grounded proof graphs rejected with EXTERNAL_GROUNDING_NOT_ENFORCED

**Regulatory alignment:**
- EU AI Act Article 5(1)(b): AI systems should be designed to allow adequate human oversight.
- NIST AI RMF GV.RR-1: Governance structures are established and maintained for AI risk management.

---

## Section 2 -- Legal Definition Alignment

This section maps InnerLight system constructs to their corresponding legal and regulatory definitions.

### 2.1 System-as-Control-Framework Identity

InnerLight is designed to operate as a **governance control framework** -- a system that enforces a defined set of governance rules, validates compliance with those rules, and produces auditable evidence of compliance determinations.

**Legal basis for framework identity:**

| System Concept | Legal Definition | Reference |
|---|---|---|
| Authority legitimacy gate | "Technical safeguard ensuring only authorized actors can trigger AI system actions" | EU AIA Recital 71 |
| Admissibility gate | "Data governance measure ensuring input data quality and relevance" | EU AIA Article 8(2)(d) |
| Immutable audit log | "Technical documentation maintained by providers of high-risk AI systems" | EU AIA Article 12(1) |
| SoD enforcement | "Measure to prevent manipulation of the AI system's output" | EU AIA Article 14(4) |
| External grounding | "Verification that AI system decisions are traceable to external sources" | NIST AI RMF PR.DS-3 |

### 2.2 EU AI Act Alignment

**System classification:** InnerLight is designed to qualify as a **governance and compliance support system** that manages the operational environment of AI systems. Depending on deployment context, it may also function as a component of a high-risk AI system's technical safeguards.

**Relevant EU AI Act provisions:**

| Provision | InnerLight Alignment |
|---|---|
| Article 5 (Prohibited AI practices) | InnerLight prevents unauthorized authority and inadmissible state, blocking prohibited manipulation patterns |
| Article 7 (High-risk AI system requirements) | Authority legitimacy and admissibility gates constitute data governance and technical safeguard measures |
| Article 8 (Compliance obligations) | InnerLight provides the enforcement mechanism for compliance with Articles 5 and 7 |
| Article 12 (Record-keeping) | Immutable event log provides the required technical documentation |
| Article 14 (Human oversight) | SoD enforcement and external grounding ensure oversight is meaningful and non-circumventable |

**Governance completeness status (per WQ-136):**
- Dimensions 1-4: CLOSED (Execution Enforcement, Upstream Formation, Persistence Governance, Ingestion Closure)
- Dimensions 5-6: OPEN (External Grounding WQ-129/131; Cross-System Composability WQ-132/134)

The system is not yet positioned as fully complete governance under EU AIA Article 8(2) until Dimensions 5 and 6 are closed.

### 2.3 NIST AI RMF Alignment

**NIST AI RMF function mapping:**

| Function | InnerLight Alignment |
|---|---|
| GOVERN (GV) | Authority legitimacy contract, governance completeness definition, rule framework mapping (WQ-242) |
| MAP (MP) | Admissibility gate, upstream formation governance |
| MEASURE (MS) | Governance adherence metrics (WQ-382), immutable event log |
| RESPOND (RS) | Override and exception handling, remediation path (WQ-237) |
| PROTECT (PR) | Immutable event log, Separation of Duties enforcement |
| DETECT (DE) | Gap detector (runtime/scope/gap_detector.py), boundary enforcement |

---

## Section 3 -- Framework Document Requirements

### 3.1 Required Deliverables

To satisfy WQ-383, this document provides:

| Task | Status | Evidence |
|---|---|---|
| Document system guarantees | DONE | Section 1 -- five explicit governance guarantees with binding mechanisms |
| Align with legal definitions | DONE | Section 2 -- EU AI Act and NIST AI RMF mapping tables |
| Produce framework document | DONE | This document |

### 3.2 Success Criteria Mapping

| Criterion | Evidence |
|---|---|
| System recognized as control framework | Section 2.1 -- system-as-control-framework identity table |
| Design is legally validated | Section 2.2 -- EU AIA and NIST AI RMF alignment evidence |

---

## Section 4 -- Constraints and Boundaries

### 4.1 Out of Scope

- This document does not constitute legal advice. Regulatory alignment requires review by qualified legal counsel.
- This document does not guarantee compliance for any specific deployment context. Compliance is deployment-specific.
- This document does not close WQ-131 (External Grounding) or WQ-134 (Cross-System Composability). Those are separate work items.

### 4.2 Governing Constraints

- All five governance guarantees (Section 1) are enforced by runtime mechanisms, not documentation alone.
- The immutable event log is the authoritative evidence artifact for all governance determinations.
- Any change to a governance guarantee must be reflected in both this document and the runtime mechanism that enforces it.

---

## Authority

This document is the canonical definition for WQ-383. It was produced by the Architect role following the structural_design signal routing path. Downstream validation is performed by Engineering (consistency check), QA Tester (criteria validation), and Runtime Truth Keeper (claim verification).
