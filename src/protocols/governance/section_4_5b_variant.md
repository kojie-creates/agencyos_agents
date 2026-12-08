# §4.5b — Promotion Gate Variant for Non-Code Tickets

**Authority:** WQ-UNI-448 (architect ruling 2026-04-22, Kojie)
**Scope:** Producer lanes A/B/C and Lane D QA gate when the ticket deliverable is not runtime code.
**Parent rule:** `context/governance/witness_discipline.md` (W1, W2 base rules)
**Related:** WQ-UNI-218, WQ-UNI-201, WQ-UNI-216, WQ-UNI-275 (unblocked by this rule)

---

## Purpose

§4.5 proper (the code promotion gate) requires test_files, test_command, coverage_pct, and
clean_env_verified — fields that are meaningless or inapplicable when the deliverable is a
markdown document, a governance record, or a verification of work already landed.

This variant defines an alternative attestation schema and alternative W1/W2 evidence basis
for three specific ticket kinds. It does NOT relax the Witness principles; it translates them
to evidence that is appropriate for non-code artifacts.

---

## Valid Ticket Kinds for §4.5b

A ticket MAY use §4.5b ONLY when ALL of the following are true:

1. The ticket falls into exactly one of the three §4.5b kinds (defined below).
2. The ticket does NOT modify any Python source file, test file, configuration that drives
   CI, or any file in `runtime/` that executes at runtime.
3. The ticket's `metadata.signal` is NOT `implementation` (implementation tickets MUST use
   §4.5 proper regardless of deliverable type).

**Exclusion rule:** If a ticket combines a doc deliverable with any code change, it must
use §4.5 proper for the combined scope. Split the ticket if the two parts are independently
completable.

### Kind A — No-op (prior-session verification)

A ticket whose work fully landed in a prior git session. The current session's only job is
to verify the prior deliverable still holds.

Qualifying characteristics:
- The architect design or engineering handoff explicitly states "work landed in commit X"
  or "deliverable already in repo as of <date>".
- No new files are created or modified in the current session.
- The ticket's Supabase notes contain an `engineering_handoff` from a prior session that
  references an existing commit.

### Kind B — Doc-deliverable

A ticket whose sole deliverable is one or more markdown/text/document files (e.g.,
governance spec, ADR, whitepaper section, wiki page, harness prompt update).

Qualifying characteristics:
- All created/modified files have extensions: `.md`, `.txt`, `.rst`, `.json` (schema doc
  only, not executable config), `.yaml` (doc only, not CI/deployment config).
- No Python source, test, or CI workflow file is modified.

### Kind C — Retrospective governance

A ticket that documents an event, decision, or process that already occurred (e.g.,
closing a coverage waiver retrospective, recording an architect ruling, publishing a
post-incident review).

Qualifying characteristics:
- The event being documented has already occurred and is independently verifiable (linked
  commit, dated note, external artifact).
- The ticket produces only document artifacts (same file-type constraints as Kind B).

---

## §4.5b Attestation Schema

The attestation note kind is `qa_promotion_attestation_4_5b` (distinct from
`qa_promotion_attestation` used by §4.5 proper). Lane D checks the note kind to determine
which gate applies.

### STEP 1 — Write the attestation note (kind="qa_promotion_attestation_4_5b")

Every field is REQUIRED. No placeholders.

```
wq_id:            <wq_id>
variant:          "4.5b"
ticket_kind:      "no_op" | "doc_deliverable" | "retrospective"
attested_by:      harness-<X>-<subsystem>
attested_at:      <ISO8601 — now()>
architect_design: team/handoffs/<wq_id>_architect_design.md

# W2 evidence — replaces commit_sha for non-code tickets
artifact_paths:
  - path: <repo-relative path to each created/modified file>
    sha256: <sha256 hex digest of that file at attestation time>
    # For no-op tickets, this is the pre-existing file; sha256 confirms it matches
    # the prior session's claim.

# For no-op tickets: cross-reference to the prior commit that landed the work
prior_commit_ref:   <7 or 40-char git sha>   # required for ticket_kind=no_op; omit otherwise

# W1 evidence — replaces test independence with read independence
w1_read_evidence: |
  <Describe how the artifact was verified by a reader other than the author of the
   content. Acceptable evidence:
   (a) A second Harness lane read the file and posted a kind="doc_review" note
       with the reviewing lane's author id — cite the note id here.
   (b) The artifact references and is cross-checked against an external
       authoritative source (cite the source path or URL).
   (c) For retrospective tickets: the event being documented is independently
       verifiable via a linked commit sha, a prior ticket note id, or an
       external artifact — cite it here.
   Evidence must be concrete (note id, file path, commit sha). Prose assertions
   without a pointer are not accepted.>

# Freshness marker — replaces test_run_at
verified_at:      <ISO8601 — when artifact existence and sha256 were last confirmed>

# Only for ticket_kind=doc_deliverable or retrospective: confirm no code files changed
code_files_changed: false
code_files_changed_justification: |
  <One sentence confirming no Python, CI, or runtime files were modified.
   If this cannot be stated honestly, the ticket must use §4.5 proper.>
```

### STEP 2 — Self-verify the attestation

Every check must pass before proceeding:

- `variant` field equals `"4.5b"`.
- `ticket_kind` is one of `{no_op, doc_deliverable, retrospective}`.
- `architect_design` path exists on disk (or, for quick-close no-ops that skipped
  architect, the PS note explicitly records the unambiguity basis — cite the note id
  in architect_design using the format `note:<id>`).
- Every path in `artifact_paths` exists on disk.
- Every sha256 in `artifact_paths` matches the actual file at self-verify time
  (run `sha256sum` or equivalent).
- `prior_commit_ref` is present if `ticket_kind == no_op`; for no-op, run
  `git cat-file -e <prior_commit_ref>^{commit}` to confirm the commit exists in the repo.
- `w1_read_evidence` cites at least one concrete pointer (note id, file path, or
  commit sha). A prose-only value fails.
- `verified_at` is within the last 24h.
- `code_files_changed` is `false` (for doc_deliverable and retrospective kinds).
- Rule W1 self-flag: same author-inspection rule as §4.5 — if any prior note on this
  ticket in the current cycle with kind in `{architect_design, architect_reroute,
  architect_ruling, architect_reconciliation, engineering_approval_requested}` has
  `author == attested_by`, park with `kind="witness_violation_self_flag"` and request
  independent architect review. The W1 exception documented in witness_discipline.md
  applies here unchanged.

### STEP 3 — Route to qa_tester

ONLY if every check in STEP 2 passed:

```
update_ticket(stage="qa_tester", current_owner=None)
record_handoff(from_stage="engineering", to_stage="qa_tester",
               from_owner="harness-<X>-<subsystem>",
               to_owner="QA Tester",
               packet={
                 attestation_note_kind: "qa_promotion_attestation_4_5b",
                 attestation_note_id:   <id from STEP 1>,
                 variant:               "4.5b",
                 ticket_kind:           <kind>,
                 artifact_paths:        [...],
                 verified_at:           <ISO8601>
               })
```

---

## Lane D Gate for §4.5b Tickets

When Lane D encounters a ticket at `qa_tester`, it MUST first check for a
`qa_promotion_attestation_4_5b` note. If present, apply the §4.5b gate below
instead of the §4.5 gate.

### QA §4.5b Gate — Step 1

Fetch notes where `kind="qa_promotion_attestation_4_5b"`.
- Zero notes → automatic bounce. Reason: `"missing_4_5b_attestation"`.
- Multiple notes → use the most recent.

### QA §4.5b Gate — Step 2

Re-verify independently. Every check must pass:

- `variant == "4.5b"`.
- `ticket_kind` is one of `{no_op, doc_deliverable, retrospective}`.
- `architect_design` path exists on disk (or `note:<id>` format cites an existing
  note id — verify the note exists in Supabase).
- Every path in `artifact_paths` exists on disk at QA time.
- Every sha256 in `artifact_paths` matches the actual file at QA time. A mismatch
  means the artifact changed after attestation — bounce with gap
  `"w2_artifact_sha256_changed_since_attestation"`.
- For `ticket_kind == no_op`: `prior_commit_ref` is present AND `git cat-file -e
  <prior_commit_ref>^{commit}` succeeds.
- `w1_read_evidence` contains at least one concrete pointer. Lane D independently
  checks the cited pointer (note id or file path). If the cited note does not exist
  or the cited file does not exist, bounce with gap `"w1_evidence_pointer_invalid"`.
- `verified_at` is within 24h of the ticket's `updated_at` when it entered
  `qa_tester`.
- `code_files_changed == false` (for doc_deliverable and retrospective).
- Rule W1: same author-check as §4.5 gate — apply the same logic from
  `witness_discipline.md §W1` to the `attested_by` field of the 4.5b attestation.
- Rule W2 analog: the sha256 of each artifact at QA time equals the sha256 in the
  attestation (checked above). No separate `commit_sha` field is required, but if
  any artifact sha256 has changed, treat it as a W2 violation.

### QA §4.5b Gate — Step 3 (Reject conditions)

Reject (atomic bounce to engineering) if ANY of:
- Attestation missing or fails Step 2.
- `ticket_kind` declared in attestation does not match the ticket's actual scope
  (Lane D may inspect the ticket description and notes to verify).
- A Python or CI file was modified in the commit range since the prior session
  (git diff check) despite `code_files_changed: false`.

Rejection: same atomic bounce pattern as §4.5 gate.

### RTK Gate for §4.5b Tickets

RTK applies the same reality-check logic as §4.5 proper, translated:

- Does each file in `artifact_paths` exist at the cited path?
- Does the content of the artifact match what the ticket claims to deliver (read both
  the ticket description and the file)?
- For no-op tickets: does the cited `prior_commit_ref` actually contain the claimed work?
- Is any stated metric or claim in the ticket independently derivable from the artifact?
- Re-verify sha256 values independently at RTK time.

If any claim is unsupported: `kind="rtk_violation"`, bounce to engineering.

---

## Lifecycle Stage Routing

§4.5b tickets follow the SAME lifecycle as all other tickets:

```
Product Steward → Architect → Engineering → QA Tester → Runtime Truth Keeper → Closure
```

No stage is skipped. The ticket still passes through QA Tester and Runtime Truth Keeper.
The §4.5b variant only changes WHAT THE GATE CHECKS — not whether the gate runs.

Decision rationale: skipping QA/RTK for doc tickets would concentrate authority in the
producer lane (Witness W1 violation at the lifecycle level). The alternative evidence
basis preserves independence without requiring code coverage infrastructure.

---

## Placement Decision

This document lives at `context/governance/section_4_5b_variant.md` as a peer to
`witness_discipline.md`. It is NOT embedded in the lane harness prompts directly because:

1. The full schema is too long to inline without crowding the harness prompt.
2. It applies symmetrically to all three producer lanes (A/B/C) — a single canonical
   source is correct.
3. Lane D reads it as a gate rule, not just a producer reminder.

Each harness prompt (lane_A/B/C) carries a §4.5b summary block that points here with
the key rules inlined. Lane D carries a symmetric block.

---

## References

- WQ-UNI-448 — this design (architect ruling 2026-04-22)
- `context/governance/witness_discipline.md` — base W1/W2 rules
- WQ-UNI-218, WQ-UNI-201, WQ-UNI-216, WQ-UNI-275 — first tickets to use this variant
- WQ-UNI-298 — §4.5 proper base rules
- WQ-UNI-337 — scope expansion note (source of this ticket)
