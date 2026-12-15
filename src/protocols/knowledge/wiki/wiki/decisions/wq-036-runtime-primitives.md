---
authority: derived
type: decision
date: 2026-03-31
source: raw/wq-036-decision-memo.md
status: closed
---

# WQ-036 — Runtime Primitives Decision Memo

**Hooks · Skills · MCP**
Investigation only — no behavior changes in this work item.

---

## Investigation Note

The files listed in the original work item (`memory_core/derived_store.py`, `staleness.py`, `embedding_pipeline.py`, `event_filter.py`, `projections/summary.py`, `projections/pattern.py`) do not exist in the current codebase. They represent the planned full system architecture — not the current prototype.

This memo maps lifecycle behaviors from what does exist (prototype runner, harness, context formatter, Obsidian boundary spec) and projects the hook model forward into the planned system. No behavior was inferred beyond what is already specified or implemented.

---

## Part 1 — Implicit Lifecycle Triggers

These behaviors already fire in the running system (prototype). None are formally named or observable from outside their respective modules.

See `raw/wq-036-decision-memo.md` for full hook map and skills/MCP mapping.

---

## Status

Closed. Investigation complete. Hook naming and formalization deferred to planned full system implementation.
