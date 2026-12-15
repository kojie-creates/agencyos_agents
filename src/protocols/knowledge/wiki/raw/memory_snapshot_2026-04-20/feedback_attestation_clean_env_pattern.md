---
name: Attestation clean-env gap — codified into §4.5
description: Producer local env can mask bugs that only surface in CI's clean environment; pattern confirmed on 2nd occurrence 2026-04-18; now codified as clean_env_verified field in lane contracts §4.5 Step 1 + 4(f)
type: feedback
originSessionId: 573331a0-c996-4e45-8550-fc92fd0ef0a2
---
When a producer lane attests §4.5 compliance on a ticket that modifies a dependency manifest (`requirements.txt`, `package.json`, `Pipfile`, `Gemfile`, etc.), **running tests locally is not equivalent to verifying the manifest**. The producer's local environment already has packages installed; the manifest can be wrong (bad pin, wrong package name, missing dep, version collision) without the local test run catching it. CI in a fresh environment will surface the bug that the attestation missed.

**Why:** First observed 2026-04-18 on WQ-UNI-291 — Lane A pinned `fpdf==6.9.1` (doesn't exist on PyPI; intended `fpdf2`). Local tests passed because fpdf2 was already installed on the producer's machine. §4.5 attestation was technically honest about test runs but materially insufficient to cover the ticket's actual purpose (making CI work). Ticket was merged to main before Lane D's QA gate formally ran; CI then failed on install.

**Status (2026-04-18): pattern CONFIRMED — codified into §4.5.**

Second occurrence observed on the next CI run after the fpdf2 fix landed: `runtime/compliance/invariant/role_to_human_escalation.py:464` has a module-level call `load_operator_role_bindings()` that reads a YAML from `runtime_state/customer_bindings/operator_role_bindings.yaml`. The file exists on the original producer's local machine, does not exist in CI's clean clone (runtime_state/ is volatile/unversioned per CLAUDE.md). Import cascade breaks the LGPD test suite at collection.

The pattern is now broader than "manifest-touching tickets." It applies to any producer whose code reads files, env vars, or external services at import or startup time.

**Codification in lane contracts (`team/harness_prompts/lane_{A,B,C,D}.md`):**

- Producer §4.5 Step 1: two new required fields — `clean_env_verified: true|false` and `clean_env_scope` with evidence (branch + commit sha + venv path + pytest stdout tail) when true, or a one-sentence justification when false (for pure-algorithmic changes with no filesystem/env/network/external footprint).
- Producer §4 Engineering: new `(f)` — clean-env verification must be performed before routing to QA; "any of (a)–(f) missing, DO NOT route to QA."
- Lane D §QA GATE Step 2: verifies the field is present, the scope description cites a fresh-clone run (if true), or has a valid pure-algorithmic justification (if false). Missing/invalid = automatic bounce. Lane D does NOT re-run the clean-clone test itself.

**How to apply going forward:**
- When dispatching any producer batch, reiterate the clean-env field expectation. Default is `true` for most tickets.
- A producer setting `clean_env_verified: false` must justify — Lane D will reject hand-waves.
- Orchestrator recommendation for the bounce packet on tickets that fail the clean-env check: cite the specific CI error that would have been caught (e.g., "CI import-time YAML missing; add clean_env verification to catch this class of failure before promotion").

**Orthogonal lesson (still open)**: merge-before-Lane-D-gate remains the meta-governance hole (WQ-UNI-295). Branch protection + required CI green for merge catches the same class of error regardless of attestation quality. The two fixes — clean-env attestation and branch protection — are complementary, not alternatives.
