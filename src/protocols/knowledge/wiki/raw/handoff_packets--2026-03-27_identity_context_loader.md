# Handoff Packet — Load and Inject Canonical Identity Context

**Date:** 2026-03-27
**Routed by:** Product Steward
**Routed to:** Engineering
**Signal:** implementation

---

## Context

`canonical/identity/` now contains three locked authority files:

- `canonical/identity/SOUL.md` — operating principles (signal-first, talking stick, Truth Edge + Meaning Surface, ORIN-BLADE)
- `canonical/identity/IDENTITY.md` — name and identity (Orin Blade)
- `canonical/identity/USER.md` — how the system meets the user (warm/precise, truth over comfort, short/grounded/clear)

These files are defined but not active. The runtime currently has no loader that reads them. Every general conversation turn goes to the model with no identity grounding.

This item makes identity real — moving it from canonical definition into live runtime behavior.

---

## What to Build

### 1. Identity loader — `runtime/identity/identity_loader.py`

A single function: `load_identity_context(runtime_root: Path) -> str`

- Reads `canonical/identity/SOUL.md`, `IDENTITY.md`, `USER.md` relative to `runtime_root`
- Concatenates their content into a single context block
- Wraps the block: `[INNERLIGHT IDENTITY CONTEXT]\n...\n[/INNERLIGHT IDENTITY CONTEXT]`
- If a file is missing: logs a warning via `print(..., file=sys.stderr)`, skips that file, continues
- If all files are missing: returns empty string — never raises, never crashes startup

---

### 2. Load at HostRouter init — `runtime/router/host_router.py`

In `HostRouter.__init__()`, after existing init logic:

```python
from ..identity.identity_loader import load_identity_context
self._identity_context: str = load_identity_context(self.runtime_root)
self.runtime_health_state["identity_context_loaded"] = bool(self._identity_context)
```

---

### 3. Inject in `_handle_general_conversation()` — `runtime/router/host_router.py`

Before forwarding to `conversation_handler`:

```python
def _handle_general_conversation(self, raw_input: str, mediation_summary: JSONDict) -> RouteResult:
    enriched_input = raw_input
    if self._identity_context:
        enriched_input = f"{self._identity_context}\n{raw_input}"

    if self.conversation_handler is None:
        return RouteResult(
            mode="conversation",
            response_text=enriched_input,
            payload={"status": "conversation", **mediation_summary},
        )
    response_text = self.conversation_handler(enriched_input)
    return RouteResult(
        mode="conversation",
        response_text=response_text,
        payload={"status": "conversation", **mediation_summary},
    )
```

Do NOT modify `_handle_system_query()` or `_handle_command_followup()` — they have their own injection paths.

---

### 4. Surface in `/runtime` output — `runtime/entry/runtime_entrypoint_wired.py`

In `_render_runtime()`, add one line after `execution_readiness`:

```python
f"identity_context_loaded: {str(health_state.get('identity_context_loaded', False)).lower()}\n"
```

---

### 5. Package marker — `runtime/identity/__init__.py`

Create an empty `__init__.py` so the new module is importable.

---

## Files to Create

- `runtime/identity/__init__.py` — empty package marker
- `runtime/identity/identity_loader.py` — loader function

## Files to Modify

- `runtime/router/host_router.py` — init + `_handle_general_conversation()`
- `runtime/entry/runtime_entrypoint_wired.py` — `_render_runtime()` field

## Files to NOT Modify

- `canonical/identity/SOUL.md`
- `canonical/identity/IDENTITY.md`
- `canonical/identity/USER.md`
- `_handle_system_query()`
- `_handle_command_followup()`
- Any command routing logic
- Any schema files

---

## Success Criteria

- `load_identity_context()` reads all three files and returns a labelled block
- Missing files are tolerated with a warning — no crash
- `HostRouter.__init__()` loads identity once and stores it
- `runtime_health_state["identity_context_loaded"]` is set correctly
- `_handle_general_conversation()` prepends identity block before `conversation_handler`
- `/runtime` reports `identity_context_loaded: true` when files are present
- `/verify` passes unchanged

## Stop Condition

Implementation complete. QA triggered per canonical lifecycle.
