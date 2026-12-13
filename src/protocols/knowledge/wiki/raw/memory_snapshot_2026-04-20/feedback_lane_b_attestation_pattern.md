---
name: Lane B attestation quality — two recurring defect classes
description: Lane B (harness-B-evf-runtime) has shown two recurring defect patterns across EVF batch work — attestation field non-compliance and design/impl drift; observed 2026-04-18 across 6+ tickets
type: feedback
originSessionId: 573331a0-c996-4e45-8550-fc92fd0ef0a2
---
Lane B has produced EVF tickets with two distinct recurring defect classes. Both should be actively watched in future dispatches and remediation routing.

**Defect class 1: Attestation field non-compliance (even post-revision)**

Observed 2026-04-18 Lane D batch audit — 6 of 6 EVF tickets (WQ-UNI-249/250/251/253/255/257) had `clean_env_verified` absent from attestation body. Two of those attestations (WQ-UNI-251 @ 23:48 UTC, WQ-UNI-257 second attestation @ 23:33 UTC) were written AFTER the 2026-04-18 contract revision that added `clean_env_verified` as a required §4.5 Step 1 field. Lane B was actively producing non-compliant attestations while the requirement was in force.

Likely causes:
- Lane B's session context clears between batches; they may not be re-reading `team/harness_prompts/lane_B.md` at dispatch time
- Lane B is reading the contract but missing the new fields (complexity / list-length overload)
- Lane B is following an internal template/checklist that has not been updated from an earlier revision

**How to apply:**
- When dispatching Lane B after a §4.5 revision: force contract re-read and require explicit acknowledgment of the new fields before they start work. "Paste lane_B.md §4.5 Step 1 field list back to me" is a legitimate ask.
- When processing Lane B QA bounces, default to: "Read the current contract. Fix all fields. Do not promote until every field is present and valid."
- Lane D's enforcement is correct — do not soften the bounce rule to accommodate Lane B's field-omission pattern. Consistent enforcement is how the contract becomes operational reality.

**Defect class 2: Design/implementation drift**

Observed on WQ-UNI-256 (EVF Attribution — bounced twice for identical structural mismatch: design said EVFFieldAttribution/EVFAuditTrail, impl had EVFAttribution/EVFAuditEntry, missing APIs, wrong storage, false lock claim). Routed to architect phase for reconciliation rather than re-engineering.

Now observed again on WQ-UNI-255 (EVF Persistence — design said EVFPersistenceEngine with `get_content_hash()`; impl has EVFSubmissionStore without it). Same pattern: impl diverged from architect design during engineering.

This is a routing discipline issue, not an engineering skill issue. When the produced impl doesn't match the approved architect design, the correct response is NOT to re-engineer against the same (possibly misread) design. It is to route back to architect phase for EXPLICIT reconciliation — canonical choice between design and impl, with rationale — BEFORE any more engineering.

**How to apply:**
- When Lane B's produced impl is structurally incompatible with the architect design, route to architect phase with a reconciliation directive (the pattern used on WQ-UNI-256). Do NOT route to engineering for a re-attempt — it will bounce again.
- Architect reconciliation deliverable: explicit choice between (a) design wins, rewrite impl; (b) impl wins, rewrite design; (c) neither is correct, file new reconciled design.
- Watch for a third occurrence of design/impl drift from Lane B. If a third instance appears, it indicates the architect design phase itself is under-specified or not being read carefully during engineering — at which point the fix moves upstream to the architect phase itself.

**Status (2026-04-18):**
- Class 1 has been enforced by Lane D bouncing all 6 EVF tickets; corrective dispatch for Lane B in progress
- Class 2 observed on 256 (routed to architect) and 255 (routed to architect this session); watch for third occurrence

**Defect class 3: Pragma line-number drift in attestation (2026-04-20 WQ-UNI-295.0)**

Attestation cited pragmas at `role_keys.py:316` and `:319`. Actual pragmas at `:335` and `:338` — ~19-line drift from an earlier draft of the file. Semantic justifications were correct (argparse unreachable return + `__main__` guard), but the §4.5 factual record was imprecise. Caught by QA, ratified as benign by TK.

**Why:** producers retyping or copy-pasting pragma lines from draft iterations introduce stale line numbers even when underlying code is sound. The attestation is supposed to be the factual record; imprecision erodes trust in that record regardless of substance.

**How to apply:** require producers to paste `grep -n "pragma: no cover" <file>` output verbatim into §4.5 attestations rather than retyping line numbers. Specify in Lane B contract §4.5 Step 1 if it recurs. One-off incident for now; watch for second occurrence before codifying.
