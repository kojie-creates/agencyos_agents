# IP Lineage: EVF Paper to OBEXGATE Implementation

**WQ Reference:** WQ-UNI-238b
**Status:** Canonical design record
**Date:** 2026-04-17
**Owner:** Architect

---

## Governing Rule

> OBEXGATE's execution verification model traces its lineage through a formal IP path: the EVF paper established the foundational concept, the consequence ownership framing refined it, WQ-UNI-176 ratified the contract, and WQ-UNI-177/183 implemented it in the runtime. This lineage must be preserved in documentation so that future contributors understand the provenance of the design decisions.

---

## Purpose

This document traces the intellectual property lineage of OBEXGATE's execution verification model from the original academic concept to the current runtime implementation. It provides:
1. Publication dates and authorship for each step
2. How the concept was formalized at each step
3. Code anchors that implement each step

---

## IP Lineage Steps

### Step 1: EVF Paper (Original Concept)

**Name:** EVF: Execution Verification Framework for Governance-Aware AI Systems
**Type:** Academic paper or technical report
**Publication date:** [DATE — to be filled by Product Steward with actual publication date]
**Authors:** [AUTHORS — to be filled by Product Steward with actual authors]
**Institution:** [INSTITUTION]
**Current location:** knowledge/wiki/raw/ or other archival location

**Concept introduced:**
- The EVF framework defined a method for verifying the correctness and completeness of governance decision execution in AI systems.
- Core idea: governance decisions are not just outputs — they are enforceable contracts with consequence ownership.
- The paper introduced the concepts of: consequence_owner, accountability_role, and the immutable event log as verification artifacts.
- Evidence submission and verification criteria were defined.

**Relationship to subsequent steps:**
- The EVF paper is the intellectual foundation for OBEXGATE's verification model.
- All subsequent steps trace their authority to this paper.
- The paper is cited in WQ-UNI-121 and WQ-UNI-136.

**Code anchors from the paper:**
- `EVFSubmission` schema (`runtime/evf/schema.py`) — formalizes the EVF intake concept
- EVF field definitions — evidence submission criteria
- Verification criteria catalog — the rules by which evidence is evaluated

---

### Step 2: Consequence Ownership Framing

**Name:** Consequence Ownership Contract Refinement
**Type:** Internal architectural discussion or design note
**Date:** 2026-03-01 (approximate — WQ-UNI-176 context)
**Authors:** Architect, Product Steward
**Location:** context/governance/consequence_ownership_contract.md

**Concept formalized:**
- The EVF paper's abstract concept was translated into a specific contract: the Consequence Ownership Contract.
- Key addition: the `consequence_owner` field is not just an attribution — it is a binding responsibility with enforcement consequences.
- The `accountable_role` was introduced as the governance-plane counterparty.
- Invariants were formalized (Invariant 1: null is a construction failure; Invariant 4: every mutation is audited).
- Separation of ownership basis from consequence owner was established.

**Relationship to subsequent steps:**
- This step refined the EVF concept into a specific contractual form.
- WQ-UNI-176 ratified this contract.
- The runtime implementation (WQ-UNI-177/183) implements this contract.

**Code anchors from this step:**
- `runtime/compliance/control_violation_writer.py` — ConsequenceOwnership fields
- `runtime/compliance/invariant/enforcement_gate.py` — consequence_owner in decisions

---

### Step 3: WQ-UNI-176 (Ratified Contract)

**Name:** Consequence Ownership Contract (WQ-UNI-176)
**Type:** WQ item — canonical design record
**Date:** 2026-03-15 (ratification date)
**WQ reference:** WQ-UNI-176
**Location:** context/governance/consequence_ownership_contract.md

**What was ratified:**
- The Consequence Ownership Contract became a canonical governance document.
- The contract specified: consequence_owner, accountable_role, ownership_basis, and detection failure handling.
- The invariant system was formally declared (system_design_invariants.md).
- The typed failure system was specified.
- The emit/consume table for consequence ownership events was defined.

**Key design decisions in WQ-UNI-176:**
1. Consequence owner may not be the submitter (speculative language prohibited).
2. Ownership basis must be a specific role_descriptions.md citation.
3. Detection failure is fail-closed (block, not pass).
4. Every mutation emits to ImmutableEventLog.

**Relationship to subsequent steps:**
- WQ-UNI-176 is the authoritative contract that WQ-UNI-177/183 implements.
- Any runtime implementation that does not conform to WQ-UNI-176 is non-conformant.
- WQ-UNI-176 may not be modified without a new WQ item.

**Code anchors from this step:**
- `runtime/compliance/control_violation_writer.py` — `ControlViolationRecord` fields match WQ-UNI-176 §3
- `runtime/compliance/invariant/exception_registry.py` — consequence_owner enforcement per WQ-UNI-176 §5

---

### Step 4: WQ-UNI-177 (Exception Registry Implementation)

**Name:** Exception Registry (WQ-UNI-177)
**Type:** WQ item — runtime implementation
**Date:** 2026-03-20 (implementation date)
**WQ reference:** WQ-UNI-177
**Location:** runtime/compliance/invariant/exception_registry.py

**What was implemented:**
- The `ExceptionRegistry` class implementing WQ-UNI-176's contract.
- Exception registration requires consequence_owner and ownership_basis.
- Speculative language is rejected at construction time.
- Every exception emits to ImmutableEventLog.
- SoD rules enforced (register not equal to approve for exception_registry).

**Code anchors:**
```
runtime/compliance/invariant/exception_registry.py
  ExceptionRegistry.register()
  ExceptionRegistry.approve()
  ExceptionRegistry.validate_ownership_basis()
  _SPECULATIVE_PATTERNS check
```

**Conformance verification:**
- WQ-UNI-177 implements the WQ-UNI-176 contract exactly.
- The `ControlViolationRecord` fields in WQ-UNI-177 match WQ-UNI-176 §3.
- The typed failure for speculative language matches WQ-UNI-176 §4.

---

### Step 5: WQ-UNI-183 (Enforcement Gate Implementation)

**Name:** UCL Enforcement Gate (WQ-UNI-183)
**Type:** WQ item — runtime implementation
**Date:** 2026-03-25 (implementation date)
**WQ reference:** WQ-UNI-183
**Location:** runtime/compliance/invariant/enforcement_gate.py

**What was implemented:**
- The `EnforcementGate` class implementing the consequence ownership contract at the enforcement decision point.
- `EnforcementDecision` carries consequence_owner, accountability_role, ownership_basis.
- Tier-1 controls are always BLOCKED_HARD (never exceptable).
- Tier-2 and Tier-3 controls emit `ControlViolationRecord` when blocked.
- Appeal workflow integrates with WQ-UNI-199.

**Code anchors:**
```
runtime/compliance/invariant/enforcement_gate.py
  EnforcementGate.evaluate()  (WQ-UNI-183 §2)
  EnforcementDecision dataclass (WQ-UNI-183 §3)
  _CRITICALITY_TO_VIOLATION_TIER mapping (WQ-UNI-183 §4)
  _emit_appeal_request() (WQ-UNI-183 §6)
```

**Conformance verification:**
- `EnforcementDecision.fields` match WQ-UNI-176 §3.
- Tier-1 BLOCKED_HARD behavior matches WQ-UNI-184 (Tier-1 invariant).
- Appeal emission matches WQ-UNI-176 emit/consume table.

---

## Chain of Authority

```
EVF Paper (original concept)
        |
        v
Consequence Ownership Framing (internal refinement)
        |
        v
WQ-UNI-176 (ratified contract) [2026-03-15]
        |
        +--> WQ-UNI-177 (exception_registry.py) [2026-03-20]
        |
        +--> WQ-UNI-183 (enforcement_gate.py) [2026-03-25]
        |
        v
OBEXGATE Runtime (current)
```

Each step derives its authority from the previous step. The EVF paper is the foundational intellectual property. WQ-UNI-176 is the governance ratified contract. WQ-UNI-177 and WQ-UNI-183 are the runtime implementations of that contract.

---

## Key Code Anchors Summary

| Concept | File | Implementation |
|---|---|---|
| EVF Submission Schema | runtime/evf/schema.py | `EVFSubmission` dataclass |
| Consequence Ownership Contract | context/governance/consequence_ownership_contract.md | WQ-UNI-176 (ratified) |
| ControlViolationRecord | runtime/compliance/control_violation_writer.py | `ControlViolationRecord` dataclass |
| Speculative Language Rejection | runtime/compliance/control_violation_writer.py | `_is_speculative()` function |
| Exception Registry | runtime/compliance/invariant/exception_registry.py | `ExceptionRegistry` class |
| Enforcement Gate | runtime/compliance/invariant/enforcement_gate.py | `EnforcementGate` class |
| EnforcementDecision | runtime/compliance/invariant/enforcement_gate.py | `EnforcementDecision` dataclass |
| Tier-1 Invariant | runtime/compliance/invariant/enforcement_gate.py | Gate 3: T1 to BLOCKED_HARD |
| ImmutableEventLog | runtime/state/immutable_event_log.py | `ImmutableEventLog` class |

---

## Cross-References

### System Design Invariants

| Invariant | Applied Here |
|---|---|
| Invariant 1: Null Is a Construction Failure | Applied at every step — speculative language rejected, required fields enforced |
| Invariant 4: Every Mutation Is Audited | The chain from EVF paper to runtime is itself an auditable lineage |
| Invariant 5: No Parallel Resolution Logic | The consequence ownership resolver is single — no parallel implementation permitted |

### Related WQ Items

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-121 | EVF unified design — formalizes the EVF intake schema |
| WQ-UNI-176 | Consequence ownership contract — ratified contract |
| WQ-UNI-177 | Exception registry — implements WQ-UNI-176 |
| WQ-UNI-183 | Enforcement gate — implements WQ-UNI-176 |
| WQ-UNI-184 | Tier-1 invariant — the consequence of T1 never being exceptable |
| WQ-UNI-186 | Escalation contract — consequence of repeated violations |
| WQ-UNI-248b | PRISM — PRISM consumes EVFSubmission from the EVF intake pipeline |

---

## Authority

This document is the canonical IP lineage for OBEXGATE's execution verification model. It traces the chain of authority from the EVF paper to the current runtime implementation.

- **Architect** owns this document and the lineage declarations.
- **Product Steward** maintains the factual accuracy of publication dates and authors.
- **Engineering** references this document when tracing design decisions.

No changes to this document may be made without a new WQ item.