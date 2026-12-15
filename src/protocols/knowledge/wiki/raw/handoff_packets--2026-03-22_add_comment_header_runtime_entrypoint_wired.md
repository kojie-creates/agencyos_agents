# role_handoff_schema

signal: implementation
primary_owner: Engineering
supporting_roles:

- qa-tester
- runtime-truth-keeper

task_goal: Add a single-line comment `# InnerLight runtime entrypoint` at the top of runtime/entry/runtime_entrypoint_wired.py

inputs:

- innerlight_v_next/runtime/entry/runtime_entrypoint_wired.py

constraints:

- Add only the comment `# InnerLight runtime entrypoint` as the first line of the file
- No other changes to the file are permitted
- No other files may be modified

stop_condition:

- The comment `# InnerLight runtime entrypoint` is present as the first line of runtime/entry/runtime_entrypoint_wired.py
- No other changes were made

handoff_to: qa-tester
