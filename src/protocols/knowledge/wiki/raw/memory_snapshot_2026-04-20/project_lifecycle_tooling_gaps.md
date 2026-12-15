---
name: Lifecycle tooling gaps — WQ-UNI-345 + WQ-UNI-346
description: Two meta-governance tooling gaps surfaced during the WQ-UNI-340 archetype amendment session 2026-04-20 and captured as open tickets. Both route to Architect for design.
type: project
originSessionId: 5d42e000-1944-4cc7-b650-794958c1e656
---
**Context:** Surfaced during WQ-UNI-340 archetype registry amendment (2026-04-20). Both gaps are process/tooling, not ticket-specific.

## WQ-UNI-345 — Lifecycle commit discipline (P2)

The InnerLight lifecycle (Product Steward -> Architect -> Engineering -> QA -> Truth Keeper -> Closure) has **no commit step**. Every stage works directly on the working tree, so `git diff HEAD` always includes all prior closed tickets' uncommitted work as baseline.

**Why:** Causes recurring QA false-positives on scope audits. Canonical evidence: WQ-UNI-344 QA bounce on `domain_adapter.py` was actually WQ-UNI-342's closed TRUTH_VALIDATED work inherited in the tree. Three extra notes (2668 override / 2669 retraction / 2670 rev2 pass) were required to resolve a state problem, not a work problem.

**How to apply:**
- Any future ticket that opens after 2026-04-20 will still hit this until 345 closes. Expect QA false-positives on scope and brief agents with counter-evidence up-front per `feedback_qa_override_discipline.md`.
- Don't let a false-positive trigger an override path — always re-run QA with corrected context.
- Architect's design space includes who performs the commit, commit-message format, squash semantics for multi-child amendments, and retrofit policy for already-closed uncommitted work (341/342/343/344).

## WQ-UNI-346 — TicketingClient note hygiene (P3)

`append_note` accepts Unicode; Opus sessions run on Windows cp1252 and produce mojibake when agents emit em-dashes/arrows. `TicketingClient` has no edit/delete API, so supersession is the only remediation.

**Why:** Stranded notes 2671 and 2674 during the 340 session are the canonical evidence. Inflates audit trails without adding information.

**How to apply:**
- Continue dispatching agents with explicit "plain ASCII only" instructions until 346 closes.
- Two design options in the ticket: write-time sanitize (`enforce_ascii` param) and/or post-write edit/delete API with author-identity guardrails.
- Default should probably be environment-aware (Linux Supabase server handles UTF-8 fine; cp1252 is client-side).

## Related memory

- `feedback_qa_override_discipline.md` — re-run QA with counter-evidence, don't override; both gaps surfaced through the same 344 false-positive cycle
- `project_meta_governance_principle.md` — OBEXGATE applied to ourselves; these are internal-process hygiene tickets under that principle
