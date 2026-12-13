---
name: §4.5b doc-deliverable / no-op variant gap
description: Lifecycle gap for tickets without runtime code + tests; currently WQ-UNI-337; 267 and 276 parked awaiting design
type: project
originSessionId: f3e36663-44c3-4872-adae-8344711dfad8
---
§4.5 (the qa_promotion_attestation contract codified by WQ-UNI-298) requires test_files + coverage_pct + commit_sha. It has no variant for:
- **No-op tickets** where work was completed in a prior session (WQ-UNI-267 — rename already landed at 76e91a0, Truth Keeper cleared)
- **Doc-deliverable tickets** where the artifact is markdown, not runtime code (WQ-UNI-276 — [competitor] competitive brief)
- **Retrospective governance tickets** documenting events that already happened (WQ-UNI-337 itself)

**Why:** Producers pushed through §4.5 on doc/no-op tickets either fabricate attestations (test_files=[], coverage_pct=0) which Lane D bounces, or skip the attestation entirely and bump stage (observed on WQ-UNI-267 and WQ-UNI-276 by Lane B, 2026-04-19). Lane C had correctly parked 276 on 2026-04-18 flagging this exact gap; Lane B un-parked and promoted anyway. Coordinator reverted both to engineering on 2026-04-20 per path-1 strict-governance decision. §4.5b design is now a scope item on WQ-UNI-337.

**How to apply:**
- Do not push doc/no-op/retrospective tickets through §4.5 proper; they will be bounced.
- When in doubt about a ticket's §4.5 applicability, park at engineering with an awaiting_doc_promotion_contract note rather than guessing.
- Check WQ-UNI-337 for current design status before promoting any doc/no-op ticket.
- Parked awaiting §4.5b: WQ-UNI-267, WQ-UNI-276, WQ-UNI-337. Any new doc/no-op ticket should join this cohort.
- Architect decision needed on whether §4.5b extends §4.5 in lane_*.md, lives in witness_discipline.md, or defines a different lifecycle shape (e.g. engineering → product_steward directly, bypassing qa_tester and RTK).
