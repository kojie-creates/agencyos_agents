---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: Engineering
---

# Fix RUNTIME_ROOT in Grok Host Wrapper

Task goal: Correct RUNTIME_ROOT in `grok_host_wrapper.py` so that `_runtime_files_present()` resolves to real file locations and slash-first command routing is no longer permanently dead.

## Context

- RUNTIME_ROOT is currently set to `Path(__file__).resolve().parent`, which resolves to the grok/ subdirectory
- `_runtime_files_present()` checks for `runtime_entrypoint_wired.py`, `host_router.py`, `command_registry.md` at that path
- None of those files exist in grok/; they live at `runtime/entry/`, `runtime/router/`, `canonical/commands/` respectively
- Result: `_runtime_files_present()` always returns False; slash-first command routing is permanently disabled

## Constraints

- Fix RUNTIME_ROOT to point to the actual runtime root
- No other files may be modified
- No changes to logic, routing behavior, or any other function

## Stop Condition

- `_runtime_files_present()` can now resolve correctly to real file locations
- Slash-first command routing is enabled

## Outcome

not stated in source
