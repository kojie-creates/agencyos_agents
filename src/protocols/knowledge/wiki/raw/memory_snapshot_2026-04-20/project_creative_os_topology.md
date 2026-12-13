---
name: Creative OS topology and spec/governance split
description: The Master Canonical Spec is the outer frame of a two-layer document; the governance wiki is the depth layer. Includes resolved semantics for nodes, archetypes, signals.
type: project
originSessionId: 37bd4f3e-451c-4315-9a5a-3868438742d5
---
The Creative OS Master Canonical Transfer Specification (the 14-section numbered doc) is **not self-sufficient and should not try to be.** It is the outer frame — invariant topology only. Depth lives in `knowledge/wiki/wiki/concepts/governance-*.md` and `concepts/identity.md`, `session-flows.md`, `prototype-architecture.md`, `innerlight-os-whitepaper-v8.md`.

**Why:** Analysis session 2026-04-19 confirmed that the Master Spec's §14 transfer guarantee is false if read in isolation — four blocking semantic gaps plus a §4/§9 contradiction. But the wiki already closes all of them. The spec functions correctly as an *index* into the wiki; it fails as a standalone artifact.

**How to apply:**
- When revising the Master Spec, do not grow it until it absorbs governance detail. Rewrite §1 and §14 to declare it as the topology layer and point explicitly at the wiki. That makes the transfer guarantee honest.
- When asked about Creative OS semantics, check the wiki concepts folder before answering from the spec alone. The spec is compressed; the wiki is authoritative.

## Resolved semantics (from Kojie, this session)

- **Nodes are fixed functional role-positions.** 7 total: Self (center) + 6 outer (AI, Idea, Edit, Content, Identity, Practice). Each outer node represents an archetype's *role* relative to Self. Same 7 shape recurs in `runtime/agents/active_agent_mapper.py:PROCESS_AGENTS` and at 26-agent ecosystem scale — topology is fractal.
- **Each node carries equal weight.** No weighting layer, no gating layer. Process is `signal → loop → next steps`.
- **Archetypes are Meaning Surface tuning over invariant Truth Edge** (from `identity.md`). Nodes = Truth Edge (structure does not bend). Archetype/posture = how that truth lands for this person in this moment. Postures: Guide, Witness (seen in `session-flows.md`); transitions follow the user's pace, not the system's eagerness.
- **Signal-First + Talking Stick Rule** (from `identity.md` SOUL section) govern loop advancement. One signal holds the floor at a time. Only the OS signal classifier may write `agent_topology` — not the model, not the user, not the frontend. This is enforced by `agent-activation-authority.md`.
- **The system's name is Orin Blade.** Orin = listens until signal is clear. Blade = moves when clarity arrives. This is not branding — it *is* the signal→loop→next-steps mechanic named as character.

## Structural laws the Master Spec omits but governance enforces

1. **Six-dimensional governance completeness** (`governance-completeness.md`): execution, upstream formation, persistence, ingestion, external grounding, cross-system composability. Dimensions 1–4 closed; 5 and 6 were open as of 2026-04-05 (verify current status before citing).
2. **Authority legitimacy precedes admissibility** (`governance-authority-legitimacy.md`): 5-question pre-adjudication check; fail-closed on any unanswered.
3. **External Grounding** (`governance-external-grounding.md`): Self cannot ground itself. Every signal must trace to an `external_origin` terminus. This is *why* Self is receiver, not generator — structural law, not philosophical preference.
4. **Authority Root Independence** (`governance-authority-root-independence.md`): a verifier sharing authority root with the committing system can only self-certify. This formalizes the Witness tetrad rule (author ≠ final verifier). Implication: the archetype that produces at a node cannot be the archetype that verifies at it.
5. **Domain Adaptation** (`governance-domain-adaptation.md`) is the canonical mechanism for fractal instantiation: (profile, domain context, archetype base, host capability) → domain-adapted agent. This is how the invariant topology gets bound to a specific signal domain.

## Known open items

- Master Spec §6–§8 (archetypes, modes) are under-specified relative to the registry formalization in `governance-agent-definition-schema.md`. The 9 archetypes in §7 are candidates; they become canonical only when registered.
- Master Spec §11 ("No modification allowed") reads as stone-tablet but the real integrity layer is the six-dimension completeness model with typed failure constants. Revision should reference the dimensional model.
- Master Spec has no explicit statement that the topology recurs across scales. The claim is emergent from reading InnerLight + runtime agents + AI Ecosystem docs together. Worth making explicit in `governance-overview.md`.
