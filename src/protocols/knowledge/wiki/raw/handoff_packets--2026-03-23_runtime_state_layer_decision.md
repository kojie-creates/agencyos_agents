# role_handoff_schema

signal: structural_design
primary_owner: Architect
supporting_roles:

- Engineering

task_goal: Declare runtime_state/ as a valid independent layer in the InnerLight system and define its purpose, lifecycle, and access rules for encoding into SYSTEM_LAYERS.md.

inputs:

- innerlight_v_next/work_queue.md (source item: "Confirm runtime_state folder purpose and lifecycle", status: open, 2026-03-22)
- innerlight_v_next/docs/SYSTEM_LAYERS.md (runtime_state/ is absent from layer definitions)
- innerlight_v_next/runtime_state/ (exists at root; contains profiles/ subdirectory, currently empty)
- innerlight_v_next/workspace/ (defined as non-authoritative future work area — not a valid merge target)

constraints:

- runtime_state/ is NOT merged into workspace/ — workspace/ is non-authoritative and explicitly not for runtime data
- runtime_state/ is NOT merged into runtime/ — runtime/ contains execution code only; runtime_state/ holds transient data written at execution time
- runtime_state/ is a fifth valid root-level layer alongside canonical/, runtime/, distributions/, docs/
- its contents are transient by definition — not source, not canonical, not packaged
- runtime_state/ must never appear in runpacks
- runtime_state/ must never be treated as authoritative input by any role
- Engineering must add a runtime_state/ section to SYSTEM_LAYERS.md — no other files may be modified

stop_condition:

- SYSTEM_LAYERS.md is updated with a runtime_state/ section defining: purpose (transient runtime data written during execution — profiles, session state), lifecycle (written at runtime, not persisted to source, not packaged), and access rules (runtime/ code may write; all other roles read-only or no access)
- no other structural or implementation changes are made

handoff_to: Engineering
