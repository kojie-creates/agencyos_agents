---
authority: derived
type: handoff
date: 2026-04-03
from: Product Steward
to: Architect
---

# Architect — Command Classification Boundaries and Kernel State Packet Contract

Task goal: Define structural decisions for three boundary areas affecting command routing and state management.

## 1. Classification Boundary Definitions

### Problem

`_route_command()` returns `invalid_command` for unrecognized commands and `blocked` (with `reason: schema_missing_or_unusable`) for recognized-but-unbound commands. Both skip `_finalize_route_state()`, so `last_state_packet` is never updated. `_is_inadmissible_result()` collapses both into single admissibility category, erasing structural distinction between "not a command" and "command recognized but cannot execute."

### Boundary Contract

| Input condition | Canonical status | validation_status | blocked_stage | _finalize_route_state() called? |
|---|---|---|---|---|
| Slash-prefixed token not in any registry tier | `invalid_command` | `invalid_command` | `""` | **No** |
| Command in registry but schema is `None` or malformed | `invalid_command` | `invalid_command` | `""` | **No** |
| Command recognized, schema bound, but gate/permission blocks execution | `blocked` | `valid` | stage name | **Yes** |
| Command recognized, schema bound, required inputs missing | `incomplete` | `valid` | `""` | **Yes** |
| Command recognized, schema bound, all gates pass, execution succeeds | `executed` | `valid` | `""` | **Yes** |

### Structural Decision

**Schema-missing commands must be reclassified as `invalid_command`, not `blocked`.**

Rationale: Command without usable schema is structurally equivalent to command not in registry — it cannot produce execution. `blocked` implies command *could* execute if blocking condition resolved. Missing schema is not a resolvable runtime condition; it is an authoring defect.

**Change required in `_route_command()`**: The `schema = self.schemas.get(command_name)` / `if not schema:` path must return `status: "invalid_command"` with `reason: "schema_missing_or_unusable"` instead of `status: "blocked"`.

## 2. Multiline Routing Boundary

### Problem

`_resolve_command_boundary()` operates on full `raw_input` string. Multiline input containing slash-prefixed lines only evaluates first token.

### Boundary Contract

**Multiline input containing slash-prefixed lines must split on newlines and evaluate each line independently.**

Rules:
1. Split `raw_input` on `\n`
2. For each line, apply `_resolve_command_boundary()` independently
3. First slash-prefixed line wins command routing; preceding non-slash lines discarded
4. Lines after matched slash-command are treated as continuation args
5. If no slash-prefixed line exists, treat full input as `conversation`

### Structural Decision

**Add `_resolve_multiline_boundary()` method** wrapping `_resolve_command_boundary()` with newline-aware scanning. `route()` calls this instead of `_resolve_command_boundary()` directly.

## 3. `/client` Readiness Boundary

### Problem

"Define the readiness boundary for `/client` so unresolved profile hydration returns `incomplete` before build execution."

### Current State (Already Satisfied)

`_execute_client()` already implements this correctly: Missing target returns `incomplete`.

## Outcome

not stated in source
