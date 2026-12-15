# Mutation Surface Registry
# WQ-100 — Establish mutation surface registry

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/host_router.py, runtime/admissibility/admissibility_closure.py
Source evidence: WQ-093 boundary_topology.md (mutation enumeration)

---

## Purpose

Ensure all mutation paths are known, assigned stable identifiers, and
controlled. Unregistered mutation paths must be rejected at runtime.
No implicit paths. No bypass risk.

---

## Canonical Mutation Registry

Each entry: stable identifier, field mutated, owning file, line reference, gate requirement.

### host_router.py mutations

| MUT-ID | Field | Method | Line(s) | Gate Required |
|--------|-------|---------|---------|---------------|
| MUT-001 | last_integrity_result | _check_integrity() | 261 | pre-route (unconditional) |
| MUT-002 | last_admissibility_result | evaluate_pre_routing() | 272 | none — IS the gate result |
| MUT-003 | command_mode_active = True | _route_command() | 369 | pre_routing pass |
| MUT-004 | command_mode_active = False | _route_command() finally | 413 | unconditional release |
| MUT-005 | last_admissibility_result | evaluate_commit_boundary() (conv) | 620 | none — IS the gate result |
| MUT-006 | pending_attestation | _route_conversation() | 650 | commit_boundary pass |
| MUT-007 | dispatch_cleared = True | _route_conversation() | 658 | MUT-006 complete |
| MUT-008 | last_admissibility_result | evaluate_commit_boundary() (cmd) | 764 | none — IS the gate result |
| MUT-009 | pending_attestation | _route_command() | 794 | commit_boundary pass |
| MUT-010 | dispatch_cleared = True | _route_command() | 802 | MUT-009 complete |
| MUT-011 | pending_confirmation = None | _route_conversation() | 880,904,916 | confirmation consumed |
| MUT-012 | last_extraction_turn | _route_conversation() | 1003 | commit_boundary pass |
| MUT-013 | last_admissibility_result | evaluate_commit_boundary() (sys) | 1081 | none — IS the gate result |
| MUT-014 | prior_signal | _route_conversation() | 1116 | commit_boundary pass + dispatch success |
| MUT-015 | last_continuation_verdict | _route_conversation() | 1152,1242 | commit_boundary pass |
| MUT-016 | active_experiment = None | _route_conversation() | 1167 | commit_boundary pass |
| MUT-017 | active_experiment = Record | _route_conversation() | 1183,1222 | commit_boundary pass + closure check |
| MUT-018 | pending_attestation | _dispatch() pre-path | 1416 | commit_boundary pass |
| MUT-019 | dispatch_cleared = True | _dispatch() pre-path | 1424 | MUT-018 complete |
| MUT-020 | dispatch_cleared = False | _dispatch() consume | 1496 | T-007 validation pass |
| MUT-021 | pending_attestation = None | _dispatch() consume | 1522–1547 | unconditional (all paths) |
| MUT-022 | last_permission_decision | _check_permission() | 1734 | pre-routing or commit pass |
| MUT-023 | pending_confirmation | _check_permission() | 1753 | pre-routing or commit pass |
| MUT-024 | last_integrity_result | _check_integrity() | 1899 | unconditional |
| MUT-025 | active_skill = skill | _execute_skill() | 1981 | commit_boundary pass |
| MUT-026 | active_skill = None | _execute_skill() finally | 1990 | unconditional release |

### admissibility_closure.py mutations (neutralization only)

| MUT-ID | Field | Method | Line(s) | Gate Required |
|--------|-------|---------|---------|---------------|
| MUT-027 | dispatch_cleared = False | neutralize_influence_on_block() | 178 | gate block (neutralization) |
| MUT-028 | pending_attestation = None | neutralize_influence_on_block() | 192 | gate block (neutralization) |
| MUT-029 | dispatch_cleared = False | validate_post_execution() | 307 | post-dispatch (neutralization) |
| MUT-030 | pending_attestation = None | validate_post_execution() | 321 | post-dispatch (neutralization) |

Total registered mutations: 30 (MUT-001 through MUT-030)

---

## Registration Rules

1. Every mutation to a forward-affecting app_state field must have a MUT-ID.
2. Any new mutation added to the codebase must be registered here before merging.
3. A mutation without a MUT-ID is unregistered and must be rejected.
4. MUT-IDs are stable — never reassigned or reused after deletion.
5. Deleted mutations must be marked DELETED with the WQ that removed them.

---

## Unregistered Mutation Rejection

At runtime, the mutation surface must be enforced:
- Engineering must implement a registration check before any forward-affecting
  mutation executes.
- If the mutation is not in the registry: raise `UnregisteredMutationError`
  with the field name and call site.
- No warning-only mode — unregistered mutations must hard-fail.

---

## Constraints

- No implicit paths — every mutation has a MUT-ID.
- No bypass risk — unregistered mutations hard-fail.
- admissibility_closure.py mutations are neutralizations only (MUT-027–030) —
  they must never set forward-affecting tokens.
- If violated → bypass risk; invariant can be silently broken.

---

## Authority

This document is the canonical definition for WQ-100.
Engineering must implement UnregisteredMutationError and registration check.
QA must validate: all 30 registered mutations fire correctly; any mutation
outside this registry triggers UnregisteredMutationError.
