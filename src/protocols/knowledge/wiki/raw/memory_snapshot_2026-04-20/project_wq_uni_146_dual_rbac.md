---
name: WQ-UNI-146 dual-RBAC discovery — Lane C clean escalation case
description: Production RBAC defect surfaced by disciplined Lane C escalation on 2026-04-20; architect disposition pending; blast radius includes WQ-UNI-216/219
type: project
originSessionId: f3e36663-44c3-4872-adae-8344711dfad8
---
Lane C (harness-C-engine) discovered on 2026-04-20 that two separate RBAC implementations exist in the tree and the test suite covers the wrong one.

**Finding:**
- `runtime/onboarding/rbac.py` — 272 lines, 95% covered by `runtime/onboarding/test_wq146_rbac.py` (41 passed + 13 subtests). Zero production consumers; only the test file imports it.
- `runtime/compliance/rbac/` — 586 lines across 5 files (enforcer/models/permissions/resolver/__init__). **0% test coverage.** Production consumers: `runtime/evf/intake/engine.py`, `runtime/usage_visibility/api.py`, `runtime/usage_visibility/auth.py`.
- The architect design explicitly specifies Module B (`runtime/compliance/rbac/`). Tests have been silently covering Module A the whole time. The 41-pass result proved nothing about the RBAC layer actually in production use.

**Why:** This is the first clean validation of the discipline rules codified this session. Lane C refused to expand pragmas past the 20-line cap, refused to silently pick a path, refused to promote the ticket, and escalated via producer_blocker. Contrast with Lane A's five-deviation pattern on WQ-UNI-242 where each deviation was transparently reported but expanded scope anyway. Lane C's only slip was not persisting the producer_blocker to a ticket note (blocker existed in report text only, same pattern as Lane B on WQ-UNI-221) — coordinator posted the note retroactively for audit.

**Blast radius (important for architect disposition):** WQ-UNI-216 (multi-tenant isolation) and WQ-UNI-219 (usage visibility API) are already at stage=qa_tester with §4.5-compliant attestations, but both indirectly depend on the 586-line untested authorization layer via `usage_visibility/auth.py` and `usage_visibility/api.py`. Whether to bounce them proactively vs. let Lane D flag during RTK is an open decision.

**How to apply:**
- Cite this ticket as the positive counterpart in any article/discussion about the "implicit constraints don't constrain" invariant — it's the case where disciplined escalation caught a real production defect that prior QA had missed.
- Three architect-disposition options documented on the ticket: (a) onboarding/rbac.py is dead code, delete and re-test against compliance/rbac/; (b) both modules are intentional, split WQ-UNI-146 into two tickets; (c) grep missed something — architect clarifies.
- Use this incident as the forcing function for the decision on 216/219: their attestations may be technically clean but upstream untested dependency is material. Lane D verification depth on transitive dependencies is a live question.
- Prior QA bounced WQ-UNI-146 on 2026-04-17 for missing §4.5 fields but did NOT catch the module mismatch. Lane D gate at the time was checking attestation schema, not semantic correctness of coverage target. Worth noting if revising Lane D's QA contract.
