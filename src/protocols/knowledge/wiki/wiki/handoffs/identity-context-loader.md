---
authority: derived
type: handoff
date: 2026-03-27
from: Product Steward
to: Engineering
---

# Load and Inject Canonical Identity Context

Task goal: Make canonical identity real by moving it from definition (`canonical/identity/`) into live runtime behavior.

## Context

Three locked authority files now exist in `canonical/identity/`:
- `SOUL.md` — operating principles (signal-first, talking stick, Truth Edge + Meaning Surface)
- `IDENTITY.md` — name and identity (Orin Blade)
- `USER.md` — how system meets user (warm/precise, truth over comfort)

These files are defined but not active. Runtime has no loader that reads them. Every general conversation turn goes to model with no identity grounding.

## What to Build

### 1. Identity loader — `runtime/identity/identity_loader.py`

Single function: `load_identity_context(runtime_root: Path) -> str`

- Reads `canonical/identity/SOUL.md`, `IDENTITY.md`, `USER.md`
- Concatenates into single context block
- Wraps: `[INNERLIGHT IDENTITY CONTEXT]\n...\n[/INNERLIGHT IDENTITY CONTEXT]`
- Missing file: logs warning via stderr, skips, continues
- All files missing: returns empty string — never raises or crashes

### 2. Load at HostRouter init — `runtime/router/host_router.py`

In `HostRouter.__init__()` after existing init logic:

```python
from ..identity.identity_loader import load_identity_context
self._identity_context: str = load_identity_context(self.runtime_root)
self.runtime_health_state["identity_context_loaded"] = bool(self._identity_context)
```

### 3. Inject in `_handle_general_conversation()` — `runtime/router/host_router.py`

Before forwarding to `conversation_handler`, prepend identity context:

```python
enriched_input = raw_input
if self._identity_context:
    enriched_input = f"{self._identity_context}\n{raw_input}"
```

## Stop Condition

- `load_identity_context()` reads and wraps canonical identity files correctly
- Context is loaded at HostRouter init
- Context is prepended to general conversation input before model

## Outcome

not stated in source
