---
authority: derived
type: entity
source: wiki/concepts/governance-overview.md
last_updated: 2026-04-05
---

# Work Queue

## What It Is

The work queue (`work_queue.md`) is the single authority for work item selection in InnerLight's governance system. It is not one role among many. It is the canonical source of truth that determines what work gets done, in what order, by whom.

## Selection Rules

The work queue enforces strict selection discipline:

- Select only the first item with `status: open`
- Process exactly one item per run
- Do not infer work from handoff packets, prior outputs, or prior runs
- Do not inspect `handoff_packets/` for item selection, status, or context

The queue is the single authority. Nothing else determines what work is active.

## Pre-Selection Check

Before a work item is classified and routed, the system must inspect current source-of-truth files:
- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`

If the requested end state is already satisfied in those files, the item routes directly to Product Steward for closure. No new downstream role path is created for already-satisfied work.

## Why It's the Only Authority

The work queue exists to prevent work from being inferred from multiple sources. Handoff packets capture past decisions. The queue captures present work. These are separate concerns. Signal classification, role routing, and execution permissions all flow from what the queue declares is open—nothing else.

## Relationship to Role Chain

The role chain (Product Steward → Architect → Engineering → QA Tester → Runtime Truth Keeper → Distribution Packager) executes work selected by the queue. The queue does not route work itself. It only declares what is open. Each role in the chain then handles its portion and may hand off to the next role based on signal classification and completion conditions.

## Relationships

- [Governance Overview](../concepts/governance-overview.md) — Work queue sits within governance framework
- [Product Steward](product-steward.md) — Role that receives work selected by queue
