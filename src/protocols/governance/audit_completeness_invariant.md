# Audit Completeness Invariant — WQ-UNI-185

**Authority:** context/governance/
**Status:** canonical design record — do not modify without a new WQ item
**Role:** Architect
**Signal:** structural_design
**Date:** 2026-04-15

**Extends:**
- context/governance/system_design_invariants.md (Invariant 4: Every Mutation Is Audited)
- context/governance/surface_registry_enforcement.md (WQ-159)
- runtime/state/immutable_event_log.py (WQ-236, WQ-371)

---

## Purpose

This document establishes the must-log surface registry: a mandatory declaration of every action/decision surface obligated to emit events to `ImmutableEventLog`. Without this registry, audit completeness is conventional — a developer can add a writer without emitting, and the system will not detect it.

The registry makes audit completeness **structural**: the system can prove that every registered surface emits, and can reject unregistered surfaces at CI time.

---

## 1. Governing Rule

> **No action or decision surface may execute without emitting to `ImmutableEventLog`. Every surface capable of influencing governed state MUST be declared in the must-log surface registry with its required `event_type` and emission contract. An unregistered surface cannot emit — it must be rejected at CI time.**

This is the enforcement of Invariant 4 ("Every Mutation Is Audited") from `system_design_invariants.md`.

---

## 2. Must-Log Surface Definition

### 2.1 What Constitutes a Must-Log Surface

A must-log surface is any named code path that:

1. **Mutates governed state** — writes to any state class per WQ-123
2. **Makes a governance decision** — evaluates rules, policies, or controls
3. **Executes a control violation** — detects and records violations
4. **Performs human oversight** — captures supervisory interactions
5. **Changes system configuration** — modifies runtime behavior or bindings
6. **Handles exceptions** — records error conditions that affect execution

### 2.2 What Is Not a Must-Log Surface

The following are exempt from must-log requirements:

1. **Pure read operations** — queries with no side effects
2. **Diagnostic/telemetry paths** — metrics, logs to external systems (not governance state)
3. **Transient cache operations** — in-memory caching without persistence
4. **Test-only code paths** — fixtures, mocks, test helpers

Exemptions MUST be recorded in the registry with `status: exempt` and a justification field.

---

## 3. Registry Structure

### 3.1 Registry Location

The must-log surface registry is maintained at:
`runtime/compliance/audit_surface_registry.py`

This is a Python module (not YAML) for CI scannability and type safety.

### 3.2 Registry Schema

```python
from dataclasses import dataclass
from typing import Literal

@dataclass(frozen=True)
class MustLogSurface:
    """
    Declaration of a surface obligated to emit to ImmutableEventLog.
    
    Fields:
        surface_id      — Unique identifier. Format: <subsystem>.<surface_name>
        surface_type    — One of: "writer", "emitter", "mutation_hook"
        required_event_type — The event_type string that MUST be emitted.
                              Must match EventType enum (immutable_event_log.py)
                              or a registered custom event type.
        emission_contract — The method name that MUST call append_event().
                            This is the emission point CI verifies.
        authority_scope — Governance document authorizing this surface.
        declared_by     — Role that declared this surface (architect/engineering).
        marker_type     — Structural marker kind: "decorator" | "base_class" | "registry_entry"
        introduced_in   — WQ-UNI-xxx item that introduced this surface.
        status          — "active" | "deprecated" | "exempt"
        exemption_justification — Required if status="exempt"; explains why no emission.
    """
    surface_id: str
    surface_type: Literal["writer", "emitter", "mutation_hook"]
    required_event_type: str
    emission_contract: str
    authority_scope: str
    declared_by: Literal["architect", "engineering"]
    marker_type: Literal["decorator", "base_class", "registry_entry"]
    introduced_in: str
    status: Literal["active", "deprecated", "exempt"] = "active"
    exemption_justification: str | None = None
```

### 3.3 Registry Declaration Example

```python
MUST_LOG_SURFACES: frozenset[MustLogSurface] = frozenset([
    MustLogSurface(
        surface_id="compliance.control_violation_writer",
        surface_type="writer",
        required_event_type="ucl_control_violation",
        emission_contract="ControlViolationWriter.write",
        authority_scope="context/governance/consequence_ownership_contract.md",
        declared_by="architect",
        marker_type="base_class",
        introduced_in="WQ-UNI-073",
        status="active",
    ),
    MustLogSurface(
        surface_id="determinism.event_writer",
        surface_type="writer",
        required_event_type="determinism_check_passed",
        emission_contract="DeterminismEventWriter.write_check_passed",
        authority_scope="context/governance/system_design_invariants.md",
        declared_by="architect",
        marker_type="base_class",
        introduced_in="WQ-261",
        status="active",
    ),
])
```

### 3.4 Event Type Authority

The `required_event_type` field MUST reference a valid entry in:
- `runtime/state/immutable_event_log.py::EventType` enum (canonical)
- OR a custom event type registered via WQ-371 extension mechanism

Hardcoded event type strings in emission code are prohibited. Use:
```python
from runtime.state.immutable_event_log import EventType
event_type=EventType.UCL_CONTROL_VIOLATION.value
```

### 3.5 Must-Log Additions (WQ-UNI-201 — alert delivery transport)

Per `context/governance/alert_delivery_transport_contract.md` §5 (event schema)
and §7 cross-reference note, the six alert-lifecycle event types introduced by
WQ-UNI-201 are part of the must-log surface registry. They are classified
under the `action` category (per `EventType.category()` in
`runtime/state/immutable_event_log.py`), governed by the
`alert_delivery_transport.dispatch_alert` and
`alert_delivery_transport.record_transport_state_change` emission contracts,
and emitted through the single `ImmutableEventLog.append_event` API (no
parallel writer).

| event_type | emission_contract | surface_id | introduced_in |
|---|---|---|---|
| `alert_dispatched` | `alert_delivery_transport.dispatch_alert` | `compliance.alert_delivery_transport.dispatch_alert` | WQ-UNI-201 |
| `alert_confirmed` | `alert_delivery_transport.dispatch_alert` | `compliance.alert_delivery_transport.dispatch_alert` | WQ-UNI-201 |
| `alert_delivery_failed` | `alert_delivery_transport.dispatch_alert` | `compliance.alert_delivery_transport.dispatch_alert` | WQ-UNI-201 |
| `alert_delivery_unconfirmed` | `alert_delivery_transport.dispatch_alert` | `compliance.alert_delivery_transport.dispatch_alert` | WQ-UNI-201 |
| `alert_transport_disabled` | `alert_delivery_transport.record_transport_state_change` | `compliance.alert_delivery_transport.record_transport_state_change` | WQ-UNI-201 |
| `alert_transport_enabled` | `alert_delivery_transport.record_transport_state_change` | `compliance.alert_delivery_transport.record_transport_state_change` | WQ-UNI-201 |

These six values are additive to the `EventType` enum — no existing enum
value was modified, and `EventType.category()` classifications for pre-existing
values are unchanged. Extension authority:
`alert_delivery_transport_contract.md` §5, §7, §10 note 4.

---

## 4. Structural Marker Specification

### 4.1 Marker Purpose

Structural markers tie code to registry entries. They enable CI to:
1. Discover all must-log surfaces via static analysis
2. Cross-reference against the registry
3. Detect unmarked surfaces that should be registered

### 4.2 Marker Types

#### 4.2.1 Decorator Marker: `@must_emit`

```python
# runtime/compliance/audit_markers.py

from typing import Callable, Any
from functools import wraps

def must_emit(event_type: str) -> Callable:
    """
    Decorator marking a method as required to emit to ImmutableEventLog.
    
    Args:
        event_type: The EventType enum value (or registered custom type)
                    that this method MUST emit.
    
    Usage:
        class ControlViolationWriter:
            @must_emit(EventType.UCL_CONTROL_VIOLATION)
            def write(self, violation: ControlViolationRecord, ...) -> str:
                ...
    
    CI Gate Behavior:
        - Scans for @must_emit decorator
        - Verifies decorated method has registry entry
        - Verifies method body contains append_event() call path
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Runtime check (optional, for dev mode):
            # Verify emission occurred by checking event_log was called
            return func(*args, **kwargs)
        wrapper._must_emit_type = event_type
        wrapper._is_audited_surface = True
        return wrapper
    return decorator
```

#### 4.2.2 Base Class Marker: `AuditedWriter`

```python
# runtime/compliance/audit_markers.py

class AuditedWriter:
    """
    Base class for all writers that must emit to ImmutableEventLog.
    
    Subclasses MUST define REQUIRED_EVENT_TYPE and call _emit()
    instead of calling event_log.append_event() directly.
    
    Usage:
        class ControlViolationWriter(AuditedWriter):
            REQUIRED_EVENT_TYPE = EventType.UCL_CONTROL_VIOLATION.value
            
            def write(self, violation: ControlViolationRecord, ...) -> str:
                payload = {...}
                return self._emit(payload)
    """
    
    REQUIRED_EVENT_TYPE: str | None = None
    
    def __init__(self, event_log: "ImmutableEventLog") -> None:
        self._event_log = event_log
        self._validate_registration()
    
    def _emit(self, payload: dict) -> str:
        """Emit event with the registered event type."""
        if not self.REQUIRED_EVENT_TYPE:
            raise AuditEmissionError(
                f"Subclass {self.__class__.__name__} must define REQUIRED_EVENT_TYPE"
            )
        return self._event_log.append_event(
            event_type=self.REQUIRED_EVENT_TYPE,
            payload=payload,
            # trace_id, turn_number, sequence provided by caller
        )
    
    def _validate_registration(self) -> None:
        """Verify this class is in the must-log registry."""
        from .audit_surface_registry import MUST_LOG_SURFACES
        
        class_name = self.__class__.__name__
        module = self.__class__.__module__
        surface_id = f"{module.split('.')[-1]}.{class_name}".replace("runtime.", "")
        
        if not any(s.surface_id == surface_id for s in MUST_LOG_SURFACES):
            raise AuditRegistrationError(
                f"Writer {surface_id} is not in MUST_LOG_SURFACES registry. "
                f"All writers extending AuditedWriter must be registered."
            )
```

#### 4.2.3 Registry Entry Marker

For surfaces that cannot use decorators or base classes (e.g., external integrations), a registry entry alone suffices if accompanied by:

1. A comment marker in code: `# AUDIT_MARKER: must-log surface registered in audit_surface_registry.py`
2. A test that verifies the emission path exists

### 4.3 Marker Placement Rules

| Surface Type | Required Marker |
|--------------|-----------------|
| Writer classes (e.g., `*Writer`, `*Emitter`) | `AuditedWriter` base class OR `@must_emit` on write method |
| Mutation hooks | `@must_emit` on mutation method |
| External integrations | Registry entry + comment marker + test |
| Exempt surfaces | Registry entry with `status: exempt` |

---

## 5. CI/Test Gate Design

### 5.1 Gate Location

Test file: `runtime/compliance/tests/test_wq_uni_185_audit_completeness.py`

This test runs as part of the standard test suite (`pytest runtime/compliance/tests/`). It is NOT a separate optional pipeline.

### 5.2 Gate Checks

The CI gate performs three independent checks:

#### Check 1: Registry Completeness Scan

**Purpose:** Verify every marked surface has a registry entry.

**Method:**
1. AST-parse all Python files in `runtime/`
2. Find all classes with `@must_emit` decorator or extending `AuditedWriter`
3. For each found surface, verify a matching `surface_id` exists in `MUST_LOG_SURFACES`

**Failure:** `AUDIT_REGISTRY_INCOMPLETE` — marked surface lacks registry entry

#### Check 2: Emission Path Verification

**Purpose:** Verify every registered surface has a working emission path.

**Method:**
1. For each `MustLogSurface` with `status: active`:
   - Import the class/module from `emission_contract`
   - Verify the method exists
   - Verify method contains `append_event()` call (AST or runtime hook)

**Failure:** `AUDIT_EMISSION_PATH_MISSING` — registered surface lacks emission

#### Check 3: Unmarked Surface Detection

**Purpose:** Detect writer-like classes that lack markers.

**Method:**
1. AST-parse all Python files in `runtime/`
2. Find classes matching patterns:
   - Name ends with `Writer`, `Emitter`, `LogWriter`, `EventWriter`
   - Name contains `write`, `emit`, `log` AND has `event_log` parameter
3. For each found class, verify it has:
   - `@must_emit` decorator, OR
   - Extends `AuditedWriter`, OR
   - Registry entry with `status: exempt`

**Failure:** `UNMARKED_WRITER_DETECTED` — writer-like class without marker

### 5.3 Exemption Process

Surfaces may be exempted from must-log requirements with recorded justification:

```python
MustLogSurface(
    surface_id="diagnostics.telemetry_emitter",
    surface_type="emitter",
    required_event_type="N/A",
    emission_contract="N/A",
    authority_scope="context/governance/audit_completeness_invariant.md",
    declared_by="architect",
    marker_type="registry_entry",
    introduced_in="WQ-UNI-185",
    status="exempt",
    exemption_justification="Telemetry path writes to external monitoring system, not governed state. Out of scope for Invariant 4.",
)
```

Exemptions require:
1. Architect declaration
2. Non-speculative justification
3. Review at each governance audit (WQ-UNI-189)

### 5.4 Failure Modes

| Failure Mode | Error Code | Response |
|--------------|------------|----------|
| Marked surface lacks registry entry | `AUDIT_REGISTRY_INCOMPLETE` | CI FAIL |
| Registry entry lacks marked surface | `AUDIT_EMISSION_PATH_MISSING` | CI FAIL |
| Unmarked writer-like class detected | `UNMARKED_WRITER_DETECTED` | CI FAIL |
| Exemption without justification | `INVALID_EXEMPTION` | CI FAIL |
| Event type not in EventType enum | `INVALID_EVENT_TYPE` | CI FAIL |

---

## 6. Integration with Existing Patterns

### 6.1 Relationship to Mutation Registry (WQ-100)

The mutation registry (`runtime/enforcement/mutation_registry.py`) governs state mutations. This audit completeness registry governs event emissions. They are complementary:

- Mutation registry: "What state changes are allowed"
- Audit registry: "What changes must be recorded"

A surface may appear in both registries.

### 6.2 Relationship to Surface Registry (WQ-159)

`surface_registry_enforcement.md` defines general surface registration. This document is a specialized registry for audit emission surfaces only. The must-log registry is a subset of the broader surface registry.

### 6.3 Relationship to System Design Invariants

This document enforces Invariant 4 ("Every Mutation Is Audited") from `system_design_invariants.md`. It provides the structural mechanism that makes the invariant enforceable rather than aspirational.

---

## 7. Coverage Report

### 7.1 Truth Keeper Verification

The Runtime Truth Keeper role must verify the coverage report against the actual writer landscape:

```python
# runtime/compliance/tests/test_wq_uni_185_audit_completeness.py::test_coverage_report

def test_coverage_report():
    """
    Generate and verify coverage report.
    
    Truth Keeper must review this report and confirm:
    - All known writers are registered
    - All registered writers have emission paths
    - Exemptions are justified
    """
    from runtime.compliance.audit_surface_registry import MUST_LOG_SURFACES
    from runtime.compliance.audit_markers import discover_marked_surfaces
    
    registered = {s.surface_id for s in MUST_LOG_SURFACES if s.status == "active"}
    discovered = discover_marked_surfaces()
    
    missing = registered - discovered
    unregistered = discovered - registered
    
    assert not missing, f"Registered surfaces without markers: {missing}"
    assert not unregistered, f"Marked surfaces not registered: {unregistered}"
```

### 7.2 Coverage Report Structure

```
Audit Completeness Coverage Report
==================================
Generated: 2026-04-15T00:00:00Z

Registered Surfaces: 12
  - compliance.control_violation_writer [active]
  - determinism.event_writer [active]
  - sod.violation_writer [active]
  ...

Marked Surfaces: 12
  (same list, verified match)

Exempt Surfaces: 2
  - diagnostics.telemetry_emitter [exempt: external monitoring]
  - test.fixtures.event_sink [exempt: test-only]

Unmarked Writers Detected: 0
  (none — PASS)

Emission Paths Verified: 12/12
  (all active surfaces have append_event() call)

OVERALL: PASS
```

---

## 8. Engineering Handoff Packet

### 8.1 Implementation Tasks

| Task | File | Description |
|------|------|-------------|
| 1. Create registry module | `runtime/compliance/audit_surface_registry.py` (new) | Define `MustLogSurface` dataclass and `MUST_LOG_SURFACES` frozenset |
| 2. Create marker module | `runtime/compliance/audit_markers.py` (new) | Define `@must_emit` decorator and `AuditedWriter` base class |
| 3. Create CI test | `runtime/compliance/tests/test_wq_uni_185_audit_completeness.py` (new) | Implement three CI gate checks |
| 4. Populate initial registry | `runtime/compliance/audit_surface_registry.py` | Add entries for existing writers (ControlViolationWriter, DeterminismEventWriter, SoDViolationWriter) |
| 5. Add markers to existing writers | `runtime/compliance/control_violation_writer.py`, `runtime/determinism/event_writer.py` | Extend `AuditedWriter` or add `@must_emit` |
| 6. Register custom event types | `runtime/state/immutable_event_log.py` | Add any missing event types to `EventType` enum |

### 8.2 Test Requirements

1. **Registry tests:**
   - `MUST_LOG_SURFACES` is non-empty frozenset
   - All entries have valid `surface_id` format
   - All entries have valid `required_event_type` (matches EventType enum)

2. **Marker tests:**
   - `@must_emit` decorator sets `_is_audited_surface` attribute
   - `AuditedWriter._validate_registration()` raises on unregistered subclass
   - `AuditedWriter._emit()` calls `append_event()` with correct event_type

3. **CI gate tests:**
   - Check 1 fails when marked surface lacks registry entry
   - Check 2 fails when registered surface lacks emission path
   - Check 3 fails when unmarked writer-like class is added

4. **Integration tests:**
   - Full coverage report generation
   - Exemption handling with justification

### 8.3 Constraints

- Do not retro-add markers as checkbox exercise — each marker must tie to real emission path
- No exemptions without recorded justification in registry
- CI gate must run in standard test suite — not separate optional pipeline
- Markers must not change runtime behavior — discovery is static, runtime check is dev-mode only

---

## 9. Success Criteria Checklist

- [ ] Governance document declares must-log surface registry (this document)
- [ ] Registry schema defined (`MustLogSurface` dataclass)
- [ ] Structural markers defined (`@must_emit`, `AuditedWriter`)
- [ ] CI/test gate design specified with failure conditions
- [ ] Initial registry populated with existing writers
- [ ] Engineering handoff packet complete (§8)

---

## Authority

This document is the canonical definition of the audit completeness invariant for OBEXGATE. It enforces Invariant 4 from `system_design_invariants.md` and extends `surface_registry_enforcement.md` for audit-specific surfaces.

Engineering must implement the registry, markers, and CI gate per §8.
QA Tester must validate all three CI gate checks fail under the correct conditions.
Runtime Truth Keeper must verify coverage report against actual writer landscape.
