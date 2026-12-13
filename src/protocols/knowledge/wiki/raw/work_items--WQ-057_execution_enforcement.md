## Work Item: WQ-057 — Execution Enforcement at Scoped System Boundaries

**Source:** Architecture discussion following WQ-056 (response gating). The system can now detect and refuse to continue invalid paths in its own output. The next step: enforce at execution boundaries where the system directly acts — blocking system-initiated actions (commands, tool calls) when continuation state is invalid.

**Owner:** Engineer

### Goal

Introduce execution enforcement at `_route_command()` — the single chokepoint for all system-initiated actions. When an active experiment has been terminated by ContinuationValidator, system-executed commands are blocked until the signal loop re-establishes valid state.

The system observes human decisions (advisory). It enforces its own actions (gated).

### Pre-decisions

1. **Verdict persistence:** Add `last_continuation_verdict` to AppState so the enforcement gate has direct access to the verdict with full diagnostic fields. The verdict is currently transient (computed per-turn in `_handle_general_conversation`). Persisting it gives the command gate access without re-derivation.

2. **First enforcement surface:** `_route_command()` in host_router.py. It is the single chokepoint for all system-initiated actions and already has the gate chain pattern (permission_check → skill_dispatch_hook → dispatch). The continuation admissibility check slots as gate 3 in this chain.

### Tasks

1. Add `last_continuation_verdict: ContinuationVerdict | None` to AppState. Default None. Set after every continuation checkpoint in `_handle_general_conversation`.
2. Add continuation admissibility gate in `_route_command()`, after `permission_check` and `_skill_dispatch_hook`, before dispatch:
   - If `last_continuation_verdict` is not None and `action == "terminate_and_recompute"`: block execution.
   - If `last_continuation_verdict` is None or `action == "continue"`: allow execution (backward compatible).
   - If no `active_experiment` exists: allow execution (no enforcement without experiment context).
3. Return structured enforcement response on block:
   - `execution_blocked: true`
   - `block_reason: invalid_continuation`
   - `invalidation_reason: <friction|drift|ambiguous>` (from verdict)
   - `required_action: reenter_signal_loop`
4. Add observability: log enforcement decisions via `_record_event` and surface in `_finalize_route_state` for `/debug`.
5. Verify backward compatibility:
   - No active experiment → allow
   - `continue` verdict → allow
   - No verdict (None) → allow
   - Only `terminate_and_recompute` blocks
6. Confirm no bypass paths exist — all command execution flows through the gate.

### Precedence rule

If both `friction_detected` and `drift_detected` are true in the verdict, friction takes precedence in the enforcement response (consistent with WQ-056).

### Files to change

- `runtime/router/app_state.py` — add `last_continuation_verdict` field
- `runtime/router/host_router.py` — persist verdict + add admissibility gate in `_route_command()`

### Files to review (read only)

- `runtime/signal/continuation_validator.py` — ContinuationVerdict structure
- `runtime/router/host_router.py` — existing gate chain in `_route_command()` (permission_check, skill_dispatch_hook)

### Success criteria

- [ ] Execution is blocked when `last_continuation_verdict.action == "terminate_and_recompute"`
- [ ] Blocked execution returns structured enforcement response with all 4 fields
- [ ] No enforcement applied when no experiment is active
- [ ] No enforcement applied when verdict is `continue`
- [ ] No enforcement applied when verdict is None
- [ ] All command execution flows through the gate (no bypass)
- [ ] Enforcement decision is observable via `/debug`
- [ ] WQ-055 and WQ-056 behaviors remain unchanged
- [ ] SignalEngine and ContinuationValidator logic untouched
- [ ] Host neutrality maintained (no host-specific branching)
- [ ] No enforcement on human input or conversational flow
- [ ] Existing tests pass

### Constraints

- Do not introduce global enforcement across all system behavior
- Do not modify SignalEngine or ContinuationValidator logic
- Do not move enforcement into conversational response shaping (that's WQ-056)
- Do not block or restrict human input
- Enforcement occurs only at `_route_command()` (scoped, allowlist-based)
- Keep enforcement logic external to the core reasoning loop
- Maintain separation: human decisions → observed, system actions → enforceable

### Stop condition

If implementation requires changing ContinuationValidator schema, modifying SignalEngine logic, or introducing enforcement outside `_route_command()`, stop and create a new work item.

### Design principle

Observe human decisions. Enforce system actions.
Enforcement is scoped, explicit, and traceable.
Legitimacy remains primary — enforcement follows.

### Design note

This completes the execution governance stack:
1. **WQ-047** — Signal → Archetype → Response type (decision shaping)
2. **WQ-055** — Continuation validation (drift/friction detection)
3. **WQ-056** — Response gating on invalid continuation (internal enforcement)
4. **WQ-057** — Execution enforcement at system boundaries (action gating)

The authority line: InnerLight governs what it says (WQ-056) and what it executes (WQ-057). The human governs what they choose. That line does not move.
