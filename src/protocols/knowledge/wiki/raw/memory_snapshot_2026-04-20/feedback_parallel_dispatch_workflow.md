---
name: Parallel dispatch workflow validated
description: Claude-as-organizer + 4 Ollama harnesses (3 general producers A/B/C + 1 QA/RTK lane D with sub-agents). Domain-agnostic as of 2026-04-17; prompts in team/harness_prompts/.
type: feedback
originSessionId: 1809a9a9-7d8f-41a5-978a-fbdb9944b1db
---
Claude (this harness) orchestrates. Four parallel Ollama-hosted Claude harnesses running minimax-m2.7:cloud execute:

- **Harness A/B/C — general producers (NOT domain-specific as of 2026-04-17, FULL LIFECYCLE with approval gate as of 2026-04-18).** Each SHEPHERDS every ticket in its batch through `product_steward → architect → (APPROVAL GATE) → engineering → handoff to QA`. Critical contract details:
  - **Claim preservation:** once claimed, `current_owner` stays `harness-{A|B|C}-<subsystem>` across internal handoffs (never `"architect"` / `"engineering"`). Only release to a generic role when handing off to another lane (QA).
  - **Approval gate:** after architect design is published, harness MUST stop and append `kind="engineering_approval_requested"` note. User re-dispatches with `"approved: [wq_ids]"` to unlock engineering.
  - **Test-first engineering:** must attach `test_files`, `test_command`, `test_result`, `coverage_pct` (≥ 90% or architect waiver) before handing off to QA.
  - **Claim protocol:** skip if sibling already claimed; 2h staleness re-claim.
  - **One-hop failure mode (2026-04-18):** previous rewrite without claim preservation caused Harness B to advance 14 tickets exactly one stage each and stop. Fix is explicit claim preservation + "not done until QA handoff or approval gate park."
- **Harness D — QA + RTK + Closure lane.** Owns `qa_tester`, `runtime_truth_keeper`, closure routing. May dispatch sub-agents when queue ≥ 3 (max 4 concurrent). Sub-agents are read/verify/note-only; coordinator serializes stage transitions.

**Why:** User validated 3-harness pattern after two 10-ticket batches, then expanded to 15/batch and added D (2026-04-17). Domain-scoping was dropped because domain-clustering created idle lanes when a domain ran dry. Claim-based splitting keeps all three producers saturated. Test-first engineering contract was added because QA was starved while engineering shipped untested work.

**How to apply:**
- Prompts live at `team/harness_prompts/lane_{A,B,C,D}.md` — edit there, not inline.
- Query Supabase for the next N open tickets; hand the same batch to A/B/C — they resolve ownership via claim protocol, no pre-clustering needed.
- Unified subsystem rule still applies: if a batch has a cohesive subsystem (e.g. EVF's P0 cluster), assign the whole subsystem to ONE harness for a unified architecture.
- Stage-aware start: tickets past `product_steward` resume at current stage, never rewind.
- Harness D constraint: only touches `stage IN ('qa_tester', 'runtime_truth_keeper')` or performs closure. Never claims producer stages.
- Monitor with `python -m tools.watch_tickets --limit N` — no file edits between batches.
