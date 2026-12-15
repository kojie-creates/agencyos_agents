# Cross-Framework Mapping Schema
# WQ-UNI-3090 — Framework Cross-Mapping Surface

**Authority:** innerlight_v_next/canonical/governance/
**Upstream source:** `runtime/compliance/frameworks/schema.py` (FrameworkControlMapping)
**Runtime implementation:** `runtime/compliance/cross_mapping/`
**Downstream dependents:** Customer-facing dashboard, REST API endpoints

---

## Purpose

Establishes a canonical cross-framework mapping surface that derives
framework-to-framework control relationships from the existing per-framework
mapper layer. When a control violation surfaces in one framework, this surface
reveals the implications across all other applicable frameworks.

---

## Governing Rules

1. **Derived, not stored.**
   - Cross-mappings are derived from existing per-framework mappers via the
     `internal_control_id` bridge. No separate cross-mapping table is maintained.
   - Adding a new framework mapper automatically includes it in all cross-mapping
     queries.

2. **Read-only surface.**
   - The cross-mapping surface is a query layer, not a mutation layer.
   - It reads from `FrameworkCatalog` at construction time.
   - No write operations modify framework mappings.

3. **Framework-agnostic.**
   - The cross-mapping schema does not know about specific frameworks.
   - All relationships are expressed through `internal_control_id`, which is
     framework-agnostic by design.

4. **Graceful deferral.**
   - Frameworks not yet implemented (Phase 2) raise `NotImplementedError` from
     the catalog. The cross-mapping surface skips them gracefully rather than
     failing.

---

## Section 1 — Query Schema

### CrossMappingQuery

Represents a query for cross-framework control references.

| Field       | Type                | Description                                         |
|-------------|---------------------|-----------------------------------------------------|
| `framework` | `ComplianceFramework` | The source framework enum value.                    |
| `control_id`| `str`               | The framework-specific control identifier (clause_ref). |

### CrossMappingReference

A single cross-reference from one framework control to another. Two controls
are cross-referenced when they share the same `internal_control_id`.

| Field                       | Type                | Description                                         |
|-----------------------------|---------------------|-----------------------------------------------------|
| `source_framework`          | `ComplianceFramework` | The source framework.                               |
| `source_control_id`         | `str`               | The source control identifier.                      |
| `target_framework`          | `ComplianceFramework` | The target framework.                               |
| `target_control_id`         | `str`               | The target control identifier.                      |
| `shared_internal_control_id`| `str`               | The internal_control_id that bridges them.          |
| `target_description`        | `str`               | Human-readable description of the target control.   |

### CrossMappingResult

Complete cross-mapping result for a query.

| Field               | Type                        | Description                                    |
|---------------------|-----------------------------|------------------------------------------------|
| `query`             | `CrossMappingQuery`          | The original query.                            |
| `direct_references` | `tuple[CrossMappingReference]` | Cross-references sharing the same internal_control_id. |
| `framework_count`   | `int`                       | Number of frameworks providing references (excluding source). |
| `generated_at`      | `str`                       | ISO8601 UTC timestamp of result generation.    |

---

## Section 2 — Derivation Rules

### Rule 1: `internal_control_id` is the bridge

Controls in different frameworks are cross-referenced if and only if they share
the same `internal_control_id`. This is the invariant.

Example:
```
ISO 27001 A.9.1.1    -> internal_control_id "IC-ACC-001"
PCI DSS Req 7        -> internal_control_id "IC-ACC-001"  (same bridge)
EU GDPR Art 32(1)(a) -> internal_control_id "IC-ACC-002"  (different bridge)
```

Querying `get_references(ISO_27001, "A.9.1.1")` returns a reference to
`PCI_DSS:Req 7` because both map to `IC-ACC-001`.

### Rule 2: Self-references excluded

A control does not reference itself. Direct references only include controls in
*frameworks different from the source framework*.

### Rule 3: Symmetry

If framework A control X references framework B control Y, then querying
framework B control Y returns a reference back to framework A control X.
This is guaranteed because both share the same `internal_control_id`.

### Rule 4: Extensibility

Adding a new framework to `ComplianceFramework` enum and registering its mapper
in `FrameworkCatalog` automatically includes its controls in all cross-mapping
queries. No cross-mapping changes are needed.

---

## Section 3 — Serialization

All result types must provide a `to_dict()` method for JSON serialization.
The dict keys match the field names above.

---

## Section 4 — Bridge Count

The `list_bridge_count()` method returns, for each `internal_control_id`,
the number of framework controls that map to it across all implemented
frameworks. A high count means the control is widely referenced and a
violation surfaces implications across many frameworks. This is useful for:

- Prioritising remediation efforts
- Identifying high-impact controls
- Dashboard visualisation

---

## Section 5 — Implementation Constraints

1. Derive, do not duplicate — no separate mapping tables.
2. Frozen dataclasses only — all result types immutable.
3. `to_dict()` on all result types.
4. Phase 2 frameworks skipped gracefully — no `NotImplementedError` propagation.
5. No changes to existing framework mappers or catalog.
6. The surface must handle any number of frameworks without structural changes.
