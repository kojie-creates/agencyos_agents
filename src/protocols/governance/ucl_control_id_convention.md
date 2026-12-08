# UCL Control ID Convention

**Work queue authority:** WQ-UNI-178
**Signal:** structural_design
**Priority:** P2
**Date:** 2026-04-15
**Primary Owner:** Architect

---

## Purpose

This document formalizes the naming convention for UCL (Unified Control Layer) control identifiers. It resolves ambiguity around control ID format and establishes the numeric convention as the canonical standard.

---

## Convention Rule

> **All UCL control identifiers MUST follow the numeric format `UCL-NNN` where `NNN` is a three-digit, zero-padded integer (e.g., `UCL-001`, `UCL-019`, `UCL-020`).**

### Format Specification

```
UCL-NNN
  |   |
  |   +-- Three-digit integer, zero-padded (001-999)
  +------ Fixed prefix "UCL-"
```

### Valid Examples

- `UCL-001` — First control (Content Integrity Hashing)
- `UCL-019` — Nineteenth control (Event Type Registration)
- `UCL-020` — Twentieth control (Consequence Ownership Binding)
- `UCL-999` — Maximum valid ID under current scheme

### Invalid Examples

- `UCL-CTRL-UNOWNED-CONSEQUENCE` — Semantic suffix not permitted
- `UCL-1` — Not zero-padded
- `UCL-0001` — Four digits exceeds specification
- `UCL-01` — Two digits, not zero-padded to three
- `CTRL-001` — Wrong prefix
- `UCL-ABC` — Non-numeric suffix

---

## Rationale

### Why Numeric Over Semantic

1. **Conciseness** — Numeric IDs are shorter and easier to reference in code, logs, and audit trails.

2. **Stability** — Semantic names tie the ID to a specific interpretation of the control's purpose. If the control's scope evolves, the semantic name becomes misleading. Numeric IDs remain stable.

3. **Ordering** — Numeric IDs preserve registration order, which aids in understanding the historical development of the control framework.

4. **Precedent** — The existing registry (`ucl_criticality_registry.py`) and violation control map (`violation_control_map.py`) already use numeric IDs exclusively. This document formalizes existing practice.

5. **Machine Validation** — Numeric format is trivial to validate programmatically, reducing the surface for injection or malformed IDs.

### Why Zero-Padded

1. **Lexicographic Sorting** — Zero-padding ensures `UCL-001` < `UCL-010` < `UCL-100` in string sorting, which aids log analysis and UI display.

2. **Fixed Width** — Consistent width simplifies parsing and visual scanning.

---

## Governance Requirements

### 1. Registry Validation

The UCL criticality registry MUST validate control IDs against this convention at registration time. Any control ID that does not match the `UCL-NNN` format is rejected.

**Implementation:** `ucl_criticality_registry.py` provides a validation function:

```python
def validate_control_id(control_id: str) -> bool:
    """
    Return True iff control_id matches the UCL-NNN convention.
    
    Valid: UCL-001, UCL-019, UCL-020, UCL-999
    Invalid: UCL-CTRL-*, UCL-1, UCL-0001, CTRL-001, UCL-ABC
    """
```

### 2. Violation Control Map Alignment

All entries in `violation_control_map.py` MUST use numeric UCL IDs. The `control_id` field in `ViolationControlEntry` is constrained to `UCL-NNN` format.

### 3. New Control Registration

When adding a new UCL control:

1. Use the next available numeric slot (e.g., after `UCL-020`, use `UCL-021`).
2. Assign a semantic **title** in the registry entry's `title` field — this is where the control's meaning is documented.
3. Do NOT embed semantic meaning in the ID itself.

**Example:**
```python
UCLCriticalityEntry(
    control_id="UCL-020",                    # Numeric ID per convention
    title="Consequence Ownership Binding",   # Semantic title for documentation
    ...
)
```

---

## Relationship to WQ-UNI-176

WQ-UNI-176 (Consequence Ownership Contract) initially considered a semantic ID `UCL-CTRL-UNOWNED-CONSEQUENCE` but explicitly rejected it in §3.1:

> **Decision:** use the next available numeric slot — **`UCL-020`** — and carry the semantic name as the registry `title`. This preserves the numeric-id convention.

This document ratifies that decision and extends the convention to all future UCL controls.

---

## Constraints

- **No dual-form acceptance.** The registry does NOT accept both numeric and semantic forms. Semantic forms are rejected at validation time.
- **No retroactive renaming.** Existing controls (`UCL-001` through `UCL-019`) retain their numeric IDs.
- **No exceptions.** All UCL controls, regardless of criticality tier or domain, follow this convention.

---

## Authority

This document is the canonical definition for WQ-UNI-178. It was produced by the Architect role following the structural_design signal routing path.

Downstream validation:
- Engineering (WQ-UNI-177) implements the validation logic per §1.
- QA Tester validates that malformed IDs are rejected.
- Runtime Truth Keeper confirms no non-numeric UCL IDs exist in the registry.
