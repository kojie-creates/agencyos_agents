## Work Item: WQ-056 — Internal Response Gating on Invalid Continuation

**Source:** Architecture discussion following WQ-055 (continuation validation). Post-implementation analysis identified that the system now detects invalid continuation but still generates next-step responses on invalid paths. The missing capability: when ContinuationValidator returns `terminate_and_recompute`, the host model should not produce continuation-style output. Instead, the system should force re-entry into the signal loop and shape the response accordingly.

**Owner:** Engineer

### Goal

When an active experiment is terminated by ContinuationValidator, InnerLight refuses to generate next steps for the invalidated path and instead produces a response that re-enters the signal loop — naming the drift or friction, not continuing as if the experiment is still valid.

### Tasks

1. Add a `terminate_and_recompute` response shaping path in `host_router.py`. When `continuation_verdict.action == "terminate_and_recompute"`, do not modify the existing `response_type` field. Preserve it as-is. Instead, inject machine-readable continuation-control lines into the signal context block that instruct the host model to name what changed, avoid continuation-style output, and re-enter from the current signal.
2. When termination is triggered, inject the following machine-readable lines into the `[INNERLIGHT SIGNAL CONTEXT]` block: `continuation_action: terminate_and_recompute`, `continuation_invalidated: true`, `invalidation_reason: <friction|drift|ambiguous>`, `response_boundary: do_not_continue_prior_experiment`, and a `gating_instruction` line specific to the invalidation type.
3. On termination, if the signal pipeline produced a new dominant signal (drift case), the response should orient to the *new* signal — not attempt to bridge back to the old one. The new signal becomes the active context.
4. On termination via friction (boundary signal), the response must honor the boundary first. No redirect to a new experiment. No reframing. The person said enough — the system holds that. **Precedence rule: if both `friction_detected` and `drift_detected` are true, friction/boundary handling takes precedence over redirecting to a new experiment.**
5. Verify that when `continuation_verdict.action == "continue"`, no response gating occurs — the system behaves identically to pre-WQ-056.
6. Confirm contamination guard still passes — no new sentinel strings leak.

### Files to review

- `runtime/router/host_router.py` — `_handle_general_conversation()`, specifically the WQ-055 checkpoint integration and signal context block assembly
- `runtime/signal/continuation_validator.py` — `ContinuationVerdict` fields (action, friction_detected, drift_detected, reason)
- `canonical/identity/USER.md` — tone constraints for invalidation responses ("truth over comfort", "short, grounded, clear")

### Success criteria

- [ ] `terminate_and_recompute` verdict produces a response shaped for re-entry, not continuation
- [ ] Host model does not generate next steps for an invalidated path
- [ ] Drift termination orients response to the new dominant signal
- [ ] Friction termination holds the boundary — no redirect, no reframing
- [ ] `continue` verdict produces no change in response behavior (backward compatible)
- [ ] `continuation_invalidated` and `invalidation_reason` lines appear in signal context block on termination only
- [ ] Contamination guard remains unaffected
- [ ] No changes to SignalEngine classification logic or token sets
- [ ] No changes to ContinuationValidator logic — this is response-layer only
- [ ] GPT and Claude hosts both respect the same gating constraints (no host-specific branching)

### Constraints

- Do not modify SignalEngine logic (token sets, archetype map, pipeline steps)
- Do not modify ContinuationValidator logic — consume its output, do not change what it produces
- Do not add host-specific branching — gating instructions go into system context uniformly
- Identity files (USER.md, SOUL.md, IDENTITY.md) are locked — read from them but do not modify
- Response gating must work through the system channel — no user-message injection
- Keep signal context block machine-readable — behavioral instructions are additive lines, not prose
- This is internal enforcement only — the system governs its own output, not the user's actions
- The system remains advisory and human-centered — it does not block the user from speaking, only refuses to continue an invalid path itself

### Stop condition

If response gating requires changes to ContinuationValidator's verdict structure or SignalEngine's classification logic, stop and file a separate work item. This ticket is response-layer only.

### Design note

This completes the Path A enforcement model:
1. **WQ-047** — Signal → Archetype → Response type (decision shaping)
2. **WQ-055** — Continuation validation (drift/friction detection)
3. **WQ-056** — Response gating on invalid continuation (internal enforcement)

The system's authority boundary: InnerLight governs what *it* says next. The human governs what *they* do next. That line does not move.
