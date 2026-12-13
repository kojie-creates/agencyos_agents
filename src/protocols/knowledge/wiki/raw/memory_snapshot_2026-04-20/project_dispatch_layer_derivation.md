---
name: Dispatch-layer governance — independent derivation record
description: IP boundary record for the pre-dispatch EVF/Witness extension work. Documents that the gap and scope predate Kimberly Orihuela's 2026-04-20 OM+PCS disclosure, and establishes vocabulary firewall.
type: project
originSessionId: 64050d0a-c804-4f48-96a3-1f96253500e0
---
Paper trail for independent derivation of the dispatch-layer governance work (umbrella epic: WQ-UNI-295 closure).

**Why:** Kimberly Orihuela disclosed her OM + PCS system on LinkedIn 2026-04-20 — a deterministic admission gate + persistent constraint store. Our scoping of an analogous extension to OBEXGATE was drafted the same day. The gap we are addressing, the architectural primitives we are extending, and the meta-governance commitment all predate her disclosure. This memory records that, so any future IP question has a dated answer.

**How to apply:** Before drafting any ticket, commit, doc, or external comm touching dispatch-layer governance: (1) use only the vocabulary listed in the *Allowed* section below, (2) avoid every term in the *Do-not-use* section, (3) do not accept Kimberly's test script into the repo / CI / derived artifacts.

## Pre-existing evidence of the gap (all before 2026-04-20)

- `project_meta_governance_principle.md` — "OBEXGATE applied to ourselves"; WQ-UNI-295 as first proof.
- `feedback_lane_b_attestation_pattern.md` — 6 of 6 EVF tickets failed §4.5 field compliance post-revision (2026-04-18).
- `feedback_attestation_clean_env_pattern.md` — second occurrence of the same defect class confirmed 2026-04-18.
- `feedback_brief_discipline.md` — producers deviate from brief rules when local fix is easy; spec quality closes waivers.
- `feedback_implicit_constraints_invariant.md` — five-deviation Lane A pattern (2026-04-19); producers expand into unfenced authority spaces.
- `feedback_pre_digested_briefs.md` — process-level brief format mitigates but does not eliminate defects.
- `project_section_4_5b_gap.md` — §4.5b doc-deliverable variant gap, scope item on WQ-UNI-337.

Each documents, in dated memory, that dispatch-layer governance was procedurally enforced and degrading. The *need* is ours and pre-dated.

## Pre-existing architectural primitives we are extending

- **EVF as blocking gate** — canonical 2026-04-20 per `project_obexgate_three_layer.md` (Amelie's canonicalization; structurally present earlier).
- **Witness tetrad** — `project_witness_pattern.md`; author of a claim cannot be its final verifier.
- **Tamper-evident audit** — competitive pillar 3; hash-chain signed log entries.
- **Six Dimensions of Governance** — `project_six_dimensions_governance.md`; locked 2026-04-20.

The dispatch-layer work is EVF + Witness lifted from runtime to the brief stratum. No new architectural primitive is imported.

## Vocabulary firewall

### Do-not-use (Kimberly's vocabulary, avoid in all internal + external artifacts)

- "OM" / "Ontology Manager" (acronym expansion inferred, still hers)
- "PCS" / "Persistent Constraint Store"
- "admission layer" / "admission gate"
- "deterministic execution boundary" (as a system name — the concept is fine; the phrasing is hers)
- "reduces what the system is allowed to become"
- The phrase pairing "upstream formation and persistence" as a dimension label

### Allowed (our vocabulary, rooted in existing architecture)

- "Pre-dispatch EVF invariant" / "dispatch-stratum EVF"
- "Dispatch Invariant Ledger" or "Constraint Canon"
- "Dispatch-layer Witness"
- "Brief-stratum enforcement"
- "Formation dimension" / "persistence dimension" (Six Dimensions language, ours)
- "Structural brief validation"

## Non-import of test script

Kimberly offered her OM+PCS test script 2026-04-20. Decision: do not accept into repo, CI, derived artifacts, or as design reference. If validation of her thesis is needed, work from the *publicly-stated violation categories* she listed in her LinkedIn message (ambiguous "unreachable," blacklisted phrases, missing numeric guardrail, missing branch enumeration) — those are descriptions of defect classes that already exist in our memory record, not her IP.

## If collaboration becomes desirable

Route through an explicit agreement, not through absorption. Kimberly's layer may legitimately plug in as a peer component (like EVF via Niti Logic) rather than be replicated. That is a separate decision and should be made with her, not without her.
