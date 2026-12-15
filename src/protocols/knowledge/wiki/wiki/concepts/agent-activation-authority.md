---
authority: derived
source: raw/router--agent_activation_authority.md
last_updated: 2026-04-06
---

# Agent Activation Authority Contract

## Overview

Defines who may write `agent_topology` in runtime health state, from what evidence, at what lifecycle point, and what clears it. Closes a gap in `conversation_mediation_contract.md`: the revealed agent catalog and mediation enforcement both exist, but write authority for a non-`"none"` `agent_topology` value was not previously defined.

**Source:** `raw/router--agent_activation_authority.md`

## Write Authority

**One authority only: the OS signal classification layer.**

No other layer may write `agent_topology`. Specifically: the model may not write it, the user may not write it directly, the frontend may not write it, and a "revealed" status in the DB record does not automatically activate an agent.

## Evidence Required for a Write

A write to `agent_topology` is justified only when all three conditions are met:

1. **Signal match** — classified session signal matches the `signal` field of a revealed agent in the catalog
2. **Eligibility check** — matched agent has `status = "revealed"` in the catalog
3. **OS evaluation complete** — signal classification has run and produced a deterministic result for this turn

If any condition is unmet, `agent_topology` remains `"none"`. The model's interpretation of user language is not evidence.

## Lifecycle Point

The write must occur **before mediation ingress**, before `_resolve_agent_activation()` reads `agent_topology`:

```
1. Input received
2. OS signal classifier evaluates → writes agent_topology
3. Mediation pipeline runs (_inject_runtime_state → _resolve_agent_activation → ...)
4. Model generation runs under resolved activation constraints
```

The write at step 2 must be synchronous and blocking — not deferred into or after step 3.

## Valid Values

| Value | Meaning |
|---|---|
| `"none"` | No agent active. Base conversational mode. |
| `"declared"` | Agent configured but not yet activated. Reserved for future staged activation. |
| `<agent_signal>` | A specific revealed agent is active. Must be an exact `signal` value from the catalog. |

Never a free-form string.

## What Clears `agent_topology`

Cleared to `"none"` when:
- Signal no longer matches on the next turn's OS classifier evaluation
- Agent deactivated explicitly via a deactivation command or OS event
- Session ends (no cross-session persistence until session continuity is explicitly defined)

Not cleared by user request alone, model suggestion, or passage of turns without re-evaluation.

## Activation Scope

Per-turn by default, with sticky carry-forward. Each turn the OS classifier evaluates independently. Continuous activation requires continuous signal match — there is no implicit session lock.

## Deactivation Requirement

Any implementation of activation must include deactivation. Activation without a defined clear condition is non-compliant with this contract.

## Enforcement Points

| Layer | Responsibility |
|---|---|
| OS signal classifier | Writes `agent_topology` before mediation |
| `_resolve_agent_activation()` | Reads `agent_topology` — does not write it |
| `RuntimeState.agent_topology` | Field exists — default `""` (treated as `"none"`) |
| Revealed agent catalog | Source of eligibility truth — not an activation trigger |
| Model | Never writes or infers `agent_topology` |

## Out of Scope

- Implementation of the OS signal classifier itself (separate work item)
- Session-sticky activation governance (future extension)
- Composition of multiple active agents (not permitted until this contract is fully implemented)
- Manual invocation paths (not permitted until activation authority is stable)
