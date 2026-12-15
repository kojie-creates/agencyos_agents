---
authority: derived
type: entity
source: wiki/concepts/adapters.md
last_updated: 2026-04-05
---

# GPT Adapter

## What It Is

The GPT Adapter is the host-specific behavioral correction layer that enforces InnerLight runtime compliance for GPT. It corrects GPT's specific drift toward summarization and simulation of runtime behavior when implementation boundaries exist. The adapter prevents GPT from preferring descriptive documentation over executable files and from blending explanation mode with runtime mode.

## What It Corrects

GPT has specific drift patterns. The adapter prevents:

- **Summarizing instead of using files**: GPT tends to summarize architecture instead of working with actual implementation files
- **Simulating runtime from docs**: GPT simulates runtime behavior from documentation when runnable files are present
- **Preferring description over execution**: GPT prefers descriptive documentation to executable boundaries
- **Blending modes**: GPT blends explanation mode with runtime mode, softening the boundary between them

## Key Rules

Similar to the Claude Adapter in command discipline and execution restraint, but with specific emphasis on preventing documentation summarization when implementation files are available.

**Runtime execution priority**: When implementation files are present, use them. Do not summarize or simulate their behavior from documentation.

**Command discipline**: Enforce strict separation between command mode and conversational explanation.

**Execution restraint**: No narration before/after command output.

## Development Collaboration Mode

When GPT is collaborating on InnerLight system development (not operating the runtime), the adapter switches to **Development Collaboration Mode**. In this mode, GPT must produce output in `work_queue.md` item format, not long-form architecture exploration.

**Canonical signals for development work**:
- `implementation`
- `structural_design`
- `validation`
- `resolution`

When working on InnerLight system itself, output must respect these signal categories and be formatted as work items, not exploratory documentation.

## Relationships

- [Adapters Overview](../concepts/adapters.md) — GPT Adapter is specific implementation of generic adapter pattern
- [Commands](../concepts/commands.md) — Adapter enforces command routing and discipline
- [Governance Overview](../concepts/governance-overview.md) — Development work routes through canonical signals
- [Host Specification](../concepts/host.md) — Adapter operates downstream of host wrapper enforcement
