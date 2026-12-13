# role_handoff_schema

signal: implementation
primary_owner: Engineering
supporting_roles:

- qa-tester
- runtime-truth-keeper

task_goal: Execute a live multi-role chain (Engineering → qa-tester → runtime-truth-keeper) using the bounded task "Fix RUNTIME_ROOT path in grok_host_wrapper.py" as the driving implementation unit. Evidence must appear in actual runtime outputs — not synthetic trace files.

inputs:

- innerlight_v_next/runtime/host_shims/grok/grok_host_wrapper.py
- innerlight_v_next/work_queue.md (queue item: 2026-03-23 — Fix RUNTIME_ROOT path in grok_host_wrapper.py)

constraints:

- Do not create files solely to prove execution
- Do not create synthetic trace artifacts
- Evidence must come from actual runtime outputs
- Use the existing bounded task "Fix RUNTIME_ROOT path in grok_host_wrapper.py" to drive execution
- Do not satisfy via definition file review

stop_condition:

- runtime-truth-keeper returns truth_cleared_final_report or valid terminal blocker with evidence visible in runtime output

handoff_to: Engineering
