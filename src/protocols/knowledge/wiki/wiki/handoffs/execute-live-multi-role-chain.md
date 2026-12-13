---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: Engineering
---

# Execute Live Multi-Role Chain

Task goal: Execute a live multi-role chain (Engineering → QA tester → runtime-truth-keeper) using the bounded task "Fix RUNTIME_ROOT path in grok_host_wrapper.py" as the driving implementation unit. Evidence must appear in actual runtime outputs — not synthetic trace files.

## Inputs

- `innerlight_v_next/runtime/host_shims/grok/grok_host_wrapper.py`
- `innerlight_v_next/work_queue.md` (queue item: 2026-03-23 — Fix RUNTIME_ROOT path)

## Constraints

- Do not create files solely to prove execution
- Do not create synthetic trace artifacts
- Evidence must come from actual runtime outputs
- Use existing bounded task to drive execution
- Do not satisfy via definition file review

## Stop Condition

- runtime-truth-keeper returns `truth_cleared_final_report` or valid terminal blocker with evidence visible in runtime output

## Outcome

not stated in source
