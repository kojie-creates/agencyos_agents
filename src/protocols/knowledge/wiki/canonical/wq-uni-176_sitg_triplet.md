# WQ-UNI-176 SITG Triplet Reference

**WQ Reference:** WQ-UNI-176
**Status:** Canonical design record
**Date:** 2026-04-18
**Owner:** Engineering

---

## Governing Rule

> WQ-UNI-176 is the ratified consequence ownership contract. It defines the SITG triplet (Subject-Instrument-Target) as the violation tracking system. This page documents WQ-UNI-176 as the SITG triplet implementation for violation tracking, serving as the canonical reference for external materials (e.g., [competitor]) that need to understand OBEXGATE's consequence ownership system.

---

## 1. Overview

WQ-UNI-176 (ratified 2026-03-15) established consequence ownership as a first-class, constructable invariant on every admitted action and every `ControlViolationRecord`. The contract introduces the SITG triplet as the structural framework for violation tracking.

---

## 2. SITG Triplet Defined

The SITG triplet is the three-part structure that makes every violation self-describing:

| Element | WQ-UNI-176 Field | Definition | Who It Answers |
|---|---|---|---|
| **Subject** | `consequence_owner` | The named role that holds the consequence — remediation, containment, disclosure, rollback decisions | "Who answers for what happened?" |
| **Instrument** | `ownership_basis` | The non-speculative citation grounding the claim — must cite a concrete governance document or registered binding | "What gives this role authority over this consequence?" |
| **Target** | `detection_failure` handling | Fail-closed behavior when detection itself fails — the system does not pass a violation it cannot detect | "What happens when we cannot detect the violation?" |

### 2.1 SITG Triplet and Violation Tracking Role

The SITG triplet maps to violation tracking as follows:

| SITG Element | WQ-UNI-176 Field | Violation Tracking Role |
|---|---|---|
| Subject | `consequence_owner` | Named accountable party — the role that must act on the consequence |
| Instrument | `ownership_basis` | Citation that grounds authority — prevents speculative or self-attributed ownership |
| Target | `detection_failure` | Fail-closed behavior — when detection fails, the gate blocks rather than passes |

---

## 3. The Three Ownership Fields

### 3.1 `consequence_owner` — Subject

```
consequence_owner: str   # required, non-empty
```

- **Type:** `str` (role name)
- **Semantics:** The role that must answer for the downstream effect of the violation.
- **Distinct from `actor_id`:** `actor_id` denotes causation (who did it). `consequence_owner` denotes responsibility (who answers for it).
- **Distinct from `submitter`:** The submitter of an action is never automatically its consequence owner.
- **Validation:** MUST resolve to a role defined in `knowledge/wiki/raw/role_descriptions.md`.
- **Null handling:** Empty, `None`, whitespace-only, or unresolvable → `UNCONSTRUCTABLE_UNOWNED_VIOLATION` construction failure.

### 3.2 `accountable_role` — Governance Surface Owner

```
accountable_role: str   # required, non-empty
```

- **Type:** `str` (role name)
- **Semantics:** The role that holds **policy authority** over the control that was violated.
- **Question answered:** "Whose governance surface did this breach?"
- **Distinct from `consequence_owner`:** The consequence owner cleans up. The accountable role answers for the surface.
- **Collapse rule:** When both are the same role, both fields MUST be passed explicitly with the same value — no auto-collapse.
- **Null handling:** Same as `consequence_owner` — construction failure.

### 3.3 `ownership_basis` — Instrument

```
ownership_basis: str   # required, non-empty, non-speculative
```

- **Type:** `str`
- **Semantics:** Why these roles own this record — the grounding citation.
- **Accepted forms:**
  - Reference to a governance document (e.g., `"role_descriptions.md: Engineering §Owns — implementation"`)
  - Reference to an admitted work item's `primary_owner` (e.g., `"WQ-UNI-174: primary_owner=Engineering"`)
  - Reference to a registered integration binding (e.g., `"external_action_hold registration: integration_id=art10_writer"`)
- **Rejected forms (construction failure):** speculative language — `"derived from"`, `"inferred"`, `"assumed"`, `"likely"`, `"presumed"`, `"probably"`, `"default owner"`, `"fallback"`, `"submitter"` (bare token), empty string.

---

## 4. Violation Tracking System Components

The violation tracking system (WQ-UNI-176 + WQ-UNI-177 + WQ-UNI-183) produces three record types:

### 4.1 `ControlViolationRecord`

Emitted for every Tier-2/Tier-3 enforcement action that is blocked.

```
ControlViolationRecord(
    control_id: str,
    rule_id: str,
    actor_id: str,
    consequence_owner: str,    # SITG Subject
    accountable_role: str,     # Governance surface owner
    ownership_basis: str,      # SITG Instrument
    blocked: bool,
    ...
)
```

**Authority:** `runtime/compliance/control_violation_writer.py:40`

### 4.2 `ExceptionRecord`

Created for every approved exception. Carries `consequence_owner` bound to the exception.

**Authority:** `runtime/compliance/invariant/exception_registry.py`

### 4.3 `EnforcementDecision`

Produced by the enforcement gate for every evaluation. Carries all three ownership fields.

**Authority:** `runtime/compliance/invariant/enforcement_gate.py`

---

## 5. Typed Failure Modes

| Failure Type | Raised When | Field(s] That Trip |
|---|---|---|
| `UNCONSTRUCTABLE_UNOWNED_ACTION` | `ExternalActionHoldRegistry.register()` | `consequence_owner`, `accountable_role`, or `ownership_basis` is null/empty/unresolvable/speculative |
| `UNCONSTRUCTABLE_UNOWNED_VIOLATION` | `ControlViolationRecord.__post_init__` or `ControlViolationWriter.write()` | Same three fields |

Both failures are **construction failures** — the record is not created. No silent defaults, no fallback.

---

## 6. UCL Control: UCL-020

| Property | Value |
|---|---|
| Control ID | UCL-020 |
| Title | Consequence Ownership Binding |
| Tier | CriticalityTier.T1 (never exceptable) |
| Rule ID | GOV-R011 |
| Determining Questions | BypassQuestion.Q2 |

**Criticality rationale:** T1 because consequence ownership is the authority-binding layer that makes UCL-013 (Authority Legitimacy) post-hoc resolvable. Allowing exceptions would re-introduce the exact defect the contract closes.

**Authority:** `runtime/compliance/invariant/ucl_criticality_registry.py`, `runtime/compliance/invariant/violation_control_map.py`

---

## 7. Resolution Rule

Every role name in `consequence_owner` or `accountable_role` MUST resolve against `knowledge/wiki/raw/role_descriptions.md`:

```python
def resolve_role(role_name: str) -> bool:
    """
    Return True iff role_name is a role defined in role_descriptions.md.
    Case-insensitive match. Cache loaded once at module import.
    """
```

- Case-insensitive on the canonical header
- Whitespace normalized
- Underscores and spaces treated as equivalent
- Unresolvable → `UNCONSTRUCTABLE_UNOWNED_*` construction failure

---

## 8. Code Anchors

| Contract Element | File | Implementation |
|---|---|---|
| ControlViolationRecord | `runtime/compliance/control_violation_writer.py:40` | Three new required fields (§1) |
| Speculative language check | `runtime/compliance/control_violation_writer.py` | `_is_speculative()` function |
| register_integration signature | `runtime/admissibility/external_action_hold.py:337` | Three new keyword-only required fields |
| ExternalActionHold dataclass | `runtime/admissibility/external_action_hold.py:57` | Three new required attributes |
| UCL-020 entry | `runtime/compliance/invariant/ucl_criticality_registry.py` | `UCLCriticalityEntry` |
| GOV-R011 mapping | `runtime/compliance/invariant/violation_control_map.py` | `ViolationControlEntry` |
| Exception registry | `runtime/compliance/invariant/exception_registry.py` | `ExceptionRegistry.register()`, `_SPECULATIVE_PATTERNS` |
| Enforcement gate | `runtime/compliance/invariant/enforcement_gate.py` | `EnforcementGate.evaluate()`, `EnforcementDecision` |
| Immutable audit log | `runtime/state/immutable_event_log.py` | `ImmutableEventLog.emit()`, `ImmutableEventLog.consume()` |

---

## 9. Cross-References

| WQ-ID | Relationship |
|---|---|
| WQ-UNI-176 | This contract — SITG triplet as first-class invariant |
| WQ-UNI-177 | Exception registry — implements WQ-UNI-176 |
| WQ-UNI-183 | Enforcement gate — implements WQ-UNI-176 |
| WQ-UNI-178 | Tier-1 invariant — consequence of T1 never being exceptable |
| WQ-UNI-238b | IP lineage — EVF paper to OBEXGATE chain |

---

## Authority

This document is the canonical reference for WQ-UNI-176 as the SITG triplet implementation for violation tracking. It is owned by Engineering and maintained as part of the WQ-UNI-274 documentation task.

No changes to this document may be made without a new WQ item.
