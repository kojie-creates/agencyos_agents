# Boundary Topology — Admissibility Boundary Enforcement
# WQ-093 — No execution path outside admissibility boundary

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/router/host_router.py, runtime/admissibility/admissibility_closure.py

---

## Purpose

Prove and enforce that no execution path exists outside the admissibility boundary.
Enforcement is runtime-level. No trusted internal paths. No convention-only guarantees.

---

## 1. Mutation Entry Points (Enumerated)

All forward-affecting state mutations on `app_state` occur in exactly two files:

### File: runtime/router/host_router.py

| Line(s) | Field | Context |
|---------|-------|---------|
| 261 | last_integrity_result | integrity check — pre-route |
| 272 | last_admissibility_result | pre-routing gate verdict |
| 369 | command_mode_active = True | command execution lock set |
| 413 | command_mode_active = False | command execution lock released |
| 620 | last_admissibility_result | commit boundary verdict (conversation) |
| 650 | pending_attestation | attestation set before dispatch |
| 658 | dispatch_cleared = True | dispatch clearance set |
| 764 | last_admissibility_result | commit boundary verdict (command) |
| 794 | pending_attestation | attestation set before dispatch |
| 802 | dispatch_cleared = True | dispatch clearance set |
| 880, 904, 916 | pending_confirmation = None | confirmation consumed |
| 1003 | last_extraction_turn | extraction tracking |
| 1081 | last_admissibility_result | commit boundary verdict (system_query) |
| 1116 | prior_signal | signal persistence after dispatch |
| 1152 | last_continuation_verdict | continuation state |
| 1167, 1183, 1222, 1242 | active_experiment | experiment lifecycle |
| 1416 | pending_attestation | attestation set (dispatch path) |
| 1424 | dispatch_cleared = True | dispatch clearance set |
| 1496 | dispatch_cleared = False | clearance consumed inside _dispatch() |
| 1522–1547 | pending_attestation = None | attestation consumed inside _dispatch() |
| 1734 | last_permission_decision | permission check result |
| 1753 | pending_confirmation | confirmation staged |
| 1899 | last_integrity_result | integrity check result |
| 1981, 1990 | active_skill | skill lifecycle |

### File: runtime/admissibility/admissibility_closure.py

| Line(s) | Field | Context |
|---------|-------|---------|
| 178 | dispatch_cleared = False | neutralize stale token on block |
| 192 | pending_attestation = None | neutralize stale attestation on block |
| 307 | dispatch_cleared = False | post-execution cleanup |
| 321 | pending_attestation = None | post-execution cleanup |

Note: admissibility_closure.py mutations are exclusively neutralization/cleanup
on gate-block paths. They do not set forward-affecting tokens — they zero them.
These are within the admissibility boundary by definition.

---

## 2. Single Allowed Mutation Interface

All forward-affecting state mutations must flow through one of these three
gated paths in host_router.py:

```
MutationInterface:
  path_1: route() → evaluate_pre_routing() → [admissible] → _route_command()
           Mutations: command_mode_active, last_admissibility_result

  path_2: route() → evaluate_commit_boundary() → [admissible] → _dispatch()
           Mutations: pending_attestation, dispatch_cleared, prior_signal,
                      last_continuation_verdict, active_experiment,
                      last_admissibility_result

  path_3: route() → evaluate_commit_boundary() → [admissible] → _route_conversation()
           Mutations: last_admissibility_result, last_extraction_turn,
                      pending_confirmation, last_permission_decision,
                      active_skill
```

Any mutation to forward-affecting fields outside these paths is a boundary violation.

---

## 3. Bypass Risk Surface

The following paths represent potential bypass vectors that must be tested:

| Vector | Description |
|--------|-------------|
| debug_hook_direct_write | Debug hooks or introspection interfaces writing app_state directly |
| adapter_shortcut | Adapter layer calling _dispatch() or mutating app_state without going through route() |
| test_harness_direct_mutation | Test code mutating app_state fields outside the gate path |
| admissibility_closure_forward_set | admissibility_closure.py setting (not zeroing) forward-affecting tokens |
| new_file_mutation | Any new file introducing app_state mutations without gate coverage |

---

## 4. Enforcement Rules

- All mutations to forward-affecting fields require a prior gate pass
  (last_admissibility_result.admissible = True).
- No file outside host_router.py and admissibility_closure.py may mutate app_state
  forward-affecting fields.
- admissibility_closure.py may only zero tokens (set to False/None) — never set them.
- Bypass test harness must attempt all five vectors above and confirm all fail.
- Enforcement is runtime-level: gate checks are unconditional and non-bypassable.

---

## 5. Boundary Enforcement Report

**Mutation surface:** 2 files (host_router.py, admissibility_closure.py)
**External mutation files:** 0 found
**Admissibility_closure forward-sets:** 0 found (only zeroing mutations present)
**Gated paths:** 3 (route → pre_routing, route → commit_boundary → dispatch, route → commit_boundary → conversation)
**Ungated forward-affecting mutations:** 0 found

**Finding:** All observed mutations to forward-affecting app_state fields occur
inside gate-cleared paths in host_router.py. admissibility_closure.py mutations
are exclusively neutralizations on block paths. No external mutation files found.

**Bypass test harness scope:** Engineering must implement tests for the 5 vectors
defined in Section 3. All must fail (boundary holds).

---

## Authority

This document is the canonical definition for WQ-093 boundary topology.
Engineering must implement bypass tests against the 5 vectors in Section 3.
QA must validate all 5 bypass vectors fail and enforcement report is accurate.
Do not derive from implementation source alone — verify against this document.
