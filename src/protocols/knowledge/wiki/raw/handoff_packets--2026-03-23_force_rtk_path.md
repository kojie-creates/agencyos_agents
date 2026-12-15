# role_handoff_schema

signal: implementation
primary_owner: Engineering
supporting_roles:

- qa-tester
- runtime-truth-keeper

task_goal: Create a bounded validation scenario in workspace/ that satisfies a real QA pass and triggers runtime-truth-keeper execution automatically.

inputs:

- innerlight_v_next/workspace/ (target output location)
- innerlight_team/roles/role_descriptions.md (qa-tester and runtime-truth-keeper handoff rules)
- innerlight_team/schemas/role_handoff_schema.md

constraints:

- Do not create files solely to prove execution — artifact must represent a real bounded task outcome
- Do not create synthetic trace artifacts
- Scope is limited to workspace/ — do not modify runtime source files
- Artifact must be structured to allow qa-tester to validate it and return ready_for_truth_validation

stop_condition:

- A bounded workspace artifact is created that qa-tester can validate and return ready_for_truth_validation

handoff_to: qa-tester
