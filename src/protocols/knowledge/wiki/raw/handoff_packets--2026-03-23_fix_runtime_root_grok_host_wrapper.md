# role_handoff_schema

signal: implementation
primary_owner: Engineering
supporting_roles:

- qa-tester
- runtime-truth-keeper

task_goal: Correct RUNTIME_ROOT in grok_host_wrapper.py so that _runtime_files_present() resolves to real file locations and slash-first command routing is no longer permanently dead

inputs:

- innerlight_v_next/runtime/host_shims/grok/grok_host_wrapper.py

context:

- RUNTIME_ROOT is currently set to `Path(__file__).resolve().parent`, which resolves to the grok/ subdirectory
- _runtime_files_present() checks for runtime_entrypoint_wired.py, host_router.py, and command_registry.md at that path
- None of those files exist in grok/; they live at runtime/entry/, runtime/router/, and canonical/commands/ respectively
- Result: _runtime_files_present() always returns False; slash-first command routing is permanently disabled

constraints:

- Fix RUNTIME_ROOT to point to the actual runtime root so the guard can resolve correctly
- No other files may be modified
- No changes to logic, routing behavior, or any other function

stop_condition:

- RUNTIME_ROOT in grok_host_wrapper.py no longer points to the grok/ subdirectory
- _runtime_files_present() is capable of resolving to real file paths
- No other changes were made to grok_host_wrapper.py or any other file

handoff_to: qa-tester
