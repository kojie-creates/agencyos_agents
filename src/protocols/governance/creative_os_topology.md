# Creative OS Topology — Master Canonical Transfer Specification

Status: Canonical
Owner: Architect
Purpose: Invariant topology layer for the Creative OS. This document is the outer frame only.
Depth lives in knowledge/wiki/wiki/concepts/governance-*.md and related concept docs.
This document is the index; the wiki is authoritative for semantic detail.

Relates to:
  context/governance/agent_definition_schema.md  (archetype registry)
  runtime/signal/signal_engine.py                (signal classification)
  runtime/resolution/profile_resolver.py         (client agent materialization)

---

## §1 Transfer Guarantee

This specification defines the invariant topology of the Creative OS. It is the topology
layer only — it does not absorb governance detail. Where §1–§14 reference archetypes,
signals, or modes, the canonical definitions live in agent_definition_schema.md.

---

## §2 Node Structure

Nodes are fixed functional role-positions. 7 total: Self (center) + 6 outer
(AI, Idea, Edit, Content, Identity, Practice). Each outer node represents an archetype's
role relative to Self. Topology is fractal — the same 7-node shape recurs at
runtime/agents scale and at ecosystem scale.

---

## §3 Signal Routing

Signal-first. One signal holds the floor at a time (Talking Stick Rule). Only the OS
signal classifier may write agent_topology — not the model, not the user, not the frontend.

---

## §4 Archetype Registry Reference

Archetypes are Meaning Surface tuning over invariant Truth Edge. Nodes = Truth Edge
(structure does not bend). Archetype/posture = how that truth lands for this person in
this moment.

Canonical archetype registry: see context/governance/agent_definition_schema.md §4.
As of 2026-04-21, the canonical registry contains 12 archetypes.

---

## §5 Arc Layer Reference

Registered arcs: see context/governance/arc_layer_amendment.md.

---

## §6 Domain Adaptation

Domain Adaptation is the canonical mechanism for fractal instantiation:
(profile, domain context, archetype base, host capability) → domain-adapted agent.
Contract: context/governance/domain_adaptation_contract.md.

---

## §7 Archetype Candidate List

The following are the canonical archetype candidates recognized by the Creative OS topology.
Candidates become registered archetypes only when listed in agent_definition_schema.md §4.
All 12 candidates below are registered as of 2026-04-21.

| Candidate          | Status     | Registry Entry     |
|--------------------|------------|--------------------|
| Weaver             | Registered | Weaver             |
| Creator            | Registered | Creator            |
| Artist             | Registered | Artist             |
| Teacher            | Registered | Teacher            |
| Mystic             | Registered | Mystic             |
| Explorer           | Registered | Explorer           |
| Therapist          | Registered | Therapist          |
| Protector          | Registered | Protector          |
| Sovereign          | Registered | Sovereign          |
| Steward of Process | Registered | Steward of Process |
| Steward of Systems | Registered | Steward of Systems |
| Jester             | Registered | Jester             |

### §7.1 Amendment History

- Pre-2026-04-21: 7 registered archetypes (Weaver, Mystic, Steward of Process, Teacher,
  Protector, Sovereign, Steward of Systems). Generic "Steward" appeared as an unresolved
  candidate — collapsed into the canonical split above. Jester appeared as a latent
  unregistered candidate.
- 2026-04-21 (WQ-UNI-2959): Expanded to 12 registered archetypes by adding Creator,
  Artist, Explorer, Therapist, Jester. Generic Steward removed from candidate list —
  it was never a standalone archetype; Steward of Process and Steward of Systems are
  the canonical form.

### §7.2 Candidate Constraints

- Generic "Steward" is NOT a candidate and NOT a registered archetype. The canonical
  split into Steward of Process + Steward of Systems is the only valid form.
- Jester is a registered archetype as of 2026-04-21. Jester challenges premise, not
  authority. Jester is NOT Outlaw.

---

## §8–§14 Invariant Topology

Sections 8 through 14 carry the invariant topology per the Master Canonical Spec.
These sections are under-specified relative to the wiki depth layer. Before citing §8–§14
semantics, verify against knowledge/wiki/wiki/concepts/governance-*.md.

This scaffold is intentional — the Master Spec is the topology index, not the detail source.

---

## Amendment Control

Amendments to this document require governance review by Architect.
Signal-to-archetype mapping changes require corresponding update to signal_engine.py.
Archetype registry changes require corresponding update to agent_definition_schema.md §4.
