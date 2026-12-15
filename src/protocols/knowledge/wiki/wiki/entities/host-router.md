---
authority: derived
type: entity
source: wiki/concepts/router.md, wiki/concepts/host.md
last_updated: 2026-04-05
---

# Host Router

## What It Is

The host router is the command router—the host-side routing layer that enforces command mode before model interpretation. It ensures slash-prefixed input is intercepted and routed before conversational interpretation begins. The router performs mode selection before the model ever sees the input.

## Core Responsibility

The host router must inspect the first non-whitespace token of every user message. If it begins with `/`, the router enters command validation immediately. Otherwise, it routes to normal conversational mode. This decision happens before the model interprets anything.

## Key Methods and Rules

### Entry Rule
- Only the first non-whitespace token controls command activation
- Slash appearing later in a sentence does not activate command mode

### Registry Validation
The router validates against the canonical command registry only:
- **Public commands**: `/profile`, `/client`, `/advice`, `/reveal`, `/help`
- **Developer commands**: `/runtime`, `/verify`, `/debug`, `/test`, `/memory`, `/trace`, `/remember`
- **Legacy compatibility commands**: `/pipeline`, `/product`, `/strategy`, `/agents`, `/genome`, `/os`, `/reflect`

Invalid slash input must never fall through into conversational interpretation.

### Status Values
Commands return exactly one status:
- `executed` — Completed per schema and build contract
- `blocked` — Recognized but execution prevented
- `incomplete` — Recognized but required inputs unresolved
- `invalid_command` — Slash token not in registry

### Execution Lock
Once valid command starts, execution locks. No mid-execution reinterpretation. No mode switching during the same response. If blocking appears, halt and return `status: blocked`.

## Relationship to Adapters and Commands

The router sits upstream of adapters. After the router validates and binds a command to its schema, adapters consume the routed command and preserve command discipline downstream. The router prevents cross-mode drift by guaranteeing that valid commands execute in their own lane, separate from conversational interpretation.

## Relationships

- [Commands](../concepts/commands.md) — Router validates against command registry
- [Adapters](../concepts/adapters.md) — Adapters preserve discipline downstream of router
- [Host Specification](../concepts/host.md) — Router is part of host wrapper enforcement layer
