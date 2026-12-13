---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: QA Tester
---

# Validate Grok Host Shim Integration

Task goal: Validate Grok host shim against integration verification checklist. Run all five checks against team project structure and report pass/fail per check. Surface any failures as new work queue items.

## Inputs

- `runtime/host_shims/grok/grok_host_wrapper.py`
- `runtime/host_shims/grok/response_guard.py`
- `canonical/adapters/grok_adapter.md`
- `innerlight_team/roles/` (for role and command definitions)

## Validation Checks

1. **Slash-first routing** — `/runtime` enters command mode; `run /runtime` stays conversation
2. **Startup ack suppression** — `suppress_startup_ack=True` swallows Grok acks
3. **Terminal bleed trim** — `status: blocked` response has no conversational text after it
4. **/verify suite** — Grok wrapper must not trigger `run /runtime` escalation failure
5. **Import check** — `from runtime.host_shims.grok.grok_host_wrapper import process_user_turn` (confirm no regression)

## Constraints

- No implementation changes in scope — validation only
- Do not fix any failures; report as new queue items
- Do not expand scope to adjacent rules or unrelated artifacts
- Do not inspect `handoff_packets/` or prior-run artifacts

## Stop Condition

- Pass/fail report per check produced
- Any failures documented as new work queue items

## Outcome

not stated in source
