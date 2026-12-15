---
name: Session-level commit discipline — save often, not just per-ticket
description: "Save early, save often" applied to development sessions. Above WQ-UNI-345's per-ticket commit discipline. Stable landing points warrant commits regardless of ticket boundaries. Canonical evidence: 2026-04-20 session lost ~40 dispatches of file-level work to a working-tree reset.
type: feedback
originSessionId: 5d42e000-1944-4cc7-b650-794958c1e656
---
**Rule:** Commit at stable landing points during a session — regardless of whether a ticket has closed. "After big changes and a stable land warrants committing" (Kojie 2026-04-20). Don't keep going on unsaved work across hours of output.

**Layer above WQ-UNI-345.** That ticket addresses per-ticket commit discipline (between Truth Keeper and closure). This memory addresses session-level discipline: commits should happen at *any* stable landing, not just at ticket boundaries. A session can produce commit-worthy artifacts in the middle of a ticket (architect brief lands, engineering lands, etc.) — those are save points.

**Why:** Three failure modes when session-level saves are skipped:

1. **Subagent attestations accumulate without filesystem commits.** Engineer reports "files modified: X, Y, Z" — but those modifications are in the working tree, not the commit log. A reset wipes them all.
2. **VS Code / IDE "discard changes" is one click.** The working tree is volatile surface. Without commits, it has no durability guarantees.
3. **Confirmation bias masks the risk.** Each agent dispatch returns attestation + tests pass + metadata updates in Supabase — it *feels* like progress is landing. It isn't, until a commit captures it.

**How to apply:**

- After any architect brief lands: commit.
- After any engineering attestation with files_modified: commit.
- After any set of 3+ consecutive successful dispatches: commit, regardless of whether a ticket closes.
- Before a session-end break: commit pending work to a WIP branch if incomplete, or stash with an explicit message.
- Never cross an hour boundary on uncommitted work if the working tree has accumulated subagent modifications.

**Canonical evidence (2026-04-20):** Session produced ~40 agent dispatches across WQ-UNI-340 archetype amendment + 345/346/347 governance tickets. All closures attested clean. A working-tree reset (exact cause unknown — likely VS Code discard, git checkout --, or hook) removed every file-level change: runtime code edits, test files, governance corpus additions, CLAUDE.md edits, ~25 handoff markdown files. Only memory files (via direct Write tool) and Supabase notes (via API) survived. Net: Supabase governance record claims 341/342/343/344/347 closed with complete deliverables; filesystem says none of it landed. Six tickets worth of audit trail became phantom.

**What survived** is instructive:
- Memory files written directly via Write tool: survived (filesystem persistence independent of working tree state)
- Supabase notes (append_note API): survived (external database)
- Design decisions captured in note bodies: survived (same reason)
- Working-tree edits by subagents: did not survive

**Recovery cost when saves are skipped:** in the 2026-04-20 incident, ~4 hours of session output lost. Redo cost is lower than original because design work is preserved in memory, but non-trivial — requires regenerating test files, applying amendments to canonical schema, recreating handoff documentation.

**Related:**
- `WQ-UNI-345` — per-ticket commit discipline (layer below this)
- `feedback_reopen_after_closure_integrity_failure.md` — what to do when closure was premature
- `feedback_qa_override_discipline.md` — gate-discipline symmetry

**Implementation note for session coordinators (Claude / Opus):** before confirming a closure to the user, sanity-check that working-tree state reflects the attested deliverable. A single `git status` / `git log` check before closure would have caught the 2026-04-20 incident at the first closure (341). The coordinator's role includes filesystem-verification of subagent attestations, not just trust-the-attestation.
