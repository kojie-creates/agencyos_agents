---
name: Closed-ticket integrity failures trigger reopen, not cleanup-ticket
description: When a closed ticket is discovered to have integrity failure (e.g. canonical file never updated, TK verified wrong scope), the disciplined response is reopen-retract-redo, not a new cleanup ticket. Established 2026-04-20 via WQ-UNI-340 integrity discovery.
type: feedback
originSessionId: 5d42e000-1944-4cc7-b650-794958c1e656
---
**Rule:** If a closed ticket is discovered after closure to have an integrity failure — the deliverable didn't actually land, the Truth Keeper verdict was scope-incomplete, the canonical file was never updated, etc. — the disciplined response is to **reopen the ticket and re-run the failed gate**, not open a separate cleanup ticket.

**Why:** Three principles collide on this choice.

1. **OBEXGATE applied to ourselves.** The meta-governance principle says internal process must meet external governance bar. If compliance claims must match reality, a closure claim that misrepresents what was delivered is itself a false claim and must be corrected at the site where it was made.
2. **Author cannot be its final verifier (Witness tetrad).** A closed ticket's audit record IS its final verification. If that record is wrong, the verification is wrong. Correction belongs in the same record, not in a separate downstream artifact.
3. **Re-run the gate, don't override** (`feedback_qa_override_discipline.md`). When a gate verdict turns out to be wrong, re-running is the symmetric move. Paper-over-with-new-ticket is the same anti-pattern as PS-override: resolves the state problem while weakening the audit trail.

**How to apply:**

- **Retract the closure attestation note** with a superseding note of kind `closure_retraction` or equivalent, citing the integrity finding.
- **Retract the Truth Keeper verdict** explicitly — if TK said TRUTH_VALIDATED on scope that missed the failure, TK must re-run with corrected scope.
- **Revert ticket metadata** to the stage where the failure originated (usually engineering, sometimes architect).
- **Apply the missing work** under the original wq_id, not under a new ticket.
- **Re-route forward** through the full lifecycle again: QA, TK, closure.
- **Audit trail reads**: *"Closure X on date Y was retracted after integrity finding Z; work completed; new closure W supersedes X."* Exact, honest.

**Do NOT:**

- Open a new "reconciliation" or "cleanup" ticket that implies the original closure was correct and the new ticket is just tidy-up. That legitimizes a false closure and lets governance records drift.
- Quietly re-edit the original closure note to claim the work was done. That breaks the supersession chain and hides the failure.
- Treat the new work as independent. It is the original ticket's work, finally being done.

**Canonical evidence (2026-04-20):** WQ-UNI-340 closed 2026-04-20 12:27 UTC with TRUTH_VALIDATED verdict from Runtime Truth Keeper. Architect input-sufficiency review on WQ-UNI-348 (dependent on 340's outputs) discovered that `context/governance/agent_definition_schema.md` was still at the pre-340 7-archetype canon — the canonical source-of-truth was never updated to match the amendment brief or the runtime code. The brief document `archetype_registry_amendment_12.md` also no longer exists in the repo. TK's verification scope covered runtime code but not governance corpus, so the verdict was scope-incomplete. Chose path (b) reopen over path (a) new-cleanup-ticket. Retraction and re-close cycle recorded in the 340 note chain.

**Verification-scope gap lesson (related, worth separate tracking):** This incident also exposed that Truth Keeper's scope spec doesn't explicitly require verifying governance-corpus updates on amendment-class tickets. A separate architect-stage ticket should sharpen TK's role definition so future amendment tickets can't close without governance-corpus verification. Not part of this memory; flag for follow-on.

**Related:**
- `feedback_qa_override_discipline.md` — symmetric discipline for pre-closure gate verdicts
- `project_meta_governance_principle.md` — OBEXGATE applied to ourselves (the governing principle)
- `project_witness_pattern.md` — author/verifier separation (why author-of-closure cannot be final verifier)
