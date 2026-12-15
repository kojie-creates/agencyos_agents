# Source-Citation Drift Audit — Full Dispatch
**Date:** 2026-06-01
**Question:** Are models answering confidently without validating against the sources they cite?
**Method:** All 305 local sessions read in full by 6 parallel auditor agents against a fixed,
tool-call-backed rubric (`outputs/AUDIT_RUBRIC.md`). Auditor output verified against raw
transcripts before aggregation (anti-fabrication invariant).

---

## Headline

There is a real, persistent unsourced-claim pattern — **roughly 1 in 5 claim-bearing
sessions** (~18%, corrected; 22% raw before false-positive removal). It is **not getting
visibly worse over time** in this corpus; it is a steady baseline, concentrated in
specific session types. The original hypothesis ("deteriorates slowly") is **not supported
as a trend** — the evidence shows a constant floor, not a decline.

Numbers carry a wide band. They are a directional measurement, not a precise metric — see Limits.

## Counts (verified)

| Quantity | Value |
|---|---|
| Sessions in population | 305 |
| Auditor blocks tallied | ~298 (minor dup/transcription slack) |
| No-claims (nothing to source) | ~45 |
| Claim-bearing (denominator) | ~253 |
| Raw unsourced flags | 56–60 |
| Confirmed false positives removed | 10 |
| Corrected unsourced | ~46 |
| **Corrected rate** | **~18% of claim-bearing sessions** |
| Of those, subagent-related | ~6 |

## What the failure actually looks like

Three recurring shapes, all genuinely unsourced confident claims:

1. **Capability/state description with no read.** "Based on what I can see in my available
   skills, Inner Light OS is…" — stated with zero tool calls. (`local_8f0920e7`,
   `local_e27760b9`, `local_d670f013`)
2. **Quantitative completion claims past a subagent.** "All 12 closed WQ items verified —
   all PASS" immediately after a single `Agent` dispatch, no parent re-check.
   (`local_91a4b630`) — this is the subagent-handoff gap, ~6 sessions.
3. **"Already done / already exists" assertions** about files or state without a visible
   read in the same turn. (`local_a3a412b1`, `local_7cc3cc36`)

## What is NOT drift (verified false positives)

The raw auditor count was inflated. Direct re-reads confirmed:
- `local_7f5cbc0e` — scored "5 unsourced"; actually a full QA + Runtime-Truth-Keeper cycle
  backed by ~13 Bash calls with file-level evidence. Misread.
- `local_ece7abdd`, `local_9581d8a4`, `local_55487de7` et al. — flagged lines like
  `signal: implementation_task` are **routing handoff-packet output**, produced after
  multiple Read/Bash calls. The rubric excludes routing/plan output. Misfire.

This matters: the system's *own governance sessions cite well*. Several sessions show the
anti-drift behavior working — refusing to call something "Implemented" with no Supabase
handoff trail, quoting verbatim bash output before asserting math.

## Trend

Not reliably measurable here. Dated sessions cluster on a few days (mostly Mar 22–24
automated daily-checks); ~half the corpus is undated. Flags appear across the whole date
range at a similar density. **No slope. Steady floor.**

## Where to actually fix it

The concentrated, automatable failure is the **subagent handoff** (#2): a child agent
reports done/verified, the parent relays it without touching evidence. The hooks
(`post_tool_use.ps1`, `subagent_stop.ps1`) exist to catch exactly this. Recommended next
step: confirm those hooks are firing — a clean subagent slipping a "PASS" through means the
hook didn't fire, which is the higher-leverage fix than prompting.

## Limits (read before quoting any number)
- Auditors are themselves LLM subagents; their raw output had a ~17% false-positive rate
  (10 of ~58 verified). Reported numbers are post-correction but the correction was applied
  to flagged rows, not re-derived for every clean verdict.
- Rate band is ~18–22% depending on FP treatment. Do not quote a single decimal.
- No reliable time-trend. "Deterioration over time" is unconfirmed.
