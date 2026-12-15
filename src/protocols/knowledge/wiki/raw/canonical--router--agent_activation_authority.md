# Agent Activation Authority Contract

**Status:** canonical
**Replaces:** none (additive to `conversation_mediation_contract.md`)
**Scope:** defines who may write `agent_topology`, from what evidence, at what lifecycle point, and what clears it

---

## 1. The Gap This Closes

`agent_topology` in runtime health state is read by `_resolve_agent_activation()` in the mediation layer before every generation turn. The mediation contract already enforces that activation is OS-determined — not inferred by the model or user.

However, nothing currently writes a non-`"none"` value to `agent_topology`. The revealed agent catalog exists. The mediation enforcement exists. The write authority does not exist.

This contract defines that write authority.

---

## 2. Who May Write `agent_topology`

**One authority only: the OS signal classification layer.**

No other layer may write `agent_topology`. Specifically:

- The model may not write it
- The user may not write it directly
- The frontend may not write it
- The DB record (revealed agent catalog) does not write it implicitly — "revealed" status does not mean "operative"

The OS signal classification layer is the component responsible for evaluating incoming session context and producing a classified signal. That component writes `agent_topology` as a result of its evaluation — not as a side effect of user language.

---

## 3. What Evidence Justifies the Write

A write to `agent_topology` is justified only when **all three conditions are met**:

1. **Signal match** — the classified session signal matches the `signal` field of a revealed agent in the catalog
2. **Eligibility check** — the matched agent has `status = "revealed"` in the catalog
3. **OS evaluation complete** — signal classification has run and produced a deterministic result for the current turn

If any condition is unmet, `agent_topology` remains `"none"`.

The model's interpretation of user language is not evidence. A user asking for "creative help" does not activate the Creation Agent. The OS signal classifier must independently evaluate and classify before any write occurs.

---

## 4. Lifecycle Point of the Write

The write must occur **before mediation ingress** — specifically before `_resolve_agent_activation()` reads `agent_topology` from health state.

Turn lifecycle order:

```
1. Input received
2. OS signal classifier evaluates session context → writes agent_topology
3. Mediation pipeline runs:
   a. _inject_runtime_state()
   b. _resolve_agent_activation()  ← reads agent_topology here
   c. _apply_persona_constraints()
   d. _classify_turn()
4. Model generation runs under resolved activation constraints
```

The write at step 2 must be a synchronous, blocking evaluation. It must not be deferred into or after step 3.

---

## 5. Valid Values for `agent_topology`

| Value | Meaning |
|---|---|
| `"none"` | No agent active. Base conversational mode. |
| `"declared"` | An agent is configured but not yet activated for this turn. Reserved for future staged activation. |
| `<agent_signal>` | A specific revealed agent is active. Value equals the agent's `signal` field (e.g. `"creation"`). |

The value must never be a free-form string. It must be either `"none"`, `"declared"`, or an exact `signal` value from the revealed agent catalog.

---

## 6. What Clears `agent_topology`

`agent_topology` is cleared back to `"none"` when any of the following occur:

1. **Signal no longer matches** — on the next turn, the OS classifier evaluates and finds no eligible agent match
2. **Agent deactivated explicitly** — a future deactivation command or OS event sets it to `"none"`
3. **Session ends** — `agent_topology` does not persist across sessions unless session continuity is explicitly defined (not yet defined)

`agent_topology` is **not** cleared by:
- User request alone
- Model suggestion
- Passage of turns without re-evaluation

---

## 7. Activation Scope

**Per-turn by default, with sticky carry-forward.**

Each turn, the OS classifier evaluates. If the signal still matches, `agent_topology` retains its value. If it no longer matches, it clears.

This means:
- Activation is not re-asserted once and forgotten
- Each turn is an independent evaluation
- Continuous activation requires continuous signal match
- There is no implicit "session lock" that keeps an agent active regardless of signal

Future extension: session-sticky activation (agent locked for session duration regardless of per-turn signal) may be defined separately and must be governed by an explicit session-state write — not by inertia.

---

## 8. Deactivation Is Not Optional

Any implementation of activation must include deactivation. The write path and the clear path must be implemented together. An implementation that activates without a defined clear condition is non-compliant with this contract.

---

## 9. Enforcement Points

| Layer | Responsibility |
|---|---|
| OS signal classifier | Writes `agent_topology` before mediation |
| `_resolve_agent_activation()` | Reads `agent_topology` — does not write it |
| `RuntimeState.agent_topology` | Field exists — default `""` (treated as `"none"`) |
| Revealed agent catalog | Source of eligibility truth — not an activation trigger |
| Model | Never writes or infers `agent_topology` |

---

## 10. What This Does Not Define

- The implementation of the OS signal classifier itself (separate work item)
- How session-sticky activation is governed (future extension)
- Composition of multiple active agents (not permitted until this contract is fully implemented)
- Manual invocation paths (not permitted until activation authority is stable)
