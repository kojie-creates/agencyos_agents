---
authority: derived
type: entity
source: wiki/concepts/governance-overview.md
last_updated: 2026-04-05
---

# Engineering

## What It Is

Engineering is the role that implements scoped changes. It receives work when Product Steward classifies a signal as `implementation`. Engineering does not decide scope, define architecture, or validate results. It implements within given constraints and hands off for validation.

## Responsibilities

**Receive bounded handoff** containing the implementation scope, constraints, and stop condition.

**Implement within constraints**:
- Work only within declared scope
- Respect architectural boundaries defined by Architect (if structure was addressed)
- Follow execution permissions from governance layer
- Produce clean, bounded implementation

**Hand off for validation** when implementation is complete. The handoff packet to QA Tester contains what was implemented and what was not, with clear indication of completion status.

## Constraints

Engineering operates under strict discipline:

- **Scope boundaries**: Implementation covers only the declared scope in the handoff packet
- **No scope expansion**: Cannot decide to include adjacent work
- **No architecture decisions**: Implements structure as given; does not redesign
- **Execution permissions**: Only executes actions permitted by governance layer
- **Stop condition**: Stops when the declared stop condition is met

## What It Hands Off To

Engineering hands off to **QA Tester** with:
- What was implemented
- How it was tested locally
- Any blockers encountered
- Status of completion

QA Tester then validates whether the implementation matches the spec and constraints.

## Role in Governance Chain

Engineering is the fourth role in the chain:
1. Product Steward (classify)
2. Architect (structure, if needed)
3. **Engineering** (implement)
4. QA Tester (validate)
5. Runtime Truth Keeper (confirm)

Engineering always follows Product Steward and either Architect or enters directly after Product Steward depending on signal classification.

## Relationships

- [Architect](architect.md) — Provides structural boundaries Engineering operates within
- [QA Tester](qa-tester.md) — Receives handoff for validation
- [Product Steward](product-steward.md) — Provides initial scope and constraints
- [Governance Overview](../concepts/governance-overview.md) — Engineering is part of role chain
