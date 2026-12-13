signal: structural_design
primary_owner: Architect
supporting_roles: []
task_goal: >
  Verify and define the authority boundary for dynamic provider routing by
  signal category and response type. Confirm that policy.py is the correct
  authority for per-turn provider selection, that sig_ctx.response_type and
  signal_category are available at the routing call site in server/main.py,
  that handle_user_turn already accepts model_host for per-turn override, and
  whether /runtime already exposes a compatible reporting surface for
  per-turn resolved provider. If /runtime does not, explicitly mark runtime
  reporting as out of scope for the implementation ticket and state what a
  separate observability ticket would need to address. Produce a boundary
  document stating what is confirmed, what is not, and what constraints
  Engineering must respect when implementing.
inputs:
- innerlight_v_next/runtime/providers/policy.py
- innerlight_v_next/server/main.py (lines 555–585 — signal processing and handle_user_turn call)
- innerlight_v_next/runtime/entry/runtime_entrypoint_wired.py (handle_user_turn signature and model_host parameter)
- innerlight_v_next/runtime/entry/health.py (or equivalent — /runtime reporting surface)
- handoff_packets/2026-04-05_dynamic_provider_routing_architect.md (this packet)
constraints:
- do not implement routing logic
- do not modify any files
- verify each assumption directly from source files, not from the draft work item
- verify whether /runtime already exposes a compatible reporting surface; if not,
  mark runtime reporting as out of scope and describe what a separate observability
  ticket would require — do not confirm what is not verified
- boundary document must be expressed as testable ownership rules, not prose recommendations
stop_condition:
- boundary document produced covering all four verification areas
- each assumption confirmed or denied with file-and-line evidence
- Engineering constraints derived from findings are explicitly stated
- /runtime reporting scope explicitly scoped in or out with rationale
handoff_to: Architect
