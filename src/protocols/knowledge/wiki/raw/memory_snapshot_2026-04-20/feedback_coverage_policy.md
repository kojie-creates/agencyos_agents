---
name: Test coverage policy — strict 100% target
description: Tickets strive for 100% test coverage; the 90%-with-waiver floor in lane contracts is superseded
type: feedback
originSessionId: 573331a0-c996-4e45-8550-fc92fd0ef0a2
---
Every ticket should strive for **100% test coverage**. The prior §4.5 floor of "≥ 90% OR waiver" is superseded by this stricter bar.

**Why:** Kojie stated (2026-04-18) that 100% coverage "establishes better trust within the system between engineering and quality assurance." The claim-acceptance contract between producer lanes and Lane D depends on QA being able to rely on the producer's test output as honest signal. Partial coverage leaves gaps QA cannot independently see, which corrodes the trust relationship.

**How to apply:**
- When reviewing or orchestrating producer lanes (A/B/C): any attestation with `coverage_pct < 100` is a flag, not a pass. Push back before Lane D sees it.
- Waivers are still allowed but must be narrow: only for genuinely unreachable branches (e.g., platform-specific guards, defensive code behind `assert`, deleted code paths still present), with the unreachable lines enumerated in the waiver file.
- Lane contract files (`team/harness_prompts/lane_{A,B,C,D}.md`) still say "≥ 90%" in §4.5 / QA gate. Those need to be updated to match this policy when Kojie authorizes. Until then, orchestrator enforcement is advisory.
- Historical closures under the 90% regime are not automatically reopened — a retroactive audit is a separate decision (ask before acting).
- New tickets: producer lanes should plan for 100% from the architect design phase (test surface enumerated before engineering starts).
