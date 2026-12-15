---
authority: derived
source: raw/docs--INSTALL.md
last_updated: 2026-04-05
---

# InnerLight Bootstrap Installation

Purpose: Drag-and-drop bootstrap for initializing InnerLight in a new project environment.

## Key Concepts

- **Enforced entry point**: Ensures all user input flows through the runtime boundary instead of falling into normal chat
- **Bootstrap requirement**: Copying files alone is insufficient; a single enforced entry point is required for slash commands to activate
- **Path requirement**: Runtime must initialize through `handle_user_turn()` boundary

## Setup

Place `innerlight_bootstrap.py` in the same folder as:
- `runtime_entrypoint_wired.py`
- `host_router.py`
- `command_registry.md`
- `innerlight_schemas.md`

Optional but preferred: `gpt_host_wrapper.py`

## Validation

Test with:
```bash
python innerlight_bootstrap.py "/help"
```

Expected result starts with: `command: /help` and `status: executed`

## Related Pages

- [docs-system-layers.md](docs-system-layers.md) — system architecture and layer definitions
- [concepts/host.md](host.md) — host wrapper specification and enforcement
