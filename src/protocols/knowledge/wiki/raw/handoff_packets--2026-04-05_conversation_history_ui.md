signal: implementation
primary_owner: Engineer
supporting_roles: []
task_goal: >
  Add per-user conversation history accumulation to the UI chat path in
  server/main.py so that multi-turn sessions maintain context across turns.
  Currently both _claude_conversation_handler and _gpt_conversation_handler
  send a single-turn API call (system_context + one user message) with no
  prior turns. The model loses all context on every request, causing it to
  re-ask for information already provided.
inputs:
- innerlight_v_next/server/main.py
- existing _TENANT_* pattern (e.g. _TENANT_PRIOR_SIGNAL, _TENANT_SESSIONS)
  as the reference model for per-user in-memory state
constraints:
- history store must follow the existing _TENANT_* dict pattern: user_id → list
- history must accumulate both user turns and assistant turns in order
- history must be injected as the full messages array on each API call,
  not flattened into the system_context string
- system_context must remain a separate system-role message (not mixed into history)
- do not change the external API contract of _claude_conversation_handler
  or _gpt_conversation_handler — they still receive a payload dict
- do not persist history to disk — in-memory only (matching current _TENANT_* behavior)
- history accumulation must be scoped per user_id (x_user_id header),
  not global
- do not add history to MCP or command (slash) paths — UI surface only
- cap history at a reasonable turn limit to prevent unbounded token growth;
  use 20 turns (40 messages) as the default, configurable via env var
  INNERLIGHT_HISTORY_LIMIT if present
- do not modify runtime_entrypoint_wired.py — change is server-layer only
stop_condition:
- _TENANT_CONVERSATION_HISTORY dict exists, keyed by user_id
- each entry is a list of {"role": "user"|"assistant", "content": str} dicts
- both _claude_conversation_handler and _gpt_conversation_handler pass full
  history to the API call on each turn
- assistant response is appended to history after each successful API call
- history is scoped per user_id and does not bleed across tenants
- history is capped at INNERLIGHT_HISTORY_LIMIT (default 20 turns)
- the re-asking behavior demonstrated in the reported conversation is
  no longer reproducible in a multi-turn UI session
handoff_to: QA
