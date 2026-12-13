---
authority: derived
source: raw/governance--authority_legitimacy_contract.md, raw/canonical--governance--authority_legitimacy_contract.md
last_updated: 2026-04-07
---

# Authority Legitimacy Contract (WQ-165)

## Overview

Defines a pre-adjudication authority legitimacy layer. Authority legitimacy must be evaluated and confirmed before any admissibility evaluation can begin. It is a required precondition to adjudication — not a component of it.

**Frozen invariant:** No admissibility evaluation begins without a valid `AuthorityLegitimacyResult`. Authority that is revoked, superseded, degraded, or context-invalid is structurally prevented from reaching adjudication. Violation allows deterministically admitting structurally valid but illegitimate outcomes.

**Canonical source:** `canonical/governance/authority_legitimacy_contract.md`

## Five Evaluation Questions

Legitimacy evaluation answers exactly five questions. All five must be answered. Unanswered questions fail closed to `illegitimate`.

1. Does the actor hold a recognized authority role for this state class?
2. Is the authority grant currently active (not revoked or expired)?
3. Is the authority valid in the current context (host, session, domain)?
4. Has the authority been superseded by a higher-priority grant?
5. Is the authority degraded below minimum threshold for this operation?

## Output: AuthorityLegitimacyResult

Three outcome states: `legitimate`, `illegitimate`, `context_invalid`.

- `legitimate` → admissibility evaluation may proceed
- `illegitimate` → emit `DenialRecord` with `ILLEGITIMATE_AUTHORITY` reason; admissibility evaluation blocked
- `context_invalid` → emit `DenialRecord` with `CONTEXT_INVALID_AUTHORITY` reason; admissibility evaluation blocked

## Upstream/Downstream

- Upstream: WQ-146 (Admissibility Schema), WQ-147 (Denial as Artifact)
- Downstream: admissibility evaluation layer — no check may begin without a valid result
