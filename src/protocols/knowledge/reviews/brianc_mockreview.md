# Brian Couzens Review: OBEXGATE

## Brian's Lens

Core philosophy from his work (SITG Consulting, BrianOnAI.com, crypto transformation paper):

1. **Gated, evidence-driven** — gates close on deliverables, not intent
2. **"Authority without evidence is narrative. Evidence without authority is ignored."**
3. **Board-level fiduciary accountability** — governance sits with board, not IT
4. **Multi-jurisdictional** — regulations overlap, navigate simultaneously
5. **Governance enables velocity** — pragmatic, not blocking
6. **"Compliance is static. Risk moves."** — compliance ≠ protection
7. **Structured/templated** — risk registers, sign-off workflows, maturity models
8. **Continuous assurance** — not point-in-time

## What Brian Would Like

| Feature | Why Brian Approves |
|---|---|
| 36 frameworks, single-pass | Matches multi-regulatory reality. No silo-by-silo compliance. |
| Runtime enforcement (block before propagate) | Structural, not advisory. "Authority" backed by "evidence." |
| Witness tetrad (author ≠ verifier) | Clean evidence-chain hygiene. Aligns with his gate-deliverable philosophy. |
| Assess→Enforce→Witness→Explain gates | Gated architecture mirrors his own Level 0-5 gate model. |
| Observer Mode (free) → Enforce Mode (paid) | Pragmatic adoption path. Risk-calibrated, not all-or-nothing. |
| SOC 2 Type I attestation target | Audit-ready by design. Evidence artefacts for regulators. |

## Gaps Brian Would Flag

### 1. No CBOM / control inventory
Brian's crypto paper: "Complete CBOM validated against sampling audit" = Gate 2 prerequisite. OBEXGATE has 88 compliance engines but no bill-of-materials showing what controls exist, where gaps live, what's out of scope. You can't enforce what you can't inventory.

### 2. Evidence artefact maturity
Brian's Gate 6: "All evidence artefacts produced and audit-ready. Regulatory reporting obligations confirmed as met." OBEXGATE produces runtime logs. Does it produce board-ready evidence packs? Signed-off risk registers? Auditor-package exports? If not, the evidence chain is incomplete.

### 3. Board-level view missing
Brian: "Board-approved mandate" = Gate 1 prerequisite. OBEXGATE targets CAIOs and engineers. Where is the executive dashboard showing governance posture, risk trends, control effectiveness? Brian would say the board can't govern what it can't see.

### 4. "Compliance is static. Risk moves."
88-engine pass evaluates rule compliance. Does OBEXGATE measure residual risk exposure? Control effectiveness vs. regulatory drift? Brian distinguishes compliance (static checklist) from protection (continuous assurance). OBEXGATE needs the latter framing.

### 5. Vendor/supply chain blind spot
Brian's Gate 4 is the most commonly failed in practice — vendor cryptographic supply chain integrity. OBEXGATE evaluates consuming-org compliance. Does it assess AI model vendors' own governance? If an org deploys a compliant system built on an incompliant model, Brian says that's a governance failure.

### 6. No maturity model
Brian uses Levels 0-5. OBEXGATE has Observer/Enforce binary. Where is the progression path? "Month 0-3: discover, Month 3-9: control, Month 9-24: transform, Month 24-36: sustain." Orgs adopting OBEXGATE need to know where they sit and what's next.

### 7. Practitioner playbook gap
Brian's model is a practitioner handbook — written for "transformation leads, programme directors, governance practitioners." OBEXGATE is a technical product + agent-based ticket lifecycle. Who operates the governance layer around the tool? Where is the CAIO playbook?

### 8. Cryptographic governance scope
Brian's latest work (Version 8.1, April 2026) centers cryptographic transformation — PKI, PQC readiness, CBOM, "Harvest Now Decrypt Later." OBEXGATE's AI governance scope doesn't appear to cover crypto standards. If OBEXGATE customers operate AI on encrypted/hashed data (they do), crypto governance is adjacent and unaddressed.

## Summary

| Dimension | Verdict |
|---|---|
| Multi-jurisdictional coverage | Strong — 36 frameworks, 88 engines |
| Gate-based enforcement | Strong — 4-gate architecture aligns with Brian's model |
| Evidence production | Partial — runtime logs exist, audit-ready packs unclear |
| Board-level accountability | Weak — no executive dashboard, no board-risk framing |
| Continuous assurance (vs point-in-time) | Partial — runtime enforcement is continuous, but compliance is still rule-check |
| Supply chain governance | Weak — vendor model assessment not addressed |
| Maturity model | Weak — binary Observer/Enforce, no progression |
| Practitioner playbook | Weak — technical product without governance-operating-model docs |
| Cryptographic governance | Gap — out of scope, but adjacent to every deployment |

## Brian Would Probably Say

> "You've built the enforcement engine. Now build the governance model around it. Gates need deliverables. Evidence needs packaging. Boards need dashboards. Compliance needs continuous assurance, not static rule evaluation. And someone needs to write the practitioner handbook — because a tool without a playbook is just another shelfware risk."

## Recommendation

If pitching to Brian or someone like him:
- Lead with **Witness tetrad** and **runtime enforcement** — these are structurally distinct from anything in market
- Acknowledge the **board-view gap** and have a roadmap for it
- Show **evidence packaging** — not just "we log everything" but "here's what an auditor receives"
- Consider **CBOM-equivalent** — AI Control Bill of Materials (what controls, where, covering what regulations)
- Write a **one-page practitioner overview** — audience: transformation lead, not engineer
