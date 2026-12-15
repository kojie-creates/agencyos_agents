# EVF Consequence Ownership Bridge

**WQ Reference:** WQ-UNI-274
**Status:** Canonical design record
**Date:** 2026-04-18
**Owner:** Engineering

---

## Governing Rule

> WQ-UNI-238b is the authoritative IP lineage for OBEXGATE. WQ-UNI-176 is the ratified consequence ownership contract. This page documents the intellectual bridge between the EVF academic paper framework and the WQ-UNI-176 consequence ownership model, connecting both to the SITG triplet / violation tracking system.

---

## 1. Purpose

This page maps the concepts introduced in the EVF (Evidence Verification Framework) academic paper to their consequence ownership equivalents in WQ-UNI-176. It serves as the canonical reference for external materials (e.g., [competitor]) that need to understand how EVF field concepts connect to the OBEXGATE consequence ownership contract.

---

## 2. IP Lineage Chain (Authoritative)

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

**Authority:** `knowledge/wiki/canonical/ip_lineage_evf_to_obexgate.md` (WQ-UNI-238b)

---

## 3. EVF Paper Framework to Consequence Ownership Mapping

### 3.1 Core Concept Mappings

| EVF Paper Concept | WQ-UNI-176 Equivalent | Notes |
|---|---|---|
| `consequence_owner` field | `consequence_owner` in WQ-UNI-176 §1.1 | Binding responsibility, not attribution. The role that answers for downstream effect. |
| `accountability_role` | `accountable_role` in WQ-UNI-176 §1.2 | Governance-plane counterparty. The role whose governance surface was breached. |
| Immutable event log | `ImmutableEventLog` (runtime) | WQ-UNI-176 emit/consume table governs what is emitted and when. |
| Evidence submission criteria | EVF intake schema (`runtime/evf/schema.py`) | WQ-UNI-121 formalization. Defines completeness criteria for intake. |
| Verification artifact catalog | Admissibility schema (`context/governance/admissibility_schema.md`) | Evidence completeness criteria for admissibility evaluation. |

### 3.2 Bridge Points: EVF to WQ-UNI-176

| Bridge Point | Source | Target | Nature |
|---|---|---|---|
| Consequence owner binding | EVF paper §3 | WQ-UNI-176 §3 | Intellectual foundation — consequence ownership as first-class invariant |
| Speculative language prohibition | EVF paper §4 | WQ-UNI-176 §1.3 / WQ-UNI-177 | Runtime enforcement of non-speculative grounding |
| Mutation audit requirement | EVF paper (Invariant 4) | WQ-UNI-176 emit/consume / ImmutableEventLog | Every mutation emits to audit trail |
| Violation tier mapping | EVF paper | WQ-UNI-183 §4 (`_CRITICALITY_TO_VIOLATION_TIER`) | Tiered enforcement from paper tiers to UCL tier system |
| Evidence admissibility | EVF paper | `EVFSubmissionEngine` / `EVFSubmissionValidator` | Intake-time validation gates |

### 3.3 EVF Field Model to WQ-UNI-176 Field Model

The EVF paper introduces a field-based evidence model. WQ-UNI-176 extends this with the consequence ownership triplet:

```
EVF Field Model:
  submission_id → maps to → submission context
  submitted_by  → maps to → actor identity (actor_id)
  domain       → maps to → governance domain (EVFDomain)
  fields[]     → maps to → evidence bindings per field

WQ-UNI-176 adds to every submitted action:
  consequence_owner   ← the role that owns the downstream consequence
  accountable_role    ← the role that owns the governance surface breached
  ownership_basis     ← non-speculative citation grounding the ownership claim
```

---

## 4. EVF Paper Invariants Mapped to WQ-UNI-176

| EVF Invariant | WQ-UNI-176 Enforcement | Code Anchor |
|---|---|---|
| Invariant 1: Null consequence owner is a failure | `UNCONSTRUCTABLE_UNOWNED_VIOLATION` at `ControlViolationRecord.__post_init__` | `runtime/compliance/control_violation_writer.py` |
| Invariant 2: Speculative language rejected | `ownership_basis` validation rejects derived/inferred/assumed/presumed | `runtime/compliance/invariant/exception_registry.py:_SPECULATIVE_PATTERNS` |
| Invariant 3: Binding responsibility not attribution | `consequence_owner != actor_id` (distinct semantics) | WQ-UNI-176 §1.1 |
| Invariant 4: Every mutation is audited | Every violation emits to `ImmutableEventLog` | `runtime/state/immutable_event_log.py` |
| Invariant 5: Fail-closed on detection failure | `detection_failure` → `BLOCKED_HARD` for Tier-1 | `runtime/compliance/invariant/enforcement_gate.py` |

---

## 5. Runtime Instantiation Map

The EVF intake pipeline is the runtime instantiation of EVF paper concepts:

| EVF Paper Concept | Runtime File | Implementation |
|---|---|---|
| EVF Submission Schema | `runtime/evf/schema.py` | `EVFSubmission`, `EVFField`, `EVFSchemaEngine` |
| Evidence Binding | `runtime/evf/evidence_binding.py` | `EvidenceBinder`, completeness checking |
| Field Validation | `runtime/evf/field_validator.py` | `EVFFieldValidator`, `EVFValidationResult` |
| Submission Validation | `runtime/evf/submission_validator.py` | `EVFSubmissionEngine.submit()`, `EVFSubmissionEngine.validate_submission()` |
| Failure Classification | `runtime/evf/failure_classifier.py` | `EVFFailureClassifier`, `EVFFailureRecord` |
| Adversarial Capture | `runtime/evf/adversarial_capture.py` | `EVFAdversarialCaptureEngine`, replay/stuffing detection |

The WQ-UNI-176 consequence ownership contract is the runtime anchor for the EVF paper's binding responsibility concept:

| WQ-UNI-176 Contract | Runtime File | Implementation |
|---|---|---|
| `consequence_owner` field on violations | `runtime/compliance/control_violation_writer.py` | `ControlViolationRecord.consequence_owner` (§1.1) |
| `accountable_role` field on violations | `runtime/compliance/control_violation_writer.py` | `ControlViolationRecord.accountable_role` (§1.2) |
| `ownership_basis` field on violations | `runtime/compliance/control_violation_writer.py` | `ControlViolationRecord.ownership_basis` (§1.3) |
| Speculative language rejection | `runtime/compliance/control_violation_writer.py` | `_is_speculative()` check |
| Exception registry with ownership | `runtime/compliance/invariant/exception_registry.py` | `ExceptionRegistry.register()` |
| Enforcement gate decisions | `runtime/compliance/invariant/enforcement_gate.py` | `EnforcementGate.evaluate()`, `EnforcementDecision` |
| Immutable audit log | `runtime/state/immutable_event_log.py` | `ImmutableEventLog.emit()`, `ImmutableEventLog.consume()` |

---

## 6. Cross-References

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-238b | Existing IP lineage — authoritative reference for EVF→OBEXGATE chain |
| WQ-UNI-176 | Ratified consequence ownership contract — SITG triplet system |
| WQ-UNI-177 | Exception registry — implements WQ-UNI-176 |
| WQ-UNI-183 | Enforcement gate — implements WQ-UNI-176 |
| WQ-UNI-121 | EVF unified design — formalizes EVF intake schema |
| WQ-UNI-274 | This page — EVF→WQ-UNI-176 bridge documentation |

---

## Authority

This document is the canonical bridge reference connecting the EVF paper framework to the WQ-UNI-176 consequence ownership contract. It is owned by Engineering and maintained as part of the WQ-UNI-274 documentation task.

No changes to this document may be made without a new WQ item.
