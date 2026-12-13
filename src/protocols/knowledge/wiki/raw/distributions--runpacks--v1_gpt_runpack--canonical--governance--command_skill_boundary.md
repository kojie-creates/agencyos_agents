# InnerLight — Command vs Skill Boundary

Status: Canonical
Owner: InnerLight OS
Purpose: Define the boundary between commands and skills, establish their placement in the InnerLight stack, and state the rules that keep them non-overlapping.

---

## 1. What a Command Is

A command is a named, slash-prefixed directive that a user or operator invokes directly.

Properties of a command:

- has a slash prefix (e.g., `/client`, `/profile`, `/runtime`)
- is registered in `canonical/commands/command_registry.md`
- is routed by the runtime command router
- produces output returned directly to the caller
- is either public (user-facing) or developer-facing
- its surface is fixed — commands are not added or removed without registry authority

The current command surface is defined exclusively in `canonical/commands/command_registry.md`. That file is the only authority.

---

## 2. What a Skill Is

A skill is a bounded, named capability that the system invokes internally to support execution.

Properties of a skill:

- has no slash prefix
- is not registered in the command registry
- is not user-invokable directly
- is invoked by the system, not by the operator
- produces output that the system uses — not output returned directly to the caller
- does not constitute a new command or entrypoint

---

## 3. Stack Placement

```
┌─────────────────────────────────────┐
│         Command Surface             │  ← operator/user invokes directly
│  (canonical/commands/command_registry.md)  │
├─────────────────────────────────────┤
│         Skill Layer                 │  ← system invokes internally
│  (subordinate to command registry)  │
└─────────────────────────────────────┘
```

Skills live below the command surface. They do not sit beside it, extend it, or replace it.

A skill cannot elevate itself to the command surface. A command cannot delegate its authority to a skill.

---

## 4. Invocation Rules

Commands:

- invoked by the operator or user via slash-prefixed input
- routed by the runtime command router
- authority comes from the command registry

Skills:

- invoked by the system during execution of a command or internal process
- not invokable by the user directly
- invocation is system-controlled, not operator-controlled
- a skill may only be invoked where the system has defined a call site

---

## 5. Non-Overlap Rules

A surface element is a command if and only if it satisfies all three:

1. slash-prefixed
2. registered in `canonical/commands/command_registry.md`
3. user/operator-invokable

A surface element is a skill if and only if it satisfies all three:

1. no slash prefix
2. not in the command registry
3. system-invoked only

These conditions are mutually exclusive. No element may satisfy both sets.

Adding a skill does not add a command. Removing a command does not remove a skill. They are maintained independently.

---

## 6. Named Skill Placeholders

The following names are declared as placeholders for future skill definitions. They are names only. They have no behavior, no runtime invocation path, and no implementation at this stage.

| Name | Bounded scope (placeholder) |
|------|-----------------------------|
| Bridge Packet | Structured data contract between the MCP host and the InnerLight runtime |
| Truth Boundary | Constraint surface for validating claims against evidence |
| Work Queue | Governance surface for work item selection and routing |
| Regression Tracker | Record of behavioral regressions across execution runs |

These placeholders will be defined and built in Phase 4. Nothing in this document constitutes a Phase 4 implementation.

---

## 7. What Skills Are Not

Skills are not:

- new commands or slash-prefixed entrypoints
- additions to the command registry
- workflow authorities with execution scope beyond their call site
- roles with independent invocation authority
- shadow commands that bypass the command router
- replacements for existing commands
- specs detailed enough to function as executable behavior without further definition

A skill that acquires any of these properties has drifted out of its layer.

---

## 8. Authority Boundary

This document governs the command vs skill distinction only.

It does not govern:

- the command registry (see `canonical/commands/command_registry.md`)
- runtime command routing (see `canonical/router/command_router.md`)
- role execution rules (see `canonical/governance/execution_layer_rules.md`)
- Bridge Packet schema (see `canonical/schemas/bridge_packet_schema.md`)
