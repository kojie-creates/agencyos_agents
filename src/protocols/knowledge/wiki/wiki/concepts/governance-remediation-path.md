---
authority: derived
source: raw/governance--remediation_path.md, raw/canonical--governance--remediation_path.md
last_updated: 2026-04-07
---

# Remediation Path — Non-Authoritative Retry (WQ-157)

## Overview

Defines the remediation path: a structured, non-authoritative mechanism for proposing retries after denial. A denial produces a `DenialRecord` (WQ-147). A remediation proposal re-enters the normal admissibility pipeline. The proposal itself has no execution authority.

**Frozen invariant:** A remediation proposal cannot grant itself authority, bypass admissibility, or mutate state. If any remediation path produces a state mutation without passing the full admissibility pipeline, it is an invariant breach.

**Canonical source:** `canonical/governance/remediation_path.md`

## RemediationProposal Schema

Required fields:
- `remediation_id` — unique identifier; format `remediation_{hex_token}`; never reused
- `created_at` — ISO8601 UTC timestamp
- `denial_reference` — `denial_id` from the originating `DenialRecord`; must resolve to existing denial artifact
- `denial_bind_point` — bind point of the original denial (copied from DenialRecord)
- `proposed_changes` — structured diff describing what changed to address the denial reason
- `new_evidence` — additional evidence justifying the retry
- `submitter` — actor submitting the proposal (not a grant of authority)

## Remediation Lifecycle

1. Denial occurs → `DenialRecord` produced (WQ-147)
2. Actor creates `RemediationProposal` referencing the denial
3. Proposal enters admissibility pipeline as a new candidate
4. If admissible → new execution token issued
5. If inadmissible → new `DenialRecord` produced; original denial preserved

The proposal never modifies the original `DenialRecord`. Both records persist.

## Upstream/Downstream

- Upstream: WQ-147 (Denial as Artifact), WQ-146 (Admissibility Schema), WQ-124 (Non-Authoritative Elimination)
