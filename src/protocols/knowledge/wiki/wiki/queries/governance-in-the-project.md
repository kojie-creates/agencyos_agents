---
authority: derived
type: query-output
date: 2026-04-05
question: How does governance show in the project?
sources:
  - wiki/concepts/governance-overview.md
  - wiki/concepts/innerlight-os-whitepaper.md
  - wiki/concepts/router.md
  - wiki/concepts/adapters.md
  - wiki/concepts/commands.md
  - wiki/concepts/identity.md
---

Governance shows up in three distinct layers of the project:

## 1. Work Selection and Routing

The most visible layer. `work_queue.md` is the single authority for what gets worked on. Nothing else — handoff packets, prior outputs, conversation history — may influence item selection. The first open item is selected, classified with a canonical signal (`implementation`, `structural_design`, `validation`, `resolution`), and routed to the right role via a bounded `role_handoff_schema` packet.

Source: [Governance Overview](../concepts/governance-overview.md) [authority: derived]

## 2. Role Chain Enforcement

Governance defines who does what and in what order:

> Product Steward → Architect → Engineering → QA Tester → Runtime Truth Keeper → Distribution Packager

Not every item traverses the full chain — signal and stop conditions control which roles activate. The currently executing role is the only one that can produce a new handoff packet. No skipping ahead.

Source: [Governance Overview](../concepts/governance-overview.md) [authority: derived]

## 3. Execution Boundaries

Governance rules appear inside the runtime itself: execution permissions, context discipline, escalation rules, transport boundaries, truth boundaries, and validation authority are all separate canonical files under `canonical/governance/`. These aren't soft guidelines — they're the rules the runtime enforces on every turn. The execution boundary concept from the whitepaper is the runtime expression of these governance contracts.

Source: [InnerLight OS Whitepaper](../concepts/innerlight-os-whitepaper.md) [authority: derived]

## Core Pattern

Across all three layers, governance follows the same pattern: **no implicit authority**. Signal classification uses only canonical names. Routing uses only source-of-truth files. Execution uses only admitted states. Every decision traces back to a named contract.
