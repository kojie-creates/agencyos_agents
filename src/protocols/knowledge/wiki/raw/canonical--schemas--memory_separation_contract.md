# Memory Separation Contract — Canonical Memory and Audit Trace
# WQ-094 — Separate canonical memory and audit trace

Authority: innerlight_v_next/canonical/schemas/
Relates to: runtime/memory/memory_store.py, runtime/memory/memory_access.py

---

## Purpose

Separate operational memory (canonical_memory) from audit trace (audit_trace)
so rejected states cannot influence system behavior while remaining fully
observable for debugging.

No shared structures between stores. No implicit learning from rejected states.

---

## 1. Store Definitions

### canonical_memory

The operational memory store. Contains only admitted memory events — events
produced by turns that passed admissibility evaluation.

```
canonical_memory:
  store_id:      "canonical_memory"
  access:        read-write (append on admitted turns only)
  event_filter:  admitted_only (admissible=true at time of recording)
  influence:     active — may be retrieved and used in system behavior
  persistence:   runtime_state/memory/memory_events.jsonl (existing path)
  schema:        memory_event (existing: what, when, why, who, where, how)
```

### audit_trace

The observability store. Contains all events including rejected states.
Read-only after write. Non-influential — must not be used to drive system behavior.

```
audit_trace:
  store_id:      "audit_trace"
  access:        write-once on all turns; read-only thereafter
  event_filter:  all turns (admitted and rejected)
  influence:     none — explicitly non-influential flag required on each entry
  persistence:   runtime_state/memory/audit_trace.jsonl (new path)
  schema:        audit_event (see Section 2)
```

---

## 2. Audit Event Schema

```
audit_event:
  what:           string        # observable event (mirrors memory_event.what)
  when:           ISO8601       # timestamp
  why:            string        # significance
  who:            string[]      # agents present
  where:          string        # system area
  how:            string        # execution path
  admissible:     bool          # true if turn passed admissibility gate
  non_influential: true         # always true — literal constant, not configurable
  rejection_reason: string | null  # gate failure reason if admissible=false; null otherwise
```

The `non_influential` field must be a literal `true` constant — never derived,
computed, or conditionally set. It is a structural guarantee, not a flag.

---

## 3. Exclusion Rules

**canonical_memory:**
- A memory event must only be appended when `admissible=true` at time of recording.
- Any event from an inadmissible turn must not appear in canonical_memory.
- No retroactive correction — if a turn is later found inadmissible, its
  already-admitted events are an implementation error, not a retrospective fix target.

**audit_trace:**
- Every turn produces an audit_event regardless of admissibility.
- Rejected turn audit_events carry `admissible=false` and `rejection_reason`.
- Admitted turn audit_events carry `admissible=true` and `rejection_reason=null`.
- audit_trace entries must never be read by memory_access.py or any retrieval path.

---

## 4. Access Rules

```
canonical_memory:
  readers:    memory_access.py, memory_retrieval.py, persistent_context.py
  writers:    memory_store.append() — only on admitted turns
  prohibited: audit_trace entries may not enter this store

audit_trace:
  readers:    debugging tools, /debug command, observability layer only
  writers:    audit write path (new) — on every turn, admitted or not
  prohibited: retrieval paths (memory_access.py, memory_retrieval.py) must
              not read from audit_trace; system behavior must not be derived
              from audit_trace contents
```

---

## 5. Cross-Contamination Prevention

- Stores use separate file paths: no shared JSONL file.
- No shared in-memory list between stores.
- Retrieval functions (bounded_query, read_all, get_all_events) must only
  operate on canonical_memory — never on audit_trace.
- If a retrieval function is called with an audit_trace source, it must raise
  an explicit error, not silently return audit data.

---

## Constraints

- No shared structures between trace and memory.
- No implicit learning from rejected states.
- audit_trace is read-only after write — no mutation, no deletion.
- canonical_memory admits only admissibility-cleared events.
- If violated → rejected states leak into system behavior, or observability is lost.

---

## Authority

This document is the canonical definition for WQ-094.
Engineering must implement against this contract only.
QA must validate: rejected states absent from canonical_memory, audit_trace
readable but non-influential, no cross-contamination between stores.
Do not derive from implementation source.
