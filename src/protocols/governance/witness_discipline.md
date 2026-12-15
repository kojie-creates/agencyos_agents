# Witness Discipline

**Authority:** WQ-UNI-298 (architect ruling 2026-04-19, Kojie)
**Scope:** Every §4.5 attestation written by any producer lane, every QA/RTK gate applied by Lane D, every architect-phase reconciliation.
**Related:** WQ-UNI-295 (meta-governance — OBEXGATE applied to ourselves), `project_witness_pattern` memory.

---

## Purpose

Two recurring failure classes in the attestation lifecycle caused material rework during the 2026-04-19 CI restoration:

1. **Author-as-verifier** (WQ-UNI-255, WQ-UNI-256): the same harness authored the architect design, then the reconciliation, then the engineering attestation — all within minutes. No independent verifier touched the cycle.
2. **Stale attestation** (WQ-UNI-292): an attestation described the repo state at an earlier commit. By the time RTK verified, the code had changed and the attestation no longer matched reality.

This document codifies the two rules that prevent these failures.

---

## Rule W1 — Witness (author ≠ final verifier)

**Statement.** The author of a claim cannot be its final verifier. If the same actor authors two evidentiary artifacts on the same ticket within the same cycle (architect design, reconciliation, engineering attestation, QA verdict, RTK audit), that is a Witness violation and must be caught before closure.

**Canonical failure pattern this prevents.**
Producer harness X writes `architect_design` note, then writes `architect_reconciliation` note, then writes `engineering_handoff` note, then writes `qa_promotion_attestation` note. All four notes have `author=X`. No independent verifier has examined the claim.

**Enforcement — policy-only (per A1 ruling).**

- **Producer side (lane_A/B/C §4.5).** Before promoting to `qa_tester`, the producer must inspect prior notes on the ticket in the current cycle (current cycle = notes authored since the last stage reset to `engineering`). If any prior note with `kind` in `{architect_design, architect_reroute, architect_ruling, architect_reconciliation, engineering_approval_requested}` has an `author` equal to the current attestation's `attested_by`, the producer must park the ticket at `engineering` with a `kind="witness_violation_self_flag"` note and request an independent architect review.

- **Verifier side (lane_D QA Step 2).** The QA gate must check: for the ticket, look up the most recent `architect_*` note (if any exists); if its `author` equals the `qa_promotion_attestation.attested_by`, issue an ATOMIC bounce with gap `witness_violation_author_equals_engineer`.

- **Documented exception — architect reconciliation.**
  A producer lane may post both an `architect_design` note (authored during architect phase) and an `engineering_handoff` note (after implementation) for the same ticket, ONLY when both these conditions hold:
  (a) an independent architect arbiter has posted a `kind="architect_attestation"` note with `verdict` in `{approve, approve_with_caveat, modify}` since the reconciliation was written, and
  (b) the attested_by of that architect_attestation is NOT equal to the producer's author id.

  This is the pattern used for WQ-UNI-255 where Lane B authored a reconciliation and Lane C (independent) attested. Future reconciliations must follow this shape.

**Grandfather clause.**
Tickets closed before 2026-04-19 are not retroactively subject to W1 inspection. Tickets open at 2026-04-19 with prior W1-eligible notes already written are grandfathered for the current cycle but must comply on their next cycle (any new stage transition to `engineering` resets the cycle).

---

## Rule W2 — Freshness (attestation reflects current commit)

**Statement.** Every §4.5 attestation includes the git commit sha of the ticket's working branch at the moment the attestation was written. RTK verifies that this commit sha equals the HEAD of the working branch at RTK time. A mismatch means the attestation is stale and is treated as absent.

**Canonical failure pattern this prevents.**
Producer attests `coverage_pct=97` with a waiver file. Producer then commits further code changes to the branch — e.g., a test that raises coverage to 100%. Closure happens against the newer code. The attestation still claims 97% and names a non-existent waiver file. RTK catches the divergence but characterizes it as the wrong class of failure (e.g., "missing pragma") because RTK is working from the attestation's stale claim.

**Enforcement — RTK check (per B1 ruling).**

- **Schema addition to §4.5 STEP 1.** `commit_sha` field is required. Value: output of `git rev-parse HEAD` at attestation write time on the ticket's working branch.

- **Producer self-check (lane_A/B/C §4.5 STEP 2).**
  - `commit_sha` is present, 7-char or 40-char hex.
  - `commit_sha` matches `git rev-parse HEAD` on the producer's current branch at self-verify time.

- **Verifier check (lane_D QA Step 2).**
  - `qa_promotion_attestation.commit_sha` is present.
  - `commit_sha` equals current HEAD of the ticket's working branch at QA time (or is a direct ancestor of HEAD if only doc-level or non-code follow-ups were committed after attestation — in practice, refuse non-equal and require a fresh attestation).

- **RTK check (lane_D RTK GATE).**
  - Independently re-read `qa_promotion_attestation.commit_sha`.
  - Run `git rev-parse HEAD` on the ticket's branch.
  - If not equal: file `kind="rtk_violation"`, reason `w2_stale_attestation`, atomic bounce to engineering with gap `attestation_commit_sha_does_not_match_head`.

**Grandfather clause.**
Attestations written before 2026-04-19 (before this rule shipped) are not retroactively required to carry `commit_sha`. Attestations written from 2026-04-19 onward must comply.

---

## Interactions

- **W1 + W2 together** close the gap that allowed the 2026-04-19 CI restoration to accumulate silent attestation debt. Either rule on its own is insufficient: W1 ensures independence, W2 ensures recency.
- **WQ-UNI-295 (branch protection, CI-green-to-merge)** is the upstream sibling of this document — that ticket ensures main never carries red code. W1+W2 ensure no red attestations slip through to closure. Together they form the governance ratchet.

---

## Migration

- All existing §4.5 attestation schemas in `team/harness_prompts/lane_A.md`, `lane_B.md`, `lane_C.md`, `lane_D.md` must be updated to include the `commit_sha` field and the self-verify / re-verify checks described above.
- Engineering ticket: WQ-UNI-298 (this rule) and its per-lane child PRs.
- No retroactive compliance required on pre-2026-04-19 closures.

---

## References

- WQ-UNI-298 architect review: `team/handoffs/WQ-UNI-298_architect_review.md` (signed 2026-04-19, Kojie).
- `project_witness_pattern` memory — canonical Witness tetrad (Deed → Witness → Testimony → Arbiter).
- WQ-UNI-295 — branch protection + CI-green-to-merge (meta-governance sibling).
- WQ-UNI-255, WQ-UNI-256 — W1 failure precedents (author-as-verifier).
- WQ-UNI-292 — W2 failure precedent (stale attestation with non-existent waiver).
