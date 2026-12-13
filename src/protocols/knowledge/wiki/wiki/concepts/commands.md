---
authority: derived
source: raw/commands--command_registry.md
last_updated: 2026-04-05
---

# Commands

## Overview

Commands are the executable surface of InnerLight. They define what actions users can invoke through slash-prefixed tokens.

## Command Registry Authority

The canonical source of truth: `command_registry.md`

Only commands listed in the registry are valid. No adapters, schemas, or routers may invent, remove, or rename commands.

## Public Commands

- `/profile` — Load active runtime context from a profile artifact
- `/client` — Generate client-ready artifact bundles
- `/advice` — Provide structured InnerLight guidance
- `/reveal` — Expose bounded runtime transparency
- `/help` — Display available commands and usage guidance

## Developer Commands

- `/runtime` — Display runtime health and execution fingerprint
- `/verify` — Run the verification suite
- `/debug` — Expose bounded structural diagnostics
- `/test` — Execute bounded system tests
- `/memory` — Display recorded memory events from persistent memory store
- `/trace` — Display bounded structural replay of last decisive execution path
- `/remember` — Extract and persist durable semantic fact to persistent context layer (Tier 4)

**Note:** Developer commands not surfaced in public `/help` output.

## Legacy Compatibility Commands

Deprecated and internal-only during migration:

- `/pipeline`
- `/product`
- `/strategy`
- `/agents`
- `/genome`
- `/os`
- `/reflect`

**Rules:**
- Not part of public surface
- Must not appear in public help output
- May be removed after migration

## Activation Rule

Only leading slash-prefixed tokens activate command mode:

- Valid: `/help`, `/client raouf-ali`, `/runtime`
- Invalid: `run /help`, `execute /client`, `call /runtime`

Wrapper-like prose does not activate command mode.

## Status Values

All commands return one canonical status:

- `executed` — Command completed according to schema and build contract
- `blocked` — Command recognized but execution prevented by rule/boundary/capability
- `incomplete` — Command recognized but required inputs unresolved
- `invalid_command` — Slash token does not match valid command

## Key Relationships

- [Adapters](adapters.md) — enforce command discipline
- [Schemas](schemas.md) — define output structure for each command
- [Host Wrapper Spec](host.md) — validates commands before routing
- [Router](router.md) — routes validated commands to execution
- [Governance Overview](governance-overview.md) — defines governance boundaries around command execution

## Key Terms

- **Command token**: The slash-prefixed word (e.g., `/help`)
- **Activation**: Detection of leading slash prefix
- **Validation**: Exact-match check against command registry
- **Command mode**: Execution path for command input
- **Conversational mode**: Execution path for non-command input
- **Shell contract**: Minimum required output structure: `command: /<name>` and `status: <value>`
- **Schema binding**: Locking command to output contract before execution
