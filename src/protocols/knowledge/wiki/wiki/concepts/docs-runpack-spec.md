---
authority: derived
source: raw/docs--claude_runpack_spec.md, raw/docs--grok_runpack_manifest.md
last_updated: 2026-04-05
---

# InnerLight Runpack Specifications

Purpose: Define structure, boundaries, and parity requirements for host-specific runpacks (Claude, GPT, Grok).

## Runpack Concept

A runpack is a host-specific distribution of the InnerLight runtime targeting a particular model host environment. It is **not** a second runtime; it is the shared runtime with one host-specific host shim layer and one host-specific adapter file substituted at the appropriate positions.

## Shared Content Across All Runpacks

Canonical layer files (unchanged from source):
- `commands/command_registry.md` — shared, authority position 1
- `schemas/innerlight_schemas.md` — shared, authority position 2
- `host/host_wrapper_spec.md` — shared, authority position 3
- `adapters/generic_adapter.md` — shared execution layer, authority position 4
- `builder/artifact_builder.md` — shared, artifact-producing command contract
- `themes/pdf_theme_reference.md` — shared, theme compliance reference

Runtime layer (shared Python, unchanged from source):
- `runtime/entry/` — runtime entrypoint and bootstrap
- `runtime/router/` — router implementation
- `runtime/resolution/` — profile resolution
- `runtime/state/` — state initialization
- `tools/build/` — build and render execution
- `runtime/diagnostics/` — friction mapper and validation
- `runtime/agents/` — active agent mapper and support agents

## Host-Specific Shim Layer

Each host requires its own shim layer at `runtime/host_shims/<host>/`:

### Claude
- `claude_host_wrapper.py`
- `claude_kernel_state.py`
- `claude_runtime_append.py`
- `claude_artifact_handoff.py`
- `claude_handoff_validator.py`

### GPT
- `gpt_host_wrapper.py`
- `gpt_kernel_state.py`
- `gpt_runtime_snapshot.py`
- `gpt_runtime_append.py`
- `gpt_artifact_handoff.py`

### Grok
- `grok_host_wrapper.py`
- `response_guard.py`

**Grok note**: Grok has no kernel state files (`gpt_kernel_state.py` equivalent, etc.). Absence is correct behavior per adapter degradation rule.

## Explicitly Excluded Files

Files present in the source but excluded from all runpacks:
- All canonical adapter docs (e.g., `claude_adapter.md`, `gpt_adapter.md`, `grok_adapter.md`)
- Validation/diagnostics sweep files
- `host_router_theme_compliance.py` (theme compliance validation sweep — not execution-critical)

## Related Pages

- [docs-install.md](docs-install.md) — bootstrap setup
- [docs-system-layers.md](docs-system-layers.md) — layer architecture
