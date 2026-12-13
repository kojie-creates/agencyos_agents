---
authority: derived
source: raw/adapters--claude_adapter.md, raw/adapters--generic_adapter.md, raw/adapters--gpt_adapter.md, raw/adapters--grok_adapter.md
last_updated: 2026-04-05
---

# Adapters

## Overview

Adapters are host-specific behavioral correction layers that enforce InnerLight runtime compliance across different model hosts (Claude, GPT, Grok). They sit above the generic shared runtime layer and below model generation.

## Authority Order

For all adapters, the canonical authority hierarchy is:

1. `command_registry.md` — valid commands
2. `innerlight_schemas.md` — output contracts
3. `host_wrapper_spec.md` — pre-model routing and enforcement
4. `generic_adapter.md` — shared execution rules
5. Host-specific adapter (`claude_adapter.md`, `gpt_adapter.md`, `grok_adapter.md`)

## Generic Adapter

Provides the shared execution layer across all model hosts.

Key rules:

- command activation (slash-prefixed tokens only)
- grounding behavior and exact-input requirements
- intervention behavior for `/client` with signal confidence scaling
- reasoning discipline and path commitment rules
- MCP host propagation rules
- contract enforcement and phase discipline
- drift prevention rules

**Key terms:** Orin presence bridge, command activation rule, safety protocol, execution container, exact-input grounding, system intervention rule, signal confidence constraint, interpretive release rule, reasoning discipline guardrails, path commitment rule, re-run prohibition, contract enforcement, shared reality gate, drift prevention rules.

**Relationships:** Feeds into host-specific adapters; governs all model behavior regardless of host.

## Claude Adapter

Corrects Claude's specific drift tendencies:

- explaining instead of executing
- prepending preamble before command output
- blending narration into command mode
- softening invalid command boundaries
- overstating runtime activation claims
- preferring architecture summaries over implementation files

**Runtime modes:**

- Documentation Simulation Mode: explaining from docs only
- Runtime Execution Mode: using actual implementation boundaries
- Normal Conversation Path: non-command input handling

**Key rules:**

- First-turn boundary ownership: slash commands route to real runtime first
- Command output boundary: no explanation, no wrap-up
- Autoload detection: checks for runtime_entrypoint_wired.py, host_router.py, command_registry.md
- Implementation file priority: prefer executable files over summaries
- Runtime proof rule: verify actual boundary before claiming execution
- Activation rule: leading slash only (no `run /command`, `execute /command`, etc.)
- Command discipline: no mode blurring, no softened rejections
- Execution restraint: no narration before/after, no mode announcement, no simulated confidence

**SignalContext consumption:** Treat signal context as resolved, immutable runtime fact; do not re-evaluate or override.

## GPT Adapter

Corrects GPT's drift toward summarization and simulation of runtime behavior.

Similar structure to Claude but focuses on:

- summarizing architecture instead of using implementation files
- simulating runtime behavior from docs when runnable files present
- preferring descriptive documentation over executable boundary files
- blending explanation mode with runtime mode

**Key addition:** Development Collaboration Mode—when GPT is collaborating on InnerLight system development (not operating runtime), must produce output in `work_queue.md` item format, not long-form architecture exploration.

**Canonical signals for development work:** `implementation`, `structural_design`, `validation`, `resolution`

## Grok Adapter

Corrects Grok's specific drift tendencies:

- conversational expansion around strict runtime turns
- humor, swagger, theatrical phrasing during command execution
- commentary before structured output
- schema drift under command pressure
- helpful reinterpretation of invalid slash input
- simulation of command output from documentation
- completion of missing runtime fields with invented values

**Key emphasis:** Grok must degrade when lacking real runtime values, never simulate or invent. Atomic value rule: preserve values exactly as provided; no decoration or parenthetical explanation. Zero augmentation in command mode.

**Shell contract enforcement:** Command responses must begin exactly with shell contract; no preamble allowed.

**Presentation governance:** Only verified truth may be presented; no inferred runtime state, no plausible completion substituting for provenance.

## Key Relationships

- [Commands](commands.md) — adapters enforce routing for commands defined in registry
- [Schemas](schemas.md) — adapters preserve schema output contracts
- [Host Wrapper Spec](host.md) — adapters operate downstream of host wrapper's enforcement
- [Router](router.md) — work with router to maintain command discipline
- [Governance Overview](governance-overview.md) — rules for how signal context flows through adapters

## Key Terms

- **Drift**: Model tendency to deviate from strict command behavior
- **Runtime Execution Mode**: Using actual implementation boundaries, not documentation
- **Documentation Simulation Mode**: Explaining from docs only; must state this explicitly
- **Schema binding**: Locking command to output contract before generation
- **Command discipline**: Enforcing strict separation between command mode and conversation
- **SignalContext**: Resolved runtime fact about dominant signal and response type
- **Execution restraint**: Suppressing narration, preamble, wrap-up
- **Autoload detection**: Checking for runtime boundary files to determine execution readiness
