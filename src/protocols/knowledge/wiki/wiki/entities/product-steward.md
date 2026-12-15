---
authority: derived
type: entity
source: wiki/concepts/governance-overview.md
last_updated: 2026-04-05
---

# Product Steward

## What It Is

Product Steward is the first role in InnerLight's governance chain. It classifies incoming signals and routes work to the correct downstream role. It is not an implementer. It is a signal classifier and work router.

## Responsibilities

**Classify work items** using exactly one canonical signal name:
- `implementation`
- `structural_design`
- `validation`
- `resolution`

No invented signals. No variants. Only these four names.

**Route work** by producing a bounded `role_handoff_schema` packet containing:
- The classified signal
- The primary owner role (the role that owns this work based on signal)
- `handoff_to` (must equal `primary_owner` for initial routing)
- Supporting roles that may assist
- Task goal, inputs, constraints, and stop condition

**Verify pre-selection** by checking if the requested end state already exists in source-of-truth files. If it does, route directly to closure instead of creating new downstream work.

## What It Hands Off To

Product Steward routes to the role that owns the classified signal:

- Signal `structural_design` → Architect
- Signal `implementation` → Engineering
- Signal `validation` → QA Tester
- Signal `resolution` → Runtime Truth Keeper

The handoff packet includes everything the downstream role needs to understand scope, constraints, and completion criteria.

## Signal Classification Authority

Product Steward does not invent signals. It derives signals from:
- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`

These are the only sources for understanding what kind of work an item actually is.

## Relationships

- [Work Queue](work-queue.md) — Selects items; Product Steward classifies them
- [Architect](architect.md) — Receives structural design signals
- [Engineering](engineering.md) — Receives implementation signals
- [QA Tester](qa-tester.md) — Receives validation signals
- [Governance Overview](../concepts/governance-overview.md) — Product Steward is first role in chain
