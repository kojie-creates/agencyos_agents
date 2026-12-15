---
authority: derived
source: raw/docs--SYSTEM_LAYERS.md
last_updated: 2026-04-05
---

# InnerLight System Layers

Status: Canonical definition layer. Describes the layered architecture of InnerLight runtime and separation of responsibility.

## Layer Overview

The InnerLight runtime is organized into four primary layers that must not be merged or collapsed:

| Layer | Role |
|-------|------|
| `canonical/` | Definition layer — source of truth, not execution |
| `runtime/` | Execution layer — wired boundary and active code |
| `distributions/` | External packaging — runpacks only |
| `docs/` | Human-readable guidance — install and layer reference |

## Canonical Layer Authority Order

When files conflict, resolve in this order:
1. `commands/command_registry.md` — command validity
2. `schemas/innerlight_schemas.md` — output structure
3. `builder/artifact_builder.md` — artifact build execution
4. `adapters/generic_adapter.md` — shared runtime behavior
5. `host/host_wrapper_spec.md` — host orchestration and enforcement
6. `router/conversation_mediation_contract.md` — non-command path mediation authority

## Runtime Execution Path (GPT)

```
user input
→ gpt_host_wrapper.process_user_turn(...)
→ runtime_entrypoint_wired.handle_user_turn(...)
→ HostRouter.route(...)
→ command schema + builder execution
→ command output
```

## Locked Runtime Truths

- `command_registry.md` is command authority
- `innerlight_schemas.md` defines output contracts
- Slash-first activation boundary stays intact
- `artifact_handoff` remains blocked in shared runtime
- Host-specific promotion occurs only in host shim layer
- Shared runtime remains strict and host-neutral

## Related Pages

- [docs-install.md](docs-install.md) — bootstrap setup for new projects
- [concepts/host.md](host.md) — host wrapper specification
