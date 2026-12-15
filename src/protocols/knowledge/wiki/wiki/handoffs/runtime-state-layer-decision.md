---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: Architect
---

# Runtime State Layer — Structural Decision

Task goal: Declare `runtime_state/` as a valid independent layer in InnerLight and define its purpose, lifecycle, and access rules for encoding into SYSTEM_LAYERS.md.

## Inputs

- `innerlight_v_next/work_queue.md` (source item)
- `innerlight_v_next/docs/SYSTEM_LAYERS.md` (`runtime_state/` currently absent)
- `innerlight_v_next/runtime_state/` (exists at root; contains `profiles/` subdirectory, currently empty)
- `innerlight_v_next/workspace/` (for reference — non-authoritative future work area)

## Constraints

- `runtime_state/` is NOT merged into `workspace/` — workspace/ is non-authoritative
- `runtime_state/` is NOT merged into `runtime/` — runtime/ contains execution code only
- `runtime_state/` is a fifth valid root-level layer alongside canonical/, runtime/, distributions/, docs/
- Contents are transient by definition — not source, not canonical, not packaged
- `runtime_state/` must never appear in runpacks
- `runtime_state/` must never be treated as authoritative input by any role

## Stop Condition

- SYSTEM_LAYERS.md updated with `runtime_state/` section defining:
  - Purpose: transient runtime data written during execution (profiles, session state)
  - Lifecycle: written at runtime, not persisted to source, not packaged
  - Access rules: runtime/ code may write; all other roles read-only or no access

## Outcome

declared valid independent layer; documented in SYSTEM_LAYERS.md
