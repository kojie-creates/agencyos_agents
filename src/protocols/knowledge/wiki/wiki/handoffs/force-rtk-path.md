---
authority: derived
type: handoff
date: 2026-03-23
from: Product Steward
to: QA Tester
---

# Force RTK Path

Task goal: Create a bounded validation scenario in `workspace/` that satisfies a real QA pass and triggers runtime-truth-keeper execution automatically.

## Inputs

- `innerlight_v_next/workspace/` (target output location)
- `innerlight_team/roles/role_descriptions.md` (QA tester and runtime-truth-keeper handoff rules)
- `innerlight_team/schemas/role_handoff_schema.md`

## Constraints

- Do not create files solely to prove execution
- Artifact must represent real bounded task outcome
- Scope limited to `workspace/` — do not modify runtime source files
- Artifact must be structured to allow QA tester to validate and return `ready_for_truth_validation`

## Stop Condition

- A bounded workspace artifact is created that QA tester can validate
- QA returns `ready_for_truth_validation`

## Outcome

not stated in source
