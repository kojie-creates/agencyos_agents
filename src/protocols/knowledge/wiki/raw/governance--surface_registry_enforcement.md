# Surface Registry Enforcement
# WQ-159 — Surface Registry Enforcement

Authority: innerlight_v_next/canonical/governance/
Extends:
  canonical/governance/execution_permissions.md
  canonical/governance/canonical_state_mutation_governance.md (WQ-152)
  canonical/governance/global_state_classification_schema.md (WQ-123)

---

## Purpose

Define the surface registry: a mandatory declaration layer that enumerates
every surface capable of influencing execution. Any surface not present in
the registry is undeclared and must be rejected at both build time and
runtime. This document governs what a surface is, what fields its
declaration requires, how the registry is structured, and how enforcement
prevents undeclared surfaces from executing.

Without a surface registry, execution paths can exist that are invisible to
governance — no audit trail, no authority check, no admissibility gate. The
registry closes that gap by making participation explicit and verifiable.

---

## Governing Rule

> **No surface may influence execution unless it is declared in the surface
> registry with all required fields populated and valid. An undeclared
> surface cannot execute — it must be rejected before any side effect
> occurs.**

---

## 1. Surface Definition

### 1.1 What Constitutes a Surface

A surface is any named point in the system that can:

- Read, write, or mutate state (state classes per WQ-123).
- Accept input from an external or internal origin (ingress).
- Emit output to an external or internal destination (egress).
- Trigger, gate, or influence the execution of any governed operation.

Examples of surfaces: API endpoints, CLI commands, event listeners, mutation
functions, queue consumers, webhook receivers, scheduled triggers, plugin
entry points, bridge packet handlers, state accessor methods with
side effects.

### 1.2 What Is Not a Surface

Pure derivations that read governed state without side effects and produce
no output visible outside their call boundary are not surfaces. However, if
a derivation writes to any state class, emits to any egress point, or
triggers any governed operation, it is a surface and must be declared.

---

## 2. Surface Registry Structure

### 2.1 Registry Location

The surface registry is maintained at:
`innerlight_v_next/canonical/surface_registry.yaml`

The registry file is append-only for new declarations. Existing entries may
be modified only under an authorized write path per WQ-152 §1. Entries may
be tombstoned per WQ-152 §4 but never deleted.

### 2.2 Registry Format

The registry is a YAML file containing an ordered list of surface
declarations. Each declaration must conform to the schema defined in §3.

---

## 3. Surface Declaration Contract

### 3.1 Required Fields

Every surface declaration must include all of the following fields. A
declaration missing any required field is invalid and must not be accepted
into the registry.

| Field | Type | Description |
|---|---|---|
| `surface_id` | string | Unique, stable identifier for the surface. Format: `<subsystem>.<surface_name>`. Must not collide with any existing `surface_id` in the registry. |
| `surface_type` | enum | One of: `state_class`, `mutation_path`, `ingress`, `egress`, `trigger`, `accessor`. Defines the category of influence. |
| `authority_scope` | string | The governance document or role that authorizes this surface's existence. Must reference a valid canonical path or role name. |
| `mutation_targets` | list[string] | State classes or artifacts this surface can mutate. Empty list `[]` for read-only or egress-only surfaces. Must not be omitted. |
| `declared_by` | string | The role that declared this surface (e.g., `architect`, `engineering`). Must be a valid role per role_descriptions.md. |
| `version` | string | Semantic version of this declaration (e.g., `1.0.0`). Incremented on any modification to the declaration. |

### 3.2 Optional Fields

| Field | Type | Description |
|---|---|---|
| `description` | string | Human-readable summary of the surface's purpose. |
| `ingress_origins` | list[string] | For `ingress` type: the external or internal origins this surface accepts input from. |
| `egress_destinations` | list[string] | For `egress` type: the external or internal destinations this surface emits to. |
| `gated_by` | list[string] | Other surface_ids or governance gates that must pass before this surface can execute. |
| `introduced_in` | string | WQ item number that introduced this surface. |
| `status` | enum | One of: `active`, `deprecated`, `tombstoned`. Defaults to `active` if omitted. |

### 3.3 Declaration Example

```yaml
- surface_id: router.host_route
  surface_type: mutation_path
  authority_scope: canonical/governance/execution_layer_rules.md
  mutation_targets:
    - runtime_state.active_profile
    - runtime_state.route_table
  declared_by: architect
  version: "1.0.0"
  description: Routes incoming requests to the appropriate host handler.
  gated_by:
    - validation.admissibility_check
  introduced_in: WQ-159
  status: active
```

### 3.4 Declaration Validity Rules

A declaration is valid only when:

1. All required fields (§3.1) are present and non-empty.
2. `surface_id` is unique within the registry.
3. `surface_type` is one of the defined enum values.
4. `authority_scope` references an existing canonical document or valid role.
5. `mutation_targets` is a list (may be empty, must not be absent).
6. `declared_by` is a valid role name.
7. `version` follows semantic versioning format.

A declaration that fails any of these checks must be rejected:
`INVALID_SURFACE_DECLARATION`.

---

## 4. Registration Process

### 4.1 Who May Register

Only the following roles may add surface declarations to the registry:

| Role | Permitted Registration Scope |
|---|---|
| Architect | Any surface type. Defines structural surfaces. |
| Engineering | Implementation surfaces, gated by an Architect decision or authorizing packet. |

No other role may add, modify, or remove surface declarations.

### 4.2 Registration Preconditions

A surface may be added to the registry only when:

1. An authorizing `role_handoff_schema` packet exists naming the surface or
   the work item that introduces it.
2. The declaration passes all validity checks (§3.4).
3. A conflict check confirms no existing declaration covers the same
   execution path under a different `surface_id` (no duplicates).

### 4.3 Modification Rules

An existing declaration may be modified only when:

1. A new authorizing packet exists for the modification.
2. The `version` field is incremented.
3. A snapshot of the registry is taken before modification per WQ-152 §2.
4. The modification does not change `surface_id` (rename requires tombstone
   and new declaration).

---

## 5. Enforcement Rules

### 5.1 Enforcement Principle

Enforcement operates at two stages: build time and runtime. Both stages
must independently reject undeclared surfaces. Defense in depth — a surface
that passes build-time checks but is not in the registry at runtime must
still be blocked.

### 5.2 Build-Time Enforcement

Build-time checks must detect undeclared surfaces before deployment:

1. **Surface Scan:** Static analysis or build-step enumeration of all
   surfaces in the codebase (endpoints, handlers, mutation functions,
   event listeners, queue consumers, triggers).
2. **Registry Cross-Reference:** Every surface found by the scan must have
   a matching `surface_id` in the registry.
3. **Unmatched Surface Rejection:** Any surface found in the codebase that
   does not have a registry entry must cause a build failure:
   `UNDECLARED_SURFACE_BUILD_REJECT`.
4. **Orphan Detection:** Any registry entry whose `surface_id` does not
   match a surface found in the codebase (and whose status is `active`)
   must produce a warning: `ORPHANED_SURFACE_DECLARATION`.

Build-time enforcement is a gate — the build must not proceed past an
undeclared surface.

### 5.3 Runtime Enforcement

Runtime enforcement blocks undeclared surfaces from executing:

1. **Pre-Execution Registry Lookup:** Before any surface executes, the
   runtime must look up the surface's `surface_id` in the loaded registry.
2. **Rejection of Undeclared Surfaces:** If no registry entry is found, the
   surface must be blocked from executing. No side effects may occur. The
   rejection must be logged: `UNDECLARED_SURFACE_RUNTIME_REJECT`.
3. **Rejection of Tombstoned Surfaces:** If the registry entry exists but
   has `status: tombstoned`, the surface must be blocked:
   `TOMBSTONED_SURFACE_EXECUTION_REJECT`.
4. **Rejection of Deprecated Surfaces:** If the registry entry has
   `status: deprecated`, the surface may execute but must emit a warning:
   `DEPRECATED_SURFACE_EXECUTION_WARNING`. (Deprecated surfaces are
   permitted to execute during a transition period but must be migrated.)
5. **Mutation Target Verification:** If the surface attempts to mutate a
   state class not listed in its `mutation_targets`, the mutation must be
   blocked: `UNAUTHORIZED_MUTATION_TARGET`.

### 5.4 What "Undeclared Surface Cannot Execute" Means

Concretely, "cannot execute" means:

- The runtime intercepts the surface invocation before any application
  logic runs.
- No state is read or written by the surface.
- No ingress data is consumed or egress data is emitted.
- No downstream operations are triggered.
- The rejection is logged with: timestamp, attempted `surface_id` (or
  inferred identifier), call origin, and rejection reason.
- The caller receives an explicit rejection signal — not a silent failure,
  not a timeout, not a default/fallback behavior.
- The system remains in the exact state it was in before the invocation
  was attempted.

An undeclared surface must be treated as if it does not exist in the system.
It must not degrade to a no-op — it must actively reject.

---

## 6. Surface Type Definitions

### 6.1 State Class

A surface that owns or represents a governed state classification per
WQ-123. Declaring a state class surface binds the state to registry
governance.

### 6.2 Mutation Path

A surface that writes to one or more state classes. Its `mutation_targets`
field must enumerate every state class it can modify. Any mutation to a
target not listed is `UNAUTHORIZED_MUTATION_TARGET`.

### 6.3 Ingress

A surface that accepts input from outside the runtime boundary or from
another subsystem. Its `ingress_origins` field should enumerate accepted
origins.

### 6.4 Egress

A surface that emits output beyond the runtime boundary or to another
subsystem. Its `egress_destinations` field should enumerate emission
targets.

### 6.5 Trigger

A surface that initiates execution of another governed operation (e.g.,
scheduled jobs, event-driven invocations, queue consumers). Its `gated_by`
field should enumerate prerequisite gates.

### 6.6 Accessor

A surface that reads governed state. If the accessor has no side effects
and no egress, it may declare `mutation_targets: []`. If it has any side
effect, it must be reclassified as a mutation path.

---

## 7. Registry Integrity Rules

### 7.1 No Duplicate Surface IDs

The registry must not contain two entries with the same `surface_id`.
Duplicate detection must be enforced at registration time and at build
time. Violation: `DUPLICATE_SURFACE_ID`.

### 7.2 No Overlapping Mutation Targets Without Explicit Ordering

If two surfaces declare the same state class in their `mutation_targets`,
a precedence or ordering rule must be defined (via `gated_by` or a
separate governance document). Without explicit ordering, concurrent
mutation of the same state class by two surfaces is a governance risk:
`UNORDERED_CONCURRENT_MUTATION`.

### 7.3 Registry Completeness

The registry must cover every surface in the system. A system with surfaces
not in the registry has hidden execution paths. The build-time scan (§5.2)
is the primary completeness check.

### 7.4 Registry Consistency

Every `authority_scope` reference in the registry must point to an existing,
non-tombstoned canonical document. A reference to a tombstoned or missing
document is: `BROKEN_AUTHORITY_REFERENCE`.

---

## Failure Modes

| Failure Mode | Description |
|---|---|
| `INVALID_SURFACE_DECLARATION` | Declaration missing required fields or failing validity checks (§3.4) |
| `UNDECLARED_SURFACE_BUILD_REJECT` | Surface found in codebase with no matching registry entry — build blocked |
| `UNDECLARED_SURFACE_RUNTIME_REJECT` | Surface invocation attempted at runtime with no registry entry — execution blocked |
| `TOMBSTONED_SURFACE_EXECUTION_REJECT` | Surface with status `tombstoned` attempted execution — blocked |
| `DEPRECATED_SURFACE_EXECUTION_WARNING` | Surface with status `deprecated` executed — warning emitted |
| `UNAUTHORIZED_MUTATION_TARGET` | Surface attempted to mutate a state class not in its `mutation_targets` |
| `ORPHANED_SURFACE_DECLARATION` | Registry entry with no matching surface in codebase — warning |
| `DUPLICATE_SURFACE_ID` | Two registry entries share the same `surface_id` |
| `UNORDERED_CONCURRENT_MUTATION` | Two surfaces mutate the same state class without defined ordering |
| `BROKEN_AUTHORITY_REFERENCE` | `authority_scope` references a missing or tombstoned document |

---

## Constraints

- Registry required for participation — no declaration, no execution.
- Build-time and runtime enforcement are independent — both must reject.
- Undeclared surfaces must be actively rejected, not silently ignored.
- Mutation targets are explicitly enumerated — no implicit mutation.
- Registry is append-only for new entries; modifications require versioning
  and snapshots.
- If violated: hidden execution paths exist, ungoverned state mutations
  become possible, audit trails have gaps.

---

## Authority

This document is the canonical definition for WQ-159.
It extends `execution_permissions.md`, `canonical_state_mutation_governance.md`
(WQ-152), and `global_state_classification_schema.md` (WQ-123) without
modifying them.
Engineering must implement build-time surface scanning (§5.2) and runtime
pre-execution registry lookup (§5.3).
QA must validate: undeclared surfaces are rejected at build time and runtime;
tombstoned surfaces cannot execute; mutation target enforcement blocks
out-of-scope writes; no surface executes without a registry entry.
