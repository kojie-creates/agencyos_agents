# role_handoff_schema

signal: implementation
primary_owner: Engineering
supporting_roles:

- qa-tester

task_goal: Add an explicit named exclusion entry for host_router_theme_compliance.py in SYSTEM_LAYERS.md so its omission from runpacks is formally documented and unambiguous.

inputs:

- innerlight_v_next/work_queue.md (source item: "Add explicit exclusion rule for host_router_theme_compliance.py", status: open, 2026-03-22)
- innerlight_v_next/docs/SYSTEM_LAYERS.md (target document)
- innerlight_v_next/handoff_packets/2026-03-22_host_router_theme_compliance_exclusion.md (architectural decision — embedded)

constraints:

- Do not modify host_router_theme_compliance.py
- Do not change actual runpack composition — the file is already correctly excluded
- Do not move host_router_theme_compliance.py — location is not in scope
- Make exactly two additive changes to SYSTEM_LAYERS.md only:
  1. In the runtime/router/ sub-layer table row, add host_router_theme_compliance.py to the contents description (e.g. "Router implementation (host_router.py), deprecated shim, and theme compliance validation sweep")
  2. In the distributions/ "Not included in runpack" list, add an explicit named entry: "host_router_theme_compliance.py (theme compliance validation sweep — not execution-critical)"
- No other files may be modified
- No structural changes to layer definitions

stop_condition:

- SYSTEM_LAYERS.md contains an explicit named reference to host_router_theme_compliance.py in both the runtime/router/ sub-layer description and the distributions/ exclusion list
- No other files were changed
- The exclusion rationale (diagnostics/validation sweep, not execution-critical) is stated explicitly

handoff_to: qa-tester
