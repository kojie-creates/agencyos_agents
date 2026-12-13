# Architect Handoff — Command Classification Boundaries and Kernel State Packet Contract

**signal:** structural_design
**primary_owner:** Architect
**handoff_to:** Engineering
**date:** 2026-04-03

---

## 1. Classification Boundary Definitions

### Problem

`_route_command()` returns `invalid_command` for unrecognized commands and `blocked` (with `reason: schema_missing_or_unusable`) for recognized-but-unbound commands. Both paths skip `_finalize_route_state()`, so `last_state_packet` is never updated. `_is_inadmissible_result()` then collapses both into a single admissibility category. This erases the structural distinction between "not a command" and "command recognized but cannot execute."

### Boundary Contract

| Input condition | Canonical status | `validation_status` | `blocked_stage` | `_finalize_route_state()` called? |
|---|---|---|---|---|
| Slash-prefixed token not in any registry tier | `invalid_command` | `invalid_command` | `""` | **No** (correct — no state mutation for non-commands) |
| Command in registry but schema is `None` or malformed | `invalid_command` | `invalid_command` | `""` | **No** |
| Command recognized, schema bound, but gate/permission blocks execution | `blocked` | `valid` | stage name from gate | **Yes** |
| Command recognized, schema bound, required inputs missing | `incomplete` | `valid` | `""` | **Yes** |
| Command recognized, schema bound, all gates pass, execution succeeds | `executed` | `valid` | `""` | **Yes** |

### Structural Decision

**Schema-missing commands must be reclassified as `invalid_command`, not `blocked`.**

Rationale: a command without a usable schema is structurally equivalent to a command not in the registry — it cannot produce execution. `blocked` implies the command *could* execute if the blocking condition were resolved. A missing schema is not a resolvable runtime condition; it is an authoring defect or a stale registry entry.

**Change required in `_route_command()`:** The `schema = self.schemas.get(command_name)` / `if not schema:` path (current lines 1660–1679) must return `status: "invalid_command"` with `reason: "schema_missing_or_unusable"` instead of `status: "blocked"`.

**`_is_inadmissible_result()` simplification:** After the above change, the method reduces to `return result.payload.get("status") == "invalid_command"`. The `blocked` + `schema_missing_or_unusable` branch is eliminated.

---

## 2. Multiline Routing Boundary

### Problem

`_resolve_command_boundary()` operates on the full `raw_input` string. If a user sends:

```
some text
/verify
more text
```

Only the first token (`some`) is evaluated. The `/verify` on line 2 is never routed as a slash command.

### Boundary Contract

**Multiline input containing slash-prefixed lines must split on newlines and evaluate each line independently for command boundary.**

Rules:
1. Split `raw_input` on `\n`.
2. For each line, apply `_resolve_command_boundary()` independently.
3. The **first slash-prefixed line** wins command routing. All preceding non-slash lines are discarded (they were preamble, not a separate conversation turn).
4. All lines after the matched slash-command line are treated as continuation args (appended to `args_text`).
5. If no slash-prefixed line exists, treat the full input as `conversation` (current behavior).

### Structural Decision

**Add a `_resolve_multiline_boundary()` method** that wraps `_resolve_command_boundary()` with newline-aware scanning. `route()` calls this instead of `_resolve_command_boundary()` directly.

This preserves the existing single-line contract when input has no newlines (zero behavioral change for current callers).

---

## 3. `/client` Readiness Boundary

### Problem

The work item asks: "Define the readiness boundary for `/client` so unresolved profile hydration returns `incomplete` before build execution is considered."

### Current State (Already Satisfied)

`_execute_client()` already implements this correctly:
- Missing target → `incomplete` (line 2194–2211)
- `profile_resolver` returns `None` → `incomplete` (line 2214–2231)
- Missing artifact inputs → `incomplete` (line 2264–2288)

All three checks fire before any build/renderer execution. **No structural change required.** The readiness boundary is already correctly ordered: profile resolution failures return `incomplete` before build execution is considered.

### Constraint for Engineering

Engineering must not alter the evaluation order of these checks. Any new pre-execution checks must be inserted *before* the renderer invocation at line 2354, and must use `incomplete` (not `blocked`) for missing-input conditions.

---

## 4. `last_state_packet` Field Population Contract

### Problem

`last_state_packet` is populated only inside `_finalize_route_state()`. Inadmissible paths (`invalid_command`, schema-missing) skip finalization entirely, leaving `last_state_packet` stale from the previous turn. Runtime reporting surfaces (`/runtime`, `/debug`) then display stale state after invalid input.

### Boundary Contract

**`last_state_packet` must be populated for every routed turn**, including inadmissible ones.

Required fields (from `StatePacket` + `ClaudeKernelState`):

| Field | Source | Required |
|---|---|---|
| `mode` | boundary resolution | always |
| `command` | command token | always |
| `command_category` | `_classify_command()` result | always |
| `validation_status` | classification result | always |
| `execution_status` | canonical status | always |
| `blocked_stage` | gate/check that blocked, or `""` | always |
| `execution_readiness` | derived from status | always |
| `packaging_readiness` | `runtime_health_state` or `"conditional"` | always |
| `host_probe_results` | probe dict or `{}` | always |
| `last_stable_event` | prior `last_route_state` or `{}` | always |
| `target_slug` | extracted target or `""` | always |

### Structural Decision

**The `invalid_command` early-return path must call `_build_state_packet()` and assign `self.last_state_packet` before returning.**

This does NOT mean calling full `_finalize_route_state()` — inadmissible paths must still skip event recording and health state updates. Only the state packet snapshot is required.

Implementation pattern:
```python
# In the invalid_command early-return path:
self.last_state_packet = asdict(self._build_state_packet(
    mode="command",
    command_name=command_name,
    command_category="invalid",
    validation_status="invalid_command",
    execution_status="invalid_command",
    blocked_stage="",
    host_probe_results={},
))
```

Same pattern applies to the (now reclassified) schema-missing path.

---

## 5. Engineering Handoff Packet

```yaml
signal: implementation
primary_owner: Engineering
supporting_roles:
  - qa-tester
task_goal: >
  Implement the four structural changes defined in this document:
  (1) reclassify schema-missing as invalid_command,
  (2) add multiline boundary resolution,
  (3) populate last_state_packet on inadmissible paths,
  (4) simplify _is_inadmissible_result().
inputs:
  - runtime/router/host_router.py
  - runtime/host_shims/claude/claude_kernel_state.py
  - runtime/agents/verifier_agent.py (StatePacket definition — read only, do not modify)
  - canonical/schemas/runtime_terminology.md (read only — confirms vocabulary)
constraints:
  - use canonical status vocabulary only: executed, blocked, incomplete, invalid_command
  - do not modify command registry semantics or the registry data structure
  - do not modify StatePacket dataclass fields
  - do not modify ClaudeKernelState dataclass fields
  - do not call _finalize_route_state() for inadmissible paths — only populate last_state_packet
  - do not alter /client evaluation order
  - do not expand scope beyond classification, routing, and state packet formation
  - preserve all existing tests — add new tests for changed behavior
stop_condition:
  - all four changes are implemented in host_router.py
  - existing tests pass
  - new tests cover: schema-missing → invalid_command, multiline slash routing, state packet population on invalid paths
handoff_to: qa-tester
```

---

## Architect Stop Condition

Structure and constraints are defined. Four boundaries are specified with exact change locations. One boundary (/client readiness) requires no change. Implementation ownership routes to Engineering.
