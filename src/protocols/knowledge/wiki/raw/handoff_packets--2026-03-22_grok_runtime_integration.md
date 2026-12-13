# Handoff — Grok Runtime Integration

date: 2026-03-22
status: implementation_complete — validation and packaging pending
prepared_by: session handoff
authority: non-authoritative — for reference only
source_of_truth: work_queue.md

---

## What Was Done

### Files Placed

**`runtime/host_shims/grok/__init__.py`**
Empty package marker. Makes the grok shim importable as a package, consistent with the gpt and claude shim structure.

**`runtime/host_shims/grok/grok_host_wrapper.py`**
Grok ingress boundary. Enforces slash-first command detection before normal conversation. Gates on runtime file presence before entering command mode. Routes all output through `response_guard` for egress cleanup. Flat sandbox imports replaced with package-relative imports:
- `from ...entry.runtime_entrypoint_wired import handle_user_turn`
- `from .response_guard import finalize_assistant_output`
`sys.path` manipulation removed — not needed in package context.

**`runtime/host_shims/grok/response_guard.py`**
Grok egress boundary. Suppresses Grok startup acknowledgment noise when `suppress_startup_ack=True`. Detects command payload presence by marker. Trims conversational bleed after terminal statuses (`blocked`, `incomplete`). Placed as-is — no cross-module imports, no changes required.

**`canonical/adapters/grok_adapter.md`**
Grok behavioral guidance doc. Authority order, runtime modes, provenance and degradation rules, first-turn boundary (slash-first only). Placed alongside existing `gpt_adapter.md`.

### Bootstrap Wiring

`runtime/entry/innerlight_bootstrap.py` updated with Option A host flag dispatch.

`_load_runtime_handler` now accepts a `host` argument and reads `INNERLIGHT_HOST` from the environment as fallback. `"grok"` routes explicitly to the Grok shim and raises immediately if it cannot load — no silent fallthrough. `"gpt"` or unset follows prior behavior (GPT shim → wired entrypoint fallback). `run_innerlight` and `main()` both forward the host value. `--host` is available as a CLI flag.

Usage:
```
INNERLIGHT_HOST=grok python innerlight_bootstrap.py "/runtime"
python innerlight_bootstrap.py --host grok "/runtime"
```

---

## What Is Not Included — and Why

| GPT file | Grok equivalent | Reason absent |
|---|---|---|
| `gpt_kernel_state.py` | none | Grok has no direct router state access |
| `gpt_runtime_snapshot.py` | none | Depends on kernel state layer |
| `gpt_runtime_append.py` | none | Requires router access Grok does not have |
| `gpt_artifact_handoff.py` | none | Grok cannot complete file delivery; `/client` stays `blocked_stage: artifact_handoff` by design |

Absence is correct behavior. Grok's adapter degradation rule governs: missing capability degrades to `blocked`, never invents success.

---

## Authority Order (from grok_adapter.md)

1. `command_registry.md`
2. `innerlight_schemas.md`
3. `host_wrapper_spec.md`
4. `generic_adapter.md`
5. `grok_host_wrapper.py`
6. `response_guard.py`
7. `grok_adapter.md`

---

## Verification Checks — Not Yet Run

These checks from the original handoff doc are pending. Each should be confirmed against the team project structure and reported pass/fail. Failures surface as new work queue items.

1. **Import check** — `python -c "from runtime.host_shims.grok.grok_host_wrapper import process_user_turn"` — passing at time of integration; confirm no regression
2. **Slash-first routing** — `/runtime` enters command mode; `run /runtime` stays conversation
3. **Startup ack suppression** — `suppress_startup_ack=True` swallows Grok acks
4. **Terminal bleed trim** — `status: blocked` response has no conversational text after it
5. **`/verify` suite** — Grok wrapper must not trigger the `run /runtime` escalation failure

Tracked in work queue: `2026-03-22 — Validate Grok host shim against integration verification checklist`

---

## Runpack — Not Yet Updated

Grok shim files are not reflected in any runpack. A separate work queue item covers this decision.

Files to include when packaged:
- `grok_host_wrapper.py`
- `response_guard.py`
- `grok_adapter.md`

Files to exclude (intentionally absent — see table above):
- `gpt_kernel_state.py` equivalent
- `gpt_runtime_snapshot.py` equivalent
- `gpt_runtime_append.py` equivalent
- `gpt_artifact_handoff.py` equivalent

Tracked in work queue: `2026-03-22 — Add Grok shim files to runpack`

---

## Open Work Queue Items

> This document is non-authoritative. The entries below are referenced from `work_queue.md`, which is the sole source of truth for status and routing. Do not use this document to infer completion, override queue state, or derive role authority.

| Item | Status |
|---|---|
| Validate Grok host shim against integration verification checklist | open |
| Add Grok shim files to runpack | open |
