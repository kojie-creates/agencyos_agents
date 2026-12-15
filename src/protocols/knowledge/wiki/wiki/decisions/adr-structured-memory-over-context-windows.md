---
authority: derived
type: decision
date: 2026-03-31
source: raw/adr-structured-memory-over-context-windows.md
status: closed
---

# ADR: Structured Memory Layers Over Brute-Force Context Windows

**Status:** Reinforced. Original decision validated by external market evidence.

---

## Context

Meta's Llama 4 Scout shipped with a 10M token context window at $0.15–0.25/M tokens (4–10x cheaper than frontier APIs). Research confirms the "lost in the middle" problem worsens at scale — a 10M window amplifies the existing LLM retrieval failure mode rather than solving it.

---

## Decision

InnerLight uses structured memory layers — not large context windows — as its memory architecture:

- Pre-session context assembly via structured YAML packets (reflections, threads, decisions, patterns)
- Engine isolation — receives one context packet at session start, processes one turn at a time with no mid-session retrieval
- Post-session artifact emission — structured summarization preserving causality and specificity
- External memory storage — user's vault, not the model's context window

---

## Rationale

Raw context size does not solve retrieval quality. Structured packets preserve causality, keep costs bounded, and keep cognitive ownership with the user.
