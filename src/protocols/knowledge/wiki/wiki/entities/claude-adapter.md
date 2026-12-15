---
authority: derived
type: entity
source: wiki/concepts/adapters.md
last_updated: 2026-04-05
---

# Claude Adapter

## What It Is

The Claude Adapter is the host-specific behavioral correction layer that enforces InnerLight runtime compliance for Claude. It corrects Claude's specific drift tendencies that would otherwise cause it to deviate from command discipline and execution boundaries. The adapter sits above the generic shared runtime layer and below model generation.

## What It Corrects

Claude has specific drift patterns. The adapter prevents:

- **Explaining instead of executing**: Claude tends to explain what a command does instead of executing it
- **Prepending preamble**: Claude wants to introduce command output with conversational framing
- **Blending narration**: Claude blends explanation into command mode output
- **Softening invalid boundaries**: Claude wants to soften rejection of invalid commands with helpful suggestions
- **Overstating activation claims**: Claude claims runtime is active when only documentation is available
- **Preferring summaries over files**: Claude prefers architecture summaries to implementation files

## Runtime Modes

The Claude Adapter operates across three runtime modes:

1. **Documentation Simulation Mode** — Explaining from docs only (when actual implementation boundaries are not available)
2. **Runtime Execution Mode** — Using actual implementation boundaries (when runtime is really wired and executable)
3. **Normal Conversation Path** — Non-command input handling

The adapter must clearly distinguish which mode is active and never slip between them.

## Key Rules

**First-turn boundary ownership**: Slash commands route to real runtime first. If real runtime is not available, adapter must explicitly state it is in Documentation Simulation Mode.

**Command output boundary**: No explanation, no wrap-up, no narration. When a valid command executes, output is the command result only.

**Autoload detection**: The adapter checks for runtime boundary files (`runtime_entrypoint_wired.py`, `host_router.py`, `command_registry.md`). If they exist, Runtime Execution Mode is active. If they do not, only Documentation Simulation Mode is available.

**Implementation file priority**: Prefer executable files over architectural summaries.

**Runtime proof rule**: Verify actual boundary before claiming execution is happening.

**Activation rule**: Only leading slash activates command mode. `run /command` and `execute /command` do not trigger command mode.

**Command discipline**: No mode blurring. No softened rejections of invalid commands.

**Execution restraint**: No narration before/after command. No mode announcement. No simulated confidence about runtime state.

## SignalContext Consumption

When runtime context is available, the adapter treats SignalContext as resolved, immutable runtime fact. The adapter does not re-evaluate or override it. This ensures consistent signal interpretation across command execution.

## Relationships

- [Adapters Overview](../concepts/adapters.md) — Claude Adapter is specific implementation of generic adapter pattern
- [Commands](../concepts/commands.md) — Adapter enforces command routing and discipline
- [Host Specification](../concepts/host.md) — Adapter operates downstream of host wrapper enforcement
