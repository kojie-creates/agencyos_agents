---
authority: derived
type: handoff
date: 2026-03-22
from: Product Steward
to: QA Tester
---

# Validate Runpack Exclusions

Task goal: Confirm that current runpack builds correctly exclude all validation sweep files and dev-only diagnostics, as required by SYSTEM_LAYERS.md exclusion rules.

## Inputs

- `innerlight_v_next/work_queue.md` (source item)
- `innerlight_v_next/canonical/schemas/innerlight_schemas.md` (exclusion rule definitions)
- `innerlight_v_next/distributions/` (actual runpack contents to inspect)
- SYSTEM_LAYERS.md or equivalent (exclusion rules reference)

## Constraints

- No implementation changes in scope
- Validation only — report pass/fail per exclusion rule
- Surface any violations as new open queue items; do not fix
- Do not modify any runpack or distribution artifact

## Stop Condition

- QA report produced with explicit pass/fail verdict per exclusion check
- Any violations reported as findings; none silently suppressed

## Outcome

not stated in source
