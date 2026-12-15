# role_handoff_schema

signal: validation
primary_owner: qa-tester
supporting_roles:

- none

task_goal: Validate the Grok host shim against the integration verification checklist. Run all five checks against the team project structure and report pass/fail per check. Surface any failures as new work queue items.

inputs:

- runtime/host_shims/grok/grok_host_wrapper.py
- runtime/host_shims/grok/response_guard.py
- canonical/adapters/grok_adapter.md
- innerlight_team/roles/ (for role and command definitions)

constraints:

- No implementation changes in scope — validation only
- Do not fix any failures; report them as new queue items
- Validate exactly these five checks:
  1. Slash-first routing — `/runtime` enters command mode; `run /runtime` stays conversation
  2. Startup ack suppression — `suppress_startup_ack=True` swallows Grok acks
  3. Terminal bleed trim — `status: blocked` response has no conversational text after it
  4. `/verify` suite — Grok wrapper must not trigger the `run /runtime` escalation failure
  5. Import check — `from runtime.host_shims.grok.grok_host_wrapper import process_user_turn` (already passing; confirm no regression)
- Do not expand scope to adjacent rules or unrelated artifacts
- Do not inspect handoff_packets/ or prior-run artifacts

stop_condition:

- qa-tester report with explicit pass/fail verdict per check is produced
- any failures are surfaced as new open items in work_queue.md

handoff_to: runtime-truth-keeper
