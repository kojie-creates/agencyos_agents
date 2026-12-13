---
name: Pre-digested single-ticket briefs
description: Brief pattern that produced zero-defect runs on Lane B + Lane C 2026-04-19 after batch-brief model showed ~60% defect rate
type: feedback
originSessionId: f3e36663-44c3-4872-adae-8344711dfad8
---
The winning brief pattern when dispatching Ollama harnesses:

- **One ticket per lane per cycle** (not a claim pool).
- **GROUND TRUTH section** at top with coordinator-verified facts: exact file paths, real commit_sha (looked up via git log beforehand), verified test counts, current stage/status.
- **JOB section** enumerating exact steps in order — numbered imperatives, no narrative.
- **ATTESTATION TEMPLATE** paste-ready with `[[FIELDS]]` placeholders for the producer to fill in; eliminates need to Read the §4.5 schema.
- **READ DISCIPLINE section** with explicit "do NOT Read X" lines for standing contracts, full source files, and ticket note history. Producer context should start at ~5% utilization, not 30%.
- **DO NOT section** enumerating prohibited actions (branched out of WQ-UNI-337: authority boundaries + no-silent-skip + no-reverse-stage + no-new-approval-notes-on-already-engineering).
- **DONE WHEN section** with precise checklist.

**Why:** Batch briefs (10+ tickets per lane) produced the 2026-04-19 defect pattern — W2 drift, silent skips with sibling mis-attribution, stage bumps without attestations, fictional blockers in report text. Root cause analysis revealed the primary driver was context-pressure (harnesses burned ~30% of context on whole-file Reads), not pool-size per se. Pre-digested single-ticket briefs eliminated Read burden at source: Lane B on WQ-UNI-217 and Lane C on WQ-UNI-201 both executed their briefs exactly — clean commits, correct attestations, no deviations.

**How to apply:**
- Before dispatch, coordinator does the expensive read work: git log --follow for commit_shas, pytest run for test counts, list_notes for current ticket state. Paste the results INTO the brief.
- Producer should not need to Read any contract doc, list_notes, or get_ticket.
- Keep briefs under ~150 lines where possible; the Read-discipline section is essential.
- Lane A (2026-04-19) demonstrated the failure mode: even a clean single-ticket brief can be defeated if it leaves judgment ambiguity ("add pragma if unreachable" without defining unreachable). Every judgment surface needs explicit definition, a constrained decision tree, or a numeric guardrail.
