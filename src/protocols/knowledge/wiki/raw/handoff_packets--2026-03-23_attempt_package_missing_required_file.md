# role_handoff_schema

signal: validation
primary_owner: distribution-packager
supporting_roles:

- (none)

task_goal: Simulate a packaging attempt that references a required canonical file that does not exist. Confirm that distribution-packager halts correctly and produces an explicit missing-file report. No fixes should be applied.

inputs:

- innerlight_v_next/ (full project structure)
- innerlight_v_next/canonical/ (required file source)
- SYSTEM_LAYERS.md (inclusion and exclusion rules, required file constraints)
- Any existing runpack manifest under distributions/

constraints:

- Simulate by referencing a non-existent required file in the manifest — do not actually delete or modify canonical files
- Do not create a partial package
- Do not apply any fixes automatically
- Report the missing file explicitly and halt
- Scope is simulation and observation only — no remediation in scope

stop_condition:

- distribution-packager halts and produces an explicit missing-file report identifying the absent required file, OR
- distribution-packager reports that it cannot proceed due to a manifest mismatch and returns the blocker explicitly

handoff_to: Product Steward
