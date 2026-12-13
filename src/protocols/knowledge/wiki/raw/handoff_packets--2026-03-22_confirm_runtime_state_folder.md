# role_handoff_schema

signal: structural_design
primary_owner: Architect
supporting_roles:

- Product Steward

task_goal: Confirm whether runtime_state/ is a valid independent layer in the InnerLight system or should be merged into workspace/. Produce a structural decision only — no implementation in scope.

inputs:

- innerlight_v_next/work_queue.md (source item: "Confirm runtime_state folder purpose and lifecycle", status: open, 2026-03-22)
- innerlight_v_next/runtime_state/ (directory exists at root; contents should be inspected)
- innerlight_team/roles/role_descriptions.md
- SYSTEM_LAYERS.md (if present in innerlight_v_next — runtime_state/ is currently absent from it)

constraints:

- no implementation changes in scope
- decision only: declare whether runtime_state/ is a valid canonical layer or should be merged into workspace/
- if valid layer: define its purpose, lifecycle, and access rules
- if merged: define which path absorbs it and what the migration boundary is
- do not modify any runtime files
- do not update SYSTEM_LAYERS.md — that is Engineering scope after Architect decision

stop_condition:

- a clear structural decision is produced: valid layer OR merge into workspace/
- decision includes purpose statement, lifecycle definition, and access rules
- output is actionable for Engineering if implementation is later required

handoff_to: Architect
