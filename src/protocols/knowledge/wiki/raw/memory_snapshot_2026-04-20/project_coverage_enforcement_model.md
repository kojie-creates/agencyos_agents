---
name: Coverage enforcement — three-layer model
description: Three layers (per-ticket attestation, CI diff-cover on PR lines, CI ratchet floor) plus waiver↔pragma bridge; formalized 2026-04-18
type: project
originSessionId: 573331a0-c996-4e45-8550-fc92fd0ef0a2
---
Coverage enforcement is layered, not a single number. Established 2026-04-18.

**Why:** Kojie's strict 100%-per-ticket policy (see `feedback_coverage_policy.md`) covers work that goes through the ticket system, but PRs can bypass the ticket system (hotfixes, refactors, direct-to-main pushes). A single CI number also can't capture both "every new line is tested" and "repo-wide baseline is protected." The three layers enforce at different scopes so nothing falls through.

**How to apply:**

**Layer 1 — per-ticket attestation + Lane D gate.** Producer lanes (§4.5) attest `coverage_pct == 100` on modules a ticket touched, computed from a single merged unit+integration pytest run. Lane D re-verifies. Bounces on < 100 without a narrow waiver. Contract files: `team/harness_prompts/lane_{A,B,C,D}.md`.

**Layer 2 — CI diff-cover on PR-changed lines.** `.github/workflows/ci.yml` runs `diff-cover coverage.xml --compare-branch=origin/${{ github.base_ref }} --fail-under=100` on every pull_request event. Catches changes that bypass the ticket system. Mechanical — no subjective calls.

**Layer 3 — CI repo-wide fail_under ratchet.** `.coveragerc` and `pytest.ini` set `fail_under`. The ratchet rule: measure current repo-wide coverage on a green main, set `fail_under` at that number minus a small buffer, never allow it to decrease. Currently **deferred at 30** pending WQ-UNI-290 investigation (225 tests failing on main 2026-04-18; repo-wide measured 19% on Windows local — unknown if CI-accurate).

**Waiver↔pragma bridge:** when a producer writes a coverage waiver (unreachable branches only), two things must exist:
1. The waiver file at `waiver_path` contains the literal string "coverage waiver", enumerates each unreachable line in `path:line` format, and justifies.
2. Each enumerated line in the source code carries a matching `# pragma: no cover` comment.

The waiver file enumerates + explains (for humans and Lane D). The pragma exempts (for CI diff-cover). Without the pragma, CI would double-flag the same lines that the producer and Lane D already accepted. Without the waiver file, the pragma would hide legitimate coverage gaps from review.

**"Covered by integration tests elsewhere" is NOT a waiver case.** Include the integration tests in `test_files` and let the merged coverage speak. This closes the WQ-UNI-281-type waiver rationale permanently.

**Dependencies / invariants to preserve:**
- Layer 3 ratchet cannot rise until main is green — see WQ-UNI-290
- Lane D does NOT add a "test_files completeness" check; the 100% bar is self-enforcing (cherry-picking unit tests drops merged coverage below 100). Agreed rule: if mock-inflation becomes a pattern, response is spot audit at Lane D's discretion, not a new per-ticket gate.
- Three session-level policy shifts landed 2026-04-18 in this order: (1) 90→100, (2) merged unit+integration single-run, (3) waiver↔pragma bridge + CI diff-cover. Rev lines at top of each lane contract track this.
