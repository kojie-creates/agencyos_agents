# WQ-071 — Admissibility Enforcement Coverage Proof Report

Generated: 2026-04-02
Derived from: `coverage_map.md` + static code path analysis

---

## Proof Claim

All state mutation points, influence channels, and execution paths in the InnerLight runtime are fully covered by admissibility enforcement. No unguarded path exists.

---

## Evidence by Enforcement Layer

### Layer 1 — Pre-Routing Gate (WQ-067)

**Claim:** Every route() call is evaluated by `evaluate_pre_routing()` before any dispatch or state mutation.

**Evidence:**
- `host_router.py` line 227: `_pre_route_verdict = self._admissibility_gate.evaluate_pre_routing(self.app_state)` — called unconditionally inside `route()` before any branching
- Line 229: `if not _pre_route_verdict.admissible:` — returns `RouteResult` with `status: blocked` before reaching `_route_conversation()` or `_route_command()`
- Gate fails closed: `AdmissibilityGate.evaluate_pre_routing()` wraps all evaluation in `try/except` returning `admissible=False` on exception
- Covers: re-entrant route() calls (`command_mode_active` check)

**Confirmed:** PASS — No execution path bypasses pre-routing evaluation.

---

### Layer 2 — Commit Boundary Gate (WQ-067)

**Claim:** All three `_dispatch()` call sites are preceded by `evaluate_commit_boundary()` on the same code path.

**Evidence:**

_Path 1 — `_handle_command_followup()`_
- `host_router.py` line 536: `evaluate_commit_boundary()` called
- Line 541: `last_admissibility_result` updated
- Line 542: block path returns before line 579 (attestation issuance)
- Line 579: `dispatch_cleared = True` only reachable after gate pass
- Line 580: `self._dispatch()` — only reachable after gate pass and `dispatch_cleared` set

_Path 2 — `_handle_system_query()`_
- `host_router.py` line 680: `evaluate_commit_boundary()` called
- Line 685: `last_admissibility_result` updated
- Line 686: block path returns before line 723 (attestation issuance)
- Line 723: `dispatch_cleared = True` only reachable after gate pass
- Line 724: `self._dispatch()` — only reachable after gate pass and `dispatch_cleared` set

_Path 3 — `_handle_general_conversation()`_
- `host_router.py` line 842: `evaluate_commit_boundary()` called
- Line 848: `last_admissibility_result` updated
- Line 849: block path returns before line 1191 (attestation issuance)
- Line 1191: `dispatch_cleared = True` only reachable after gate pass
- Line 1192: `self._dispatch()` — only reachable after gate pass and `dispatch_cleared` set

**Confirmed:** PASS — All three dispatch paths guarded. Gate is structurally non-bypassable on each path because the block returns before the dispatch_cleared assignment.

---

### Layer 3 — Non-Bypassable Choke Point (WQ-068)

**Claim:** `_dispatch()` fails closed when `dispatch_cleared` is False, regardless of call origin.

**Evidence:**
- `host_router.py` line 1249: `if not self.app_state.dispatch_cleared:` — first check inside `_dispatch()`; returns `""` (sentinel) immediately if not set
- Line 1255: `self.app_state.dispatch_cleared = False` — one-shot token consumed on first valid entry
- `dispatch_cleared` is initialized to `False` in `AppState` (`app_state.py` line 187)
- `dispatch_cleared` is only set `True` at lines 579, 723, 1191 — all preceded by commit boundary gate pass on their respective code paths
- No other assignment of `dispatch_cleared = True` exists in the codebase

**Confirmed:** PASS — `_dispatch()` is structurally non-bypassable. The one-shot token can only be set by gate-cleared paths.

---

### Layer 4 — Attestation Enforcement (WQ-069)

**Claim:** `_dispatch()` validates attestation before invoking any handler. All failure paths clear `pending_attestation`.

**Evidence:**
- `host_router.py` line 1260: `_attestation = self.app_state.pending_attestation`
- Line 1261: None check — returns `""` if no attestation present
- Lines 1268–1275: structural validation (attester, turn_class, resolved_provider, admissibility_reason, dispatch_sequence > 0)
- Line 1276–1282: structural failure → `pending_attestation = None`, return `""`
- Line 1283–1289: attester mismatch → `pending_attestation = None`, return `""`
- Line 1290–1296: block-reason in admissibility_reason → `pending_attestation = None`, return `""`
- Line 1297–1303: stale sequence → `pending_attestation = None`, return `""`
- Line 1305–1306: pass path → `last_consumed_attestation_sequence` updated, `pending_attestation = None`
- `pending_attestation` issued only at lines 572–578, 716–722, 1183–1189 — all after commit boundary gate pass

**Confirmed:** PASS — Every `_dispatch()` path either validates and consumes attestation or fails closed. No handler is invoked without valid, fresh attestation.

---

### Layer 5 — State Transition Safety (WQ-070)

**Claim:** All forward-affecting state mutations (prior_signal, active_experiment, last_continuation_verdict) are guarded by `validate_state_transition()`.

**Evidence:**

| Mutation | Guard Site | Guard Call |
|---|---|---|
| `prior_signal` | host_router.py line 879 | `validate_state_transition(app_state, "prior_signal")` |
| `active_experiment` (new experiment) | line 985 | `validate_state_transition(app_state, "active_experiment")` |
| `active_experiment` (terminate) | line 930 | `validate_state_transition(app_state, "active_experiment")` |
| `active_experiment` (increment) | line 946 | `validate_state_transition(app_state, "active_experiment")` |
| `last_continuation_verdict` (checkpoint) | line 915 | `validate_state_transition(app_state, "last_continuation_verdict")` |
| `last_continuation_verdict` (clear on new experiment) | line 1005 | `validate_state_transition(app_state, "last_continuation_verdict")` |

All six mutations follow the same pattern: if violation is not None → record event, skip mutation.

**Confirmed:** PASS — No forward-affecting field mutation occurs without `validate_state_transition()` returning None (admissible).

---

### Layer 6 — Influence Path Neutralization (WQ-070)

**Claim:** On every gate block path, `neutralize_influence_on_block()` is called before returning.

**Evidence:**

| Block Site | Neutralization Call |
|---|---|
| Pre-routing block (line 229) | lines 236–243: `neutralize_influence_on_block(app_state, "admissibility_gate_pre_routing")` |
| Commit boundary block — `_handle_command_followup()` (line 542) | lines 550–558: `neutralize_influence_on_block(app_state, "admissibility_gate_commit_boundary")` |
| Commit boundary block — `_handle_system_query()` (line 686) | lines 694–702: `neutralize_influence_on_block(app_state, "admissibility_gate_commit_boundary")` |
| Commit boundary block — `_handle_general_conversation()` (line 849) | lines 857–865: `neutralize_influence_on_block(app_state, "admissibility_gate_commit_boundary")` |

Neutralization explicitly zeros `dispatch_cleared` and `pending_attestation` if somehow present at block time.

**Confirmed:** PASS — All block paths neutralize stale influence tokens before returning.

---

### Layer 7 — Temporal Composition Safety (WQ-070)

**Claim:** Multi-step flow transition boundaries validate temporal composition before proceeding.

**Evidence:**

| Boundary | Guard Site | Guard Call |
|---|---|---|
| Continuation checkpoint | host_router.py line 899 | `validate_temporal_composition(app_state, "continuation_checkpoint")` |
| Experiment initiation | line 974 | `validate_temporal_composition(app_state, "experiment_initiation")` |

Both check `dispatch_cleared` and `pending_attestation` for stale state from a prior incomplete dispatch path.

**Confirmed:** PASS — Multi-step composition is validated at both transition points.

---

### Layer 8 — Post-Execution Integrity (WQ-070)

**Claim:** After every `_dispatch()` call, `validate_post_execution()` confirms dispatch tokens were consumed.

**Evidence:**

| Dispatch Site | Post-Execution Check |
|---|---|
| `_handle_command_followup()` line 580 | line 582: `validate_post_execution(app_state)` |
| `_handle_system_query()` line 724 | line 726: `validate_post_execution(app_state)` |
| `_handle_general_conversation()` line 1192 | line 1194: `validate_post_execution(app_state)` |

**Confirmed:** PASS — Post-execution validation is performed after all three dispatch sites.

---

## Side-Channel Proof

| Channel | Proof |
|---|---|
| No async/background flows | No `asyncio`, `threading`, or `multiprocessing` usage in `host_router.py` — structurally incapable |
| `_last_resolved_provider` | Written at line 490 (audit surface only); not read by any gate, scoring, or routing decision function |
| `runtime_health_state` | Written by `_finalize_route_state()` and `_update_runtime_health_state()`; consumed only by `/debug`/`/runtime` display commands; no routing influence |
| Memory store writes | `_mem_append()`, `_mem_create_event()`, `_record_event()` write-only; not read during the same routing turn for decisions |
| `conversation_handler` / `host_registry` | Invoked only at `_dispatch()` lines 1308–1311; reached only after all 5 dispatch enforcement layers pass |

---

## Final Verdict

| Requirement | Status |
|---|---|
| 100% of state mutation points guarded or structurally incapable | **PASS** |
| 100% of influence channels neutralize inadmissible inputs | **PASS** |
| 100% of execution paths pass through all enforcement layers | **PASS** |
| No side-channel can introduce or propagate inadmissible state | **PASS** |
| Coverage demonstrated from actual code paths (no assumptions) | **PASS** |

**Invariant proven:** All system surfaces are covered by admissibility enforcement. No mutation, influence, or execution path exists outside the guard.
