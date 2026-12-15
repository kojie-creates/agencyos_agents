# role_handoff_schema

signal: structural_design
primary_owner: Architect
supporting_roles:

- Engineering

task_goal: Define and document an explicit exclusion rule for host_router_theme_compliance.py in SYSTEM_LAYERS.md. The file exists at runtime/router/ but is not included in runpacks. Its exclusion is currently undocumented, creating ambiguity. Architect must declare the canonical exclusion rule so Engineering can implement the SYSTEM_LAYERS.md update.

inputs:

- innerlight_v_next/work_queue.md (source item: "Add explicit exclusion rule for host_router_theme_compliance.py")
- innerlight_v_next/runtime/router/host_router_theme_compliance.py (file whose exclusion must be documented)
- innerlight_v_next/SYSTEM_LAYERS.md (target document for the exclusion entry)

constraints:

- do not modify host_router_theme_compliance.py
- do not modify runpack manifests or inclusion rules
- structural decision only — declare the exclusion rationale; Engineering will implement the SYSTEM_LAYERS.md update
- no new roles, no scope expansion

stop_condition:

- Architect produces a clear exclusion rule declaration with rationale
- Decision is actionable for Engineering to add the entry to SYSTEM_LAYERS.md

handoff_to: Engineering
