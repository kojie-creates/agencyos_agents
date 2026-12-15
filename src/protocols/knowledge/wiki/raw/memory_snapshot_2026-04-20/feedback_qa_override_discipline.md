---
name: QA bounce disposition — re-run, do not override
description: When QA bounces on a finding a coordinator can independently disprove, the disciplined move is re-run QA with corrected context, NOT coordinator-level override. Established 2026-04-20 after WQ-UNI-344 false-positive bounce.
type: feedback
originSessionId: 5d42e000-1944-4cc7-b650-794958c1e656
---
**Rule:** When a QA bounce includes a finding the coordinator can disprove with independent evidence (git log, file inspection, etc.), do NOT have Product Steward override the bounce. Re-run QA with the corrected context and let QA issue a clean verdict.

**Why:** Three failure modes when the coordinator overrides:

1. **Authority concentration.** The coordinator's independent verification is legitimate, but deciding the verdict *from* that verification folds QA's evidence-judgment role into the coordination layer. Memory `feedback_implicit_constraints_invariant.md` warns: *"coordinators narrow into convenient exceptions."* Override is exactly that narrowing.
2. **New governance kinds added casually.** Override requires inventing a note kind (e.g. `qa_override`) that didn't exist before. Adding lifecycle artifacts at coordinator level, without architect sign-off on semantics, is itself drift.
3. **Evidence-chain weaker at audit time.** Audit trail under re-run reads: *QA bounced → QA re-ran with context → QA passed.* Clean. Under override: *QA bounced → coordinator+PS overruled.* Weaker — future auditor must trust the coordinator's diff read, not an independent gate pass.

**How to apply:**

- Coordinator's role when a bounce finding is suspect: gather the counter-evidence, brief QA with that evidence, dispatch QA re-validation. Not: dispatch PS to overrule.
- If QA re-runs and still bounces with the same finding after receiving the counter-evidence: THEN the coordinator escalates to architect, not to override.
- Speed is not a license — "I already have the evidence, re-running QA is ceremony" is the red-flag thought. The ceremony is the gate doing its job. See memory `feedback_pre_digested_briefs.md`: the coordinator's job is to *brief agents well*, not to *do their work for them.*

**Canonical evidence (2026-04-20):** WQ-UNI-344 QA bounced on a scope-violation finding (domain_adapter.py allegedly modified by 344). Coordinator verified via `git log` + `git diff HEAD` that the diff matched WQ-UNI-342's closed attestation verbatim — false positive caused by lifecycle-has-no-commit-step governance gap. Initially chose disposition (a) PS override; after Kojie challenge, course-corrected to (b) re-run QA with counter-evidence. Override note 2668 retracted via subsequent PS intervention; stage reverted to `qa_tester`; QA re-validated with explicit context. Recovery from (a) to (b) is expensive (retraction note + stage reversion + another PS pass) — pick (b) up front, not after the fact.

**Related:** Lifecycle commit-discipline gap — the project's ticket lifecycle has no per-ticket commit step, so `git diff HEAD` is unreliable as a scope-drift indicator for any ticket after the first. A tooling ticket to fold commit steps between Truth Keeper validation and closure would prevent this class of false positive at the source. Not opened yet.
