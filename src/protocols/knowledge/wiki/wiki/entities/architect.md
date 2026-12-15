---
authority: derived
type: entity
source: wiki/concepts/governance-overview.md
last_updated: 2026-04-05
---

# Architect

## What It Is

Architect is the role that defines system structure and boundaries when signal classification surfaces structural design work. It receives work only when Product Steward classifies a signal as `structural_design`. It is not involved in all work items—only those requiring architectural decision.

## Responsibilities

**Receive bounded handoff** containing the structural design problem, constraints, and stop condition.

**Define structure** by producing:
- Architecture decisions that clarify system boundaries
- How new work relates to existing structure
- What constraints apply to downstream execution
- Clear stop condition for when structure definition is complete

**Hand off clarity** to the next role in the chain. The handoff packet from Architect to downstream roles must contain precise structural constraints that Engineering or other roles use for scoped execution.

## What It Receives

Architect receives a `role_handoff_schema` packet from Product Steward containing:
- Classified signal: `structural_design`
- The structural problem needing resolution
- Constraints on redesign scope
- Clear stop condition for design completion

## What It Produces

Architect produces:
- Structural decisions documented as boundaries
- Updated role handoff packet with refined constraints for downstream roles
- Clear definition of where new work fits in existing architecture

Once Architect defines structure, the handoff passes to the role that will implement those structural decisions (typically Engineering for bounded structural implementation).

## Role in Governance Chain

Architect is the third role in the chain:
1. Product Steward (classify)
2. (Architect → when structural_design signal)
3. Engineering (implement)
4. QA Tester (validate)

Architect is not in every work item's path. It enters only when structural design is classified as the dominant signal.

## Relationships

- [Product Steward](product-steward.md) — Routes structural design signals to Architect
- [Engineering](engineering.md) — Receives handoff when structure is defined
- [Governance Overview](../concepts/governance-overview.md) — Architect is part of role chain
