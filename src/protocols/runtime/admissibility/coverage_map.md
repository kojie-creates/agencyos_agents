# WQ-071 — Admissibility Enforcement Coverage Map

Generated: 2026-04-02
Source: Static analysis of `runtime/router/host_router.py`, `runtime/admissibility/admissibility_gate.py`, `runtime/admissibility/admissibility_closure.py`, `runtime/router/app_state.py`

---

## 1. State Mutation Points

All forward-affecting state fields (per WQ-066 structural conditions) must only be mutated after commit boundary gate passes.

| Field | Mutation Site (host_router.py) | Guard Applied | Guard Type |
|---|---|---|---|
| `prior_signal` | line 883 | line 879–882 | `validate_state_transition(app_state, "prior_signal")` |
| `active_experiment` (initiation) | line 989–993 | line 985–988 | `validate_state_transition(app_state, "active_experiment")` |
| `active_experiment` (terminate) | line 934 | line 930–933 | `validate_state_transition(app_state, "active_experiment")` |
| `active_experiment` (increment turn_count) | line 950–955 | line 946–949 | `validate_state_transition(app_state, "active_experiment")` |
| `last_continuation_verdict` (checkpoint) | line 919 | line 915–918 | `validate_state_transition(app_state, "last_continuation_verdict")` |
| `last_continuation_verdict` (new experiment clear) | line 1009 | line 1005–1008 | `validate_state_transition(app_state, "last_continuation_verdict")` |
| `dispatch_cleared` (set True) | lines 579, 723, 1191 | preceded by `evaluate_commit_boundary()` pass on same path | Gate-structural: only reachable after gate pass |
| `dispatch_cleared` (consumed False) | line 1255 (`_dispatch()`) | inside `_dispatch()` choke point | `dispatch_cleared` check at line 1249 |
| `pending_attestation` (set) | lines 572–578, 716–722, 1183–1189 | preceded by `evaluate_commit_boundary()` pass on same path | Gate-structural: only reachable after gate pass |
| `pending_attestation` (consumed None) | lines 1281, 1288, 1295, 1302, 1306 (`_dispatch()`) | inside `_dispatch()` attestation validation | Attestation validation block |
| `last_admissibility_result` | lines 228, 541, 685, 848 | set TO the gate result; used by closure guard | Read-only by closure guard; written only by gate evaluations |
| `attestation_sequence_counter` | lines 571, 715, 1182 | preceded by gate pass | Gate-structural: only reachable after gate pass |
| `last_consumed_attestation_sequence` | line 1305 (`_dispatch()`) | after full attestation validation passes | Inside _dispatch() attestation pass path |
| `command_mode_active` | `_route_command()` enter/exit | IS the reentrance guard; pre-routing gate checks it | `evaluate_pre_routing()` blocks re-entrant route() when True |
| `active_skill` | `set_active_skill()` / `clear_active_skill()` | type-guarded mutation boundary (WQ-042) | `_skill_dispatch_hook` enforces at dispatch |
| `last_permission_decision` | `permission_check()` call | bounded to `_route_command()` after validity checks | Not a forward-routing influence field |
| `last_integrity_result` | after command execution (WQ-053) | set post-dispatch; read-only influence | Not a forward-routing influence field |

**Coverage status: COMPLETE** — All forward-affecting fields (prior_signal, active_experiment, last_continuation_verdict) are gated by `validate_state_transition()` on every mutation path.

---

## 2. Influence Channels

Components that affect routing, scoring, prioritization, or decision surfaces.

| Channel | Consumer | Neutralization Point | Status |
|---|---|---|---|
| `prior_signal` → `signal_engine.process()` persistence scoring | `_handle_general_conversation()` line 834–836 | Mutation guarded at write time (section 1); blocked on inadmissible gate | GUARDED |
| `active_experiment` → `continuation_validator.validate()` | `_handle_general_conversation()` line 898–911 | Mutation guarded at write time; `validate_temporal_composition()` before checkpoint | GUARDED |
| `last_continuation_verdict` → continuation gate in `_route_command()` | line 1528+ (`_skill_dispatch_hook`) | Mutation guarded at write time; continuation gate checks verdict | GUARDED |
| `dispatch_cleared` → `_dispatch()` execution gate | `_dispatch()` line 1249 | One-shot token; only set after commit boundary pass; consumed on first `_dispatch()` entry; neutralized on block (WQ-070) | GUARDED |
| `pending_attestation` → attestation validation in `_dispatch()` | `_dispatch()` lines 1260–1306 | Issued only after gate pass; neutralized on block (WQ-070); consumed on validation pass or fail | GUARDED |
| `signal_ctx` → commit boundary gate input | `evaluate_commit_boundary()` signal_ctx arg | Gate checks `pipeline_applied`, `dominant_signal`, `clarification_needed`; blocks on inconsistent state | GUARDED |
| `last_admissibility_result` → `validate_state_transition()` input | `AdmissibilityClosureGuard.validate_state_transition()` | Written only by gate evaluations; read-only to closure guard | GUARDED |

**Coverage status: COMPLETE** — All influence channels are neutralized at inadmissible input points.

---

## 3. Execution Paths (Routes to _dispatch)

`_dispatch()` is the single execution path for all model generation (WQ-068).

| Path | Pre-Routing Gate | Commit Boundary Gate | Choke Point | Attestation | Post-Execution |
|---|---|---|---|---|---|
| `route()` → `_route_conversation()` → `_handle_command_followup()` → `_dispatch()` | line 227 ✓ | line 536 ✓ | line 1249 ✓ | lines 569–578 / 1257–1306 ✓ | line 582 ✓ |
| `route()` → `_route_conversation()` → `_handle_system_query()` → `_dispatch()` | line 227 ✓ | line 680 ✓ | line 1249 ✓ | lines 713–722 / 1257–1306 ✓ | line 726 ✓ |
| `route()` → `_route_conversation()` → `_handle_general_conversation()` → `_dispatch()` | line 227 ✓ | line 842 ✓ | line 1249 ✓ | lines 1182–1189 / 1257–1306 ✓ | line 1194 ✓ |
| `route()` → `_route_command()` | line 227 ✓ | N/A (no _dispatch call) | N/A | N/A | N/A |

**Coverage status: COMPLETE** — All three `_dispatch()` call sites are covered by all five enforcement layers. `_route_command()` does not call `_dispatch()` and is subject to pre-routing gate only for its execution entry.

---

## 4. Side-Channel Analysis

| Potential Side Channel | Assessment | Status |
|---|---|---|
| Background processes / threads | None exist in the runtime — no async flows, no background threads | STRUCTURALLY INCAPABLE |
| Cached state (`_last_resolved_provider`) | Read-only audit surface; not a routing or scoring input | STRUCTURALLY INCAPABLE |
| `runtime_health_state` dict | Written by finalize/update methods; read for display only; not a gate input | STRUCTURALLY INCAPABLE |
| Memory store writes (`_mem_append`, `_mem_create_event`) | Event recording only; no routing or influence role | STRUCTURALLY INCAPABLE |
| `conversation_handler` / `host_registry` | Invoked only inside `_dispatch()` after all gate layers pass | GUARDED |
| `_skill_dispatch_hook` | Called only from `_route_command()`; blocks on `allowed-tools` violation; continuation gate checked before | GUARDED |

**Coverage status: COMPLETE** — No side-channel or indirect path can introduce or propagate inadmissible state.

---

## Summary

| Surface | Points Enumerated | Guarded or Structurally Incapable | Unguarded |
|---|---|---|---|
| State mutation points | 17 | 17 | 0 |
| Influence channels | 7 | 7 | 0 |
| Execution paths (to _dispatch) | 3 | 3 | 0 |
| Command path (no _dispatch) | 1 | 1 | 0 |
| Side channels | 6 | 6 | 0 |

**Invariant confirmed:** The system is closed under admissibility — no operation can produce, propagate, or be influenced by an inadmissible state through any enumerated path.
