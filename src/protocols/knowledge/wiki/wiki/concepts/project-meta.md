---
authority: derived
source: raw/CLAUDE.md, raw/README.md, raw/OPERATOR_SHEET.md
last_updated: 2026-04-05
---

# Project Meta — Operating Rules, README, and Operator Sheet

Three meta-level documents governing how the InnerLight project is operated.

---

## CLAUDE.md — Work Queue Operating Rules

`raw/CLAUDE.md` defines how LLM agents interact with the work queue in `innerlight_v_next`.

Key rules:
- `work_queue.md` is the only source of truth for selecting and routing work items
- Select only the first open item with `status: open`; process exactly one item per run
- Never inspect `handoff_packets/` or prior-run artifacts for context, status, or existence
- Do not infer authority from past packets or prior runs

Canonical signal names (exact): `implementation`, `structural_design`, `validation`, `resolution`. No variants allowed.

Execution mode controls lifecycle depth: `full` → complete role chain to closure; `lightweight` → stop after first decisive role; `silent` → minimal narration.

---

## README.md — Team System Overview

`raw/README.md` defines the two-repo relationship:

- `innerlight_team` = orchestration layer (roles, prompts, workflows, coordination schema)
- `innerlight_v_next` = runtime layer (source of truth)

Status: Active development.

---

## OPERATOR_SHEET.md — Real Session Operator Instructions

`raw/OPERATOR_SHEET.md` defines how to run a real user session without adding interpretation or noise.

Pre-session: fill `fixtures/REAL_001/context_packet.yaml` using only what the person has explicitly said. Capture `session_trigger`, `threads` (optional), `recent_decisions` (optional), `source_note`.

Rule: do not interpret beyond what exists.
