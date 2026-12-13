# role_handoff_schema

signal: validation
primary_owner: qa-tester
supporting_roles:

- runtime-truth-keeper

task_goal: Confirm that current runpack builds correctly exclude all validation sweep files and dev-only diagnostics, as required by SYSTEM_LAYERS.md exclusion rules.

inputs:

- innerlight_v_next/work_queue.md (source item: "Validate that runpacks exclude all diagnostics and sweep files", status: open, 2026-03-22)
- innerlight_v_next/canonical/schemas/innerlight_schemas.md (exclusion rule definitions)
- innerlight_v_next/distributions/ (actual runpack contents to inspect)
- innerlight_team/docs/SYSTEM_LAYERS.md or equivalent (exclusion rules reference)

constraints:

- no implementation changes in scope
- validation only — report pass/fail per exclusion rule
- surface any violations as new open queue items; do not fix them
- do not modify any runpack or distribution artifact

stop_condition:

- qa-tester report produced with explicit pass/fail verdict per exclusion check
- any violations reported as findings; none silently suppressed

handoff_to: runtime-truth-keeper
