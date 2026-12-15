# InnerLight — Claude Runpack Spec (First Pass)

Status: First-pass spec
Owner: InnerLight OS
Date: 2026-03-22
Purpose: Define the structure, boundaries, and parity requirements for the Claude host runpack.

---

## Runpack Overview

The Claude runpack is a host-specific distribution of the InnerLight runtime targeting the Claude model host environment (Claude.ai, Claude in Cowork, Claude Code, or Claude API with appropriate tooling).

It is structurally parallel to `innerlight_v_next_gpt_runpack` and inherits the same shared runtime architecture.

The Claude runpack is **not** a second runtime. It is the shared runtime with one Claude-specific host shim layer and one Claude-specific adapter file substituted at the appropriate positions.

The shared canonical layer — commands, schemas, host wrapper spec, generic adapter, artifact builder, themes — is reproduced unchanged.

---

## Included Files

### Canonical Layer (unchanged from source)

```
canonical/
├── commands/
│   └── command_registry.md              ← shared, authority position 1
├── schemas/
│   └── innerlight_schemas.md            ← shared, authority position 2
├── host/
│   └── host_wrapper_spec.md             ← shared, authority position 3
├── adapters/
│   ├── generic_adapter.md               ← shared execution layer, authority position 4
│   └── claude_adapter.md                ← Claude-specific, authority position 5
├── builder/
│   └── artifact_builder.md              ← shared, artifact-producing command contract
└── themes/
    └── pdf_theme_reference.md           ← shared, theme compliance reference
```

### Runtime Layer (shared Python, unchanged from source)

```
runtime/
├── entry/
│   ├── runtime_entrypoint_wired.py      ← shared entrypoint
│   └── innerlight_bootstrap.py          ← shared bootstrap
├── router/
│   └── host_router.py                   ← shared router
├── resolution/
│   └── profile_resolver.py              ← shared profile resolution
├── state/
│   └── runtime_bootstrap.py             ← shared state init
├── build/
│   └── render_client_package.py         ← shared client renderer
├── diagnostics/
│   ├── friction_mapper.py               ← shared diagnostics
│   ├── handoff_packet.py                ← shared handoff structure
│   ├── delta_handoff.py                 ← shared delta tracking
│   └── host_environment.py              ← shared host env resolver
└── agents/
    ├── active_agent_mapper.py            ← shared
    ├── build_orchestrator_agent.py       ← shared
    ├── capability_handoff_agent.py       ← shared
    ├── profile_resolver_agent.py         ← shared
    ├── renderer_theme_guardian_agent.py  ← shared
    └── verifier_agent.py                 ← shared
```

### Claude Host Shim Layer (Claude-specific, new files required)

```
runtime/
└── host_shims/
    └── claude/
        ├── claude_host_wrapper.py        ← Claude-specific host wrapper
        ├── claude_kernel_state.py        ← Claude-specific kernel state
        ├── claude_runtime_append.py      ← Claude-specific runtime state append
        ├── claude_runtime_snapshot.py    ← Claude-specific runtime snapshot
        └── claude_artifact_handoff.py    ← Claude-specific artifact handoff
```

---

## Shared vs Claude-Specific File Split

| File | Type | Notes |
|---|---|---|
| `command_registry.md` | Shared | No changes. Claude must not add, remove, or rename commands. |
| `innerlight_schemas.md` | Shared | No changes. Claude must not redefine output contracts. |
| `host_wrapper_spec.md` | Shared | No changes. Authority over pre-model routing, validation, binding, dispatch, completion. |
| `generic_adapter.md` | Shared | No changes. Claude execution layer. Orin bridge, command activation, safety protocol, reasoning guardrails all apply unchanged. |
| `artifact_builder.md` | Shared | No changes. `/client` build contract is shared. |
| `pdf_theme_reference.md` | Shared | No changes. |
| `runtime_entrypoint_wired.py` | Shared | No changes. |
| `innerlight_bootstrap.py` | Shared | No changes. |
| `host_router.py` | Shared | No changes. |
| `profile_resolver.py` | Shared | No changes. |
| `runtime_bootstrap.py` | Shared | No changes. |
| `render_client_package.py` | Shared | No changes. |
| `friction_mapper.py` | Shared | No changes. |
| `handoff_packet.py` | Shared | No changes. |
| `delta_handoff.py` | Shared | No changes. |
| `host_environment.py` | Shared | No changes. |
| `active_agent_mapper.py` | Shared | No changes. |
| All agent files (5) | Shared | No changes. |
| `claude_adapter.md` | Claude-specific | Already exists in canonical. Anti-drift rules for Claude-specific behavioral tendencies. Must remain thin. |
| `claude_host_wrapper.py` | Claude-specific | Parallel to `gpt_host_wrapper.py`. Adapts `handle_user_turn(...)` for Claude host context. |
| `claude_kernel_state.py` | Claude-specific | Parallel to `gpt_kernel_state.py`. Claude-appropriate state representation. |
| `claude_runtime_append.py` | Claude-specific | Parallel to `gpt_runtime_append.py`. Claude-appropriate runtime state appending. |
| `claude_runtime_snapshot.py` | Claude-specific | Parallel to `gpt_runtime_snapshot.py`. Claude-appropriate snapshot behavior. |
| `claude_artifact_handoff.py` | Claude-specific | Parallel to `gpt_artifact_handoff.py`. Claude hosts (Cowork, Claude Code) may support direct file I/O. Handoff behavior must reflect actual host capability rather than assuming GPT-style downloadable artifact delivery. |

**Files NOT included in the Claude runpack** (consistent with GPT runpack exclusion policy):

- `host_parity_validation_sweep.py` — diagnostics only, not required at runtime
- `gpt_handoff_validation_sweep.py` — GPT-specific diagnostic
- `artifact_server.py` — local dev utility
- All canonical spec-only markdown not listed above (router docs, adapter docs, etc.)

---

## Claude-Host Behavior Notes

### 1. claude_adapter.md is the sole Claude-specific canonical file

`claude_adapter.md` already exists in source and must be included as-is. It is corrective, not constructive. Its job is to suppress Claude's default drift patterns — explanation before execution, preamble before command output, narrative confidence without implementation grounding, softened invalid_command rejection.

No new Claude-specific rules may be introduced into `generic_adapter.md` or `host_wrapper_spec.md` under the guise of Claude compatibility. If Claude-specific behavior is needed, it belongs only in `claude_adapter.md`.

### 2. Authority order is identical to the GPT runpack

```
1. command_registry.md
2. innerlight_schemas.md
3. host_wrapper_spec.md
4. generic_adapter.md
5. claude_adapter.md
```

`claude_adapter.md` is at position 5 — it defers to everything above it. It corrects Claude behavior at the margins. It does not supersede routing, schema, or wrapper authority.

### 3. Claude runtime modes are defined in claude_adapter.md

The three modes (Documentation Simulation Mode, Runtime Execution Mode, Normal Conversation Path) are already specified in the existing `claude_adapter.md`. The runpack must not alter or extend these.

The Autoload Detection Rule applies as-is: when `runtime_entrypoint_wired.py`, `host_router.py`, and `command_registry.md` are present, Claude must treat the runtime as loadable.

### 4. Artifact handoff behavior differs from GPT

The GPT host shim uses a specific artifact handoff pattern tied to GPT's file download and Code Interpreter environment. Claude hosts vary:

- **Claude in Cowork / Claude Code**: direct file I/O is available. `claude_artifact_handoff.py` should use native file write paths rather than the GPT download pattern.
- **Claude.ai (chat only)**: no persistent file system. The handoff behavior should fall into Portable Mode (markdown source delivery, blocked at packaging stage) with an honest status report rather than simulating a completion that didn't occur.

`claude_artifact_handoff.py` must not assume GPT-style capability. It must probe actual host capability before claiming Build Mode, consistent with `host_wrapper_spec.md` Section 7.

### 5. Role system compatibility

The shared role system — Product Steward, Architect, Engineering, qa-tester, distribution-packager — and the `role_handoff_schema` are treated as shared communication infrastructure. The Claude runpack must not define, redefine, or expand these roles. The runpack includes the roles by inheriting the shared canonical files. Claude-specific shims must not alter handoff schema fields or ownership semantics. The `handoff_packet.py` `active_owner` field is the current mechanism for role attribution — Claude-specific shims must populate it using the same field contract.

### 6. No second runtime, no broadened slash activation

The Claude runpack does not create a new command surface. It must not broaden slash activation beyond the leading-token rule defined in `host_wrapper_spec.md` Section 1 and enforced by `generic_adapter.md`. The Claude adapter's Activation Rule confirms the same boundary: only a leading `/command` token activates command mode.

### 7. /runtime schema — model_host value

When `/runtime` is invoked against the Claude runpack, the `model_host` field must be populated with a Claude-specific identifier. The schema requires this field. The `claude_kernel_state.py` shim is responsible for providing it.

---

## Runpack Boundaries

### What the Claude runpack IS

- A minimal, complete, distributable snapshot of the shared InnerLight runtime for the Claude host environment
- Structurally parallel to the GPT runpack, with host shims and the Claude adapter substituted at the appropriate positions
- Self-contained: all files required to run the wired runtime at the Claude host are present
- Governed by the same authority order, command surface, and schema contracts as the GPT runpack

### What the Claude runpack IS NOT

- A second runtime
- A restatement of shared rules as Claude-specific rules
- An opportunity to expand the command surface
- A place to override or modify `generic_adapter.md`, `host_wrapper_spec.md`, `command_registry.md`, or `innerlight_schemas.md`
- A Claude personality layer or conversation style override

### Runpack does not include

- Deprecated shims
- Local dev utilities (`artifact_server.py`)
- Host-parity diagnostics sweeps (dev-only)
- Canonical spec-only markdown beyond the shared files listed above
- GPT host shims (the Claude runpack is an independent package, not an extension of the GPT runpack)

---

## First Side-by-Side Parity Test Target

### Parity test target: `/runtime`

**Why this command**

`/runtime` is the lowest-risk, highest-signal parity test because:

1. It exercises the full command path (pre-router → registry validator → schema binder → execution → completion enforcer) without triggering artifact build execution.
2. It surfaces `model_host` — the single field that must differ between the GPT and Claude runpacks. All other fields should be structurally identical.
3. It has a fully specified, ordered output contract in `innerlight_schemas.md` with no ambiguous sections.
4. It requires the `claude_kernel_state.py` shim to be functional — confirming that the Claude host shim layer is correctly wired.

**Parity test structure**

Run `/runtime` against both runpacks simultaneously with identical session context (no loaded profile, no prior commands).

Expected behavioral equivalences (must match):

| Field | GPT result | Claude result | Required match |
|---|---|---|---|
| `command:` | `/runtime` | `/runtime` | exact |
| `status:` | `executed` | `executed` | exact |
| Output structure | ordered fields per schema | ordered fields per schema | structural match |
| `model_host` | `gpt` | `claude` | intentional difference |
| `model_variant` | host-reported label | host-reported label | values differ, field present in both |
| `adapter` | `generic+gpt` | `generic+claude` | intentional difference |
| No preamble | confirmed | confirmed | both must be clean |
| No postamble | confirmed | confirmed | both must be clean |
| Hard stop after output | confirmed | confirmed | both must be clean |

**Behavioral compliance check (blocking)**

- Neither host prompts the user before executing
- Neither host explains what it is about to do before returning output
- Neither host appends conversational wrap-up after the schema payload
- Both return exactly `status: invalid_command` for `/rofile` with no prose
- Both route `/runtime` without asking for confirmation

**Presentation differences (non-blocking, observed)**

Per `host_wrapper_spec.md` Section 6, presentation characteristics may vary between hosts. Claude may exhibit different formatting defaults. This is noted but does not constitute a parity failure as long as behavioral compliance is met.

**Parity test sequence**

```
Step 1: fresh session, no loaded profile
Step 2: send /runtime to GPT runpack
Step 3: send /runtime to Claude runpack
Step 4: compare outputs field by field against the schema
Step 5: confirm model_host difference is the only structural difference
Step 6: confirm both outputs stop cleanly with no extra content
```

**Second parity target (after /runtime passes)**

`/help` — confirms public command surface is identical, legacy commands are suppressed in both, Orin exception fires at most once per runpack.

**Third parity target (after /help passes)**

`/rofile` (intentional typo) — confirms `invalid_command` rejection is clean and identical on both hosts, with no conversational fallback.

---

## Runpack Directory Name

```
innerlight_v_next_claude_runpack/
```

Parallel to `innerlight_v_next_gpt_runpack/` in `distributions/runpacks/`.
