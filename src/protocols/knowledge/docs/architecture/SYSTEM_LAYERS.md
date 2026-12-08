# InnerLight — System Layers

Status: Canonical
Owner: InnerLight OS
Purpose: Describe the layered architecture of the InnerLight runtime and the separation of responsibility across all system layers.

---

## Layer Overview

The InnerLight runtime is organized into four primary layers. Each layer has a distinct role. The layers must not be merged or collapsed.

```
canonical/        definition layer — source of truth, not execution
runtime/          execution layer — wired boundary and active code
distributions/    external packaging — runpacks only
docs/             human-readable guidance — install and layer reference
```

---

## canonical/

**Role:** Definition layer. Source of truth. Not execution.

This layer owns the meaning of every command, schema, routing rule, adapter contract, builder contract, wrapper spec, and theme reference.

No Python execution files belong here.

Sub-layers:

| Folder | Contents |
|---|---|
| `commands/` | Command registry — the only valid command surface |
| `schemas/` | Output contracts for every registered command |
| `router/` | Router design spec, implementation brief, and conversation mediation contract (non-command path authority) |
| `adapters/` | Generic adapter (shared) and GPT adapter (host-specific) |
| `host/` | Host wrapper enforcement specification |
| `builder/` | Artifact builder contract for `/client` |
| `themes/` | PDF theme reference — approved theme modes |
| `governance/` | Role chain governance — role rules, execution permissions, signal definitions, escalation, context discipline, validation authority, transport boundary, and skill boundary declarations |
| `identity/` | Runtime identity definitions — IDENTITY.md, SOUL.md, USER.md |

**Authority order** (when files conflict):

1. `commands/command_registry.md` — command validity
2. `schemas/innerlight_schemas.md` — output structure
3. `builder/artifact_builder.md` — artifact build execution
4. `adapters/generic_adapter.md` — shared runtime behavior
5. `host/host_wrapper_spec.md` — host orchestration and enforcement
6. `router/conversation_mediation_contract.md` — non-command path mediation authority (governs the conversational branch only; the slash-first activation boundary defined in `command_router.md` is upstream and unaffected)

---

## runtime/

**Role:** Execution layer. Wired runtime boundary. No canonical markdown definition files here.

Sub-layers:

| Folder | Contents |
|---|---|
| `entry/` | Runtime entrypoint (`runtime_entrypoint_wired.py`) and bootstrap launcher |
| `router/` | Router implementation (`host_router.py`), deprecated shim, and theme compliance validation sweep (`host_router_theme_compliance.py`) |
| `state/` | State initialization, directory creation, host environment resolver |
| `build/` | Build and render execution: handoff packets, delta handoff, client renderer, artifact server |
| `resolution/` | Profile resolution logic |
| `diagnostics/` | Friction mapper, host parity validation sweep |
| `agents/` | Active agent mapper and all support agents |
| `host_shims/gpt/` | GPT-specific execution shims: wrapper, kernel state, runtime append, runtime snapshot, artifact handoff, handoff validation |

**Execution path** (for a slash command arriving at the GPT host):

```
user input
-> gpt_host_wrapper.process_user_turn(...)
-> runtime_entrypoint_wired.handle_user_turn(...)
-> HostRouter.route(...)
-> command schema + builder execution
-> command output
```

**Locked runtime truths — do not alter:**

- `command_registry.md` is command authority
- `innerlight_schemas.md` defines output contracts
- slash-first activation boundary stays intact
- `artifact_handoff` remains blocked in shared runtime
- host-specific promotion occurs only in host shim layer
- shared runtime remains strict and host-neutral

---

## distributions/

**Role:** External packaged snapshots only. One runpack per target.

```
distributions/
└── runpacks/
    └── gpt_v1_candidate/
```

The runpack contains only the minimum required files to run the wired runtime in the GPT host environment. It is not a mirror of the full source.

Required runpack contents:

- runtime entrypoint and bootstrap launcher
- host router implementation
- state init and host environment resolver
- friction mapper and support utilities (handoff, delta, agent mapper)
- client renderer
- all agent files
- GPT host shims (wrapper, kernel state, runtime append, snapshot, artifact handoff)
- `command_registry.md` and `innerlight_schemas.md` as required canonical references

Not included in runpack:

- deprecated shims
- local dev utilities (artifact server)
- diagnostics validation sweeps
- `host_router_theme_compliance.py` (theme compliance validation sweep — not execution-critical; excluded even though it resides in `runtime/router/` rather than `runtime/diagnostics/`)
- canonical spec-only markdown (router docs, adapter docs, host spec, builder spec, theme reference)

---

## workspace/

**Role:** Non-authoritative future work area. Leave mostly empty.

Do not treat workspace as source. Do not place runtime files here.

---

## runtime_state/

**Role:** Transient runtime-generated data. Not source. Not authoritative.

This layer holds data produced by the runtime during execution — including profiles and session state. It is not a development staging area and must not be used as source for any canonical definition or runpack artifact.

| Folder | Contents |
|---|---|
| `profiles/` | Runtime-resolved profile data |

**Constraints:**

- Do not place execution code here
- Do not treat contents as authoritative
- Do not include in runpacks
- Distinct from `workspace/` (dev-staging) and `runtime/state/` (state initialization code)

---

## archive/

**Role:** Reserved. Empty unless explicitly populated.

Do not populate from source by default.

---

## docs/

**Role:** Human-readable guidance only.

| File | Source |
|---|---|
| `INSTALL.md` | Derived from `INNERLIGHT_BOOTSTRAP_README.md` — bootstrap setup guidance |
| `SYSTEM_LAYERS.md` | This file — layer reference |

---

## work_queue.md

**Canonical path:** `innerlight_v_next/work_queue.md`

**Role:** Operational intake state. Lives at the project root, above all sub-layers. Not a runtime file, canonical definition, distribution artifact, or human-readable guide. Must not be moved into any sub-layer.

**Per-role access rules:**

| Role | Access |
|---|---|
| Product Steward | READ + WRITE — selects open items; updates status on route and close |
| Architect | READ only |
| Engineering | READ only |
| qa-tester | READ only |
| runtime-truth-keeper | READ only |
| distribution-packager | NO ACCESS — not a packaging input |

---

## InnerLight_Claude_Handoff.md

**Canonical path:** `innerlight_v_next/InnerLight_Claude_Handoff.md`

**Role:** Authoritative build reference. Lives at the project root, above all sub-layers. Not a runtime file, canonical definition, distribution artifact, or human-readable guide. Must not be moved into any sub-layer.

**Authority scope:** Source-of-truth for all implementation decisions. All roles treat this document as the governing specification before building, routing, or validating any InnerLight behavior.

**Governed domains:**

| Domain | Description |
|---|---|
| Product behavior | What InnerLight is, what it accepts, and what it must not be |
| Runtime behavior | Signal processing pipeline, single-signal enforcement, archetype mapping, and response types |
| UI states | Required elements and behavior for Home, Chat, Agents, and Sessions surfaces |
| Storage model | Session structure and signal → resolution pair storage |
| Implementation constraints | What must not be built, exposed, improvised, or extended beyond the spec |

**Per-role access rules:**

| Role | Access |
|---|---|
| Product Steward | READ — governs task classification and scope validation |
| Architect | READ — governs structural decisions and authority alignment |
| Engineering | READ — governs implementation scope and constraints |
| qa-tester | READ — governs validation criteria |
| runtime-truth-keeper | READ — governs truth validation against declared behavior |
| distribution-packager | NO ACCESS — not a packaging input |

---

## Import Path Note

After migration, all Python files in `runtime/` reference each other by flat name (e.g. `from friction_mapper import ...`, `from host_router import HostRouter`). These imports assume a flat directory layout — which was the original source structure.

In the new layered structure, cross-module imports will fail unless one of the following is applied:

1. A `sys.path` patch is added at each module's entry point pointing to each required subdirectory
2. Package `__init__.py` files are added to each `runtime/` subdirectory
3. Imports are updated to use relative or qualified paths

This is a known post-migration task. See the migration report for the full list of import/path issues requiring resolution.

---

## Migration Date

2026-03-22
