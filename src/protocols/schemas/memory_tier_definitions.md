# Memory Tier Definitions

**Authority:** canonical/schemas/memory_tier_definitions.md
**Status:** authoritative
**Created:** 2026-03-27

---

## Purpose

This document defines the three memory tiers of InnerLight OS and declares their scope
boundaries, visibility rules, operator surfaces, and persistence behavior.

All three tiers are served by `runtime/memory/memory_store.py`. They are not separate
systems — they are distinct scopes and visibility layers within the same memory module.

Memory events recorded in any tier conform to `canonical/schemas/memory_event_schema.md`.
This document does not redefine the event schema; it defines where events live and who
can see them.

---

## Tier 1 — Session Runtime Memory

**Source:** `_store` list in `runtime/memory/memory_store.py`

### Scope

Session-scoped. The `_store` list is populated at module import from the persistent store
(Tier 3) and accumulates new events during the current session. It resets on process
restart, but is immediately restored from Tier 3 at module init via `_load_store()`.

### Persistence behavior

Write-through. Every call to `append()` writes the new event to both `_store` (in-memory)
and `_STORE_FILE` (Tier 3, JSONL on disk). In-memory and persistent stores are kept in sync
on every write. Persistence failure is non-fatal — the in-memory store remains authoritative
for the current session.

### Visibility

Internal to the router layer. Not directly readable by the operator in a structured form.
Exposed as a count via `count()`, which surfaces as `memory_events_recorded` in `/runtime`
output.

### Operator surface

- `memory_events_recorded: N` in `/runtime` output — count only, no event content.

### API

| Function | Behavior |
|---|---|
| `append(event)` | Validate and write event to `_store` + `_STORE_FILE` |
| `count()` | Return current `_store` length |
| `read_all(n=20)` | Return N most recent events from `_store`, most recent first |
| `create_event(...)` | Build a schema-compliant event dict; does not write |

### Constraints

- Do not use as a logging system. Only meaningful state shifts qualify (see selection rule
  in `memory_event_schema.md`).
- Do not read `_store` directly from outside `memory_store.py`. Use the public API.

---

## Tier 2 — Kernel Injection Memory

**Source:** `[INNERLIGHT MEMORY CONTEXT]` block built from `read_all()` in
`runtime/router/host_router.py` → `_handle_general_conversation()`

### Scope

Per-turn. Rebuilt on every general conversation turn from the current Tier 1 state.
Not independently stored. Exists only as a formatted string prepended to the model's
input for the duration of a single turn.

### Persistence behavior

None. Kernel injection memory is derived, not stored. It is rebuilt from Tier 1 on
each call to `_handle_general_conversation()`. There is no separate write path.

### Visibility

Visible to the model via context injection. Not directly readable by the operator as
a standalone output. Injected only into `TURN_CLASS_GENERAL` turns — not injected into
command turns, system query turns, or command followup turns.

### Operator surface

None. The kernel injection block is not exposed via any command output. Its presence
is implied by `identity_context_loaded: true` and `memory_events_recorded: N` in
`/runtime`, but its content is not operator-visible through any current command.

### Injection format

```
[INNERLIGHT MEMORY CONTEXT]
  what:  <event.what>
  when:  <event.when>
  why:   <event.why>
  who:   <event.who (comma-joined)>
  where: <event.where>
  how:   <event.how>
[/INNERLIGHT MEMORY CONTEXT]
```

Capped at 20 most recent events (inherits `read_all(n=20)` default).

### Constraints

- Do not inject into command turns, system queries, or command followup turns.
- Do not expose raw `_store` contents beyond what `read_all()` returns.
- Injection block must not be fabricated — it must derive from real Tier 1 events only.
- Do not increase the injection cap without a deliberate decision about context window impact.

---

## Tier 3 — Persistent Memory

**Source:** `_STORE_FILE` — `runtime_state/memory/memory_events.jsonl`

Path resolution (in priority order):
1. `$INNERLIGHT_ROOT/runtime_state/memory/memory_events.jsonl` (if env var is set)
2. `<project_root>/runtime_state/memory/memory_events.jsonl` (resolved from file location)

### Scope

Cross-session and cross-process. The JSONL file persists memory events across process
restarts. Loaded into Tier 1 at module import via `_load_store()`. Ensures that
`count()` and `read_all()` reflect the full event history, not just the current process.

### Persistence behavior

Append-only JSONL. Each event is written as a single JSON line. Malformed lines are
skipped on load without crashing. The file is created on first write; parent directories
are created automatically. Read-write errors are non-fatal.

### Visibility

Operator-readable via the `/memory` command. Returns the 20 most recent events from
`_store` (which reflects the full Tier 3 history after module init). This is the only
operator-readable memory surface.

### Operator surface

- `/memory` command — returns up to 20 most recent events with full field content.
  Output format: `total_events: N` followed by numbered event blocks.

### Constraints

- Do not modify existing event records. The store is append-only.
- Do not expose the raw JSONL file path to operators or model context.
- Do not treat this as a general-purpose log file.
- Path must be derived from `INNERLIGHT_ROOT` or the module's file location — never
  hardcoded to an absolute path.

---

## Tier 4 — Persistent Context (Semantic Continuity Layer)

**Source:** `runtime_state/memory/persistent_context.md`
**Metadata:** `runtime_state/memory/persistent_context_meta.json`
**Module:** `runtime/memory/persistent_context.py`
**Introduced:** WQ-046

### Scope

Cross-session. Stores durable semantic facts curated from the event stream.
Structurally separate from the raw event JSONL store (Tier 3). Human-editable
markdown with YAML-frontmatter blocks — one fact per block.

### Persistence behavior

Supersession-aware (v2 — WQ-075). When a fact is written with a `topic_key`
that matches an existing active fact, the prior fact is marked superseded
(`status: superseded`, `superseded_at` timestamped) and the new fact is
appended with a `supersedes` pointer. Facts written with `topic_key=null`
follow the v1 append-only path unchanged. Superseded facts remain in the
file — no deletion, full history preserved.

Write semantics:
- `fact_id` = sha256 of normalized fact text (trim, lowercase, collapse spaces)
- Dedup by `fact_id` — duplicate fact_ids are silently skipped
- `last_extracted_session` tracked in `persistent_context_meta.json` to
  prevent double-extraction of the same session
- Supersession: `topic_key` → find active fact with same key → mark superseded → append new with `supersedes` pointer

### Extraction trigger

Explicit `/remember` command, session-end extraction (WQ-073), and
context-pressure extraction (WQ-074). `/remember` is a deliberate
command-surface addition registered in the canonical command registry (WQ-046).

### Visibility

Model-visible via injection at session start (general turns only).
Operator-visible (count + timestamp only) via `/debug`.
Fact content is never dumped to any operator surface.

### Injection format

```
[INNERLIGHT PERSISTENT CONTEXT]
- <fact text>
- <fact text>
[/INNERLIGHT PERSISTENT CONTEXT]
```

Injected before the Tier 2 event window block in `_handle_general_conversation()`.
Capped at 10 facts by fact count (not line count). Only fires on `TURN_CLASS_GENERAL`
turns — same restriction as Tier 2.

### Operator surface

- `/debug`: `persistent_facts: N` and `last_extraction: <ISO | none>` — metadata only,
  no content dump.

### Write target format (v2 — WQ-075)

```yaml
---
fact_id: <sha256 of normalized fact text>
topic_key: <string | null>
extracted_at: <ISO 8601>
source_session: <session_id>
supersedes: <prior_fact_id | null>
status: active | superseded
superseded_at: <ISO 8601 | null>
---
<human-readable fact>
```

v1 blocks (without `topic_key`/`status`/`supersedes`/`superseded_at`) are
parsed with defaults: `topic_key=null`, `status=active`, `supersedes=null`,
`superseded_at=null`. File is human-editable. Pruning is done by deleting
blocks. Diffs cleanly.

### Retrieval behavior (v2 — WQ-075)

`read_facts()` returns only active facts by default. Superseded facts are
excluded from session-start injection but preserved in the file for history.
`include_superseded=True` parameter available for /debug or inspection use.

### Constraints

- `runtime/memory/persistent_context.py` is the sole owner of `persistent_context.md`
  and `persistent_context_meta.json`. No other module reads or writes these files.
- Do not merge Tier 4 injection with the Tier 2 `[INNERLIGHT MEMORY CONTEXT]` block.
- Do not increase the injection cap (10 facts) without a deliberate governance decision.
- Superseded facts are never deleted — full provenance chain preserved.

---

## Tier Relationships

```
Tier 3 (Persistent JSONL)
        │
        │ _load_store() at module import
        ▼
Tier 1 (Session Runtime _store)
        │
        │ read_all() on each general conversation turn
        ▼
Tier 2 (Kernel Injection Block — model context only)

Tier 4 (Persistent Context — persistent_context.md)
        │
        │ read_facts(max_n=10) on each general conversation turn
        │ injected BEFORE Tier 2 block
        ▼
Tier 2 position (injected ahead of Tier 2 in enriched_input)
```

**Tier 3 → Tier 1:** On module import, `_load_store()` reads all events from
`_STORE_FILE` into `_store`. This restores prior session context into the live
in-memory store.

**Tier 1 → Tier 3:** On `append()`, new events are written through to `_STORE_FILE`
immediately. Tier 1 and Tier 3 are kept in sync on every write.

**Tier 1 → Tier 2:** On each general conversation turn, `_handle_general_conversation()`
calls `read_all(n=20)` to build the kernel injection block from the current Tier 1 state.
Tier 2 is always a derived, read-only view of Tier 1.

**Tier 4 → injection:** On each general conversation turn, `_handle_general_conversation()`
calls `persistent_context.read_facts(max_n=10)` to build the persistent context block.
Tier 4 facts are injected before the Tier 2 event window — persistent truth anchors first.

---

## Visibility Summary

| Tier | Name | Operator-visible | Model-visible | Survives restart |
|---|---|---|---|---|
| 1 | Session runtime memory | Count only (`/runtime`) | No (indirectly via Tier 2) | No (restored from Tier 3) |
| 2 | Kernel injection memory | No | Yes (general turns only) | No (rebuilt each turn) |
| 3 | Persistent memory | Yes (`/memory`) | No (indirectly via Tier 1) | Yes |
| 4 | Persistent context | Metadata only (`/debug`) | Yes (general turns, max 10 facts) | Yes |

---

## What Memory Is Not

- Memory tiers are not a signal layer. Signals classify the current turn. Memory records
  past verified state shifts. These are structurally distinct (see `memory_event_schema.md`).
- Memory tiers are not a logging system. Routine executions do not qualify as memory events.
- Memory tiers are not a profile layer. Profile data (`runtime/data/profile_candidates/`)
  is candidate input data for `/client`, not a memory surface.
- Memory tiers are not a handoff packet. Handoff packets carry execution routing state.
  Memory events carry verified behavioral history.

---

## Authority

This file is the canonical definition of InnerLight OS memory tier boundaries. Any new
memory surface or tier must be declared here before being referenced in runtime reporting,
context injection, or operator-facing commands.
