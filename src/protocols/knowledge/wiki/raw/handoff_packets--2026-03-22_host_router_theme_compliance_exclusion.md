# role_handoff_schema

signal: boundary_definition
primary_owner: Architect
supporting_roles:

- Engineering

task_goal: Declare an explicit exclusion rule for host_router_theme_compliance.py in SYSTEM_LAYERS.md so its omission from runpacks is formally documented and unambiguous.

inputs:

- innerlight_v_next/work_queue.md (source item: "Add explicit exclusion rule for host_router_theme_compliance.py", status: open, 2026-03-22)
- innerlight_v_next/docs/SYSTEM_LAYERS.md (target document — distributions/ section and runtime/router/ sub-layer entry)
- innerlight_v_next/runtime/router/host_router_theme_compliance.py (confirmed present at runtime/router/)

architectural_decision:

- host_router_theme_compliance.py is a diagnostics/compliance validation sweep file
- It lives in runtime/router/ alongside host_router.py but is NOT an execution-critical runtime component
- SYSTEM_LAYERS.md already excludes "diagnostics validation sweeps" from runpacks at the category level
- The ambiguity exists because the file's location (runtime/router/) does not match the runtime/diagnostics/ sub-layer, making the category-level rule non-obvious for this file
- The exclusion boundary is already correct — no runpack composition change is required
- What is missing is an explicit named reference that closes the documentation gap

constraints:

- Do not modify host_router_theme_compliance.py
- Do not change actual runpack composition — the file is already correctly excluded
- Do not move host_router_theme_compliance.py to runtime/diagnostics/ — location is not in scope
- Engineering must make exactly two additive changes to SYSTEM_LAYERS.md only:
  1. In the runtime/router/ sub-layer table row, add host_router_theme_compliance.py to the contents description (e.g. "Router implementation (host_router.py), deprecated shim, and theme compliance validation sweep")
  2. In the distributions/ "Not included in runpack" list, add an explicit named entry: "host_router_theme_compliance.py (theme compliance validation sweep — not execution-critical)"
- No other files may be modified
- No structural changes to layer definitions

stop_condition:

- SYSTEM_LAYERS.md contains an explicit named reference to host_router_theme_compliance.py in both the runtime/router/ sub-layer description and the distributions/ exclusion list
- No other files were changed
- The exclusion rationale (diagnostics/validation sweep, not execution-critical) is stated explicitly

handoff_to: Engineering
