---
authority: derived
source: raw/router--command_router.md, raw/router--command_router_implementation_brief.md, raw/router--conversation_mediation_contract.md
last_updated: 2026-04-05
---

# Router — Command Router

## Overview

The command router is the host-side routing layer that enforces command mode before model interpretation. It ensures slash-prefixed input is intercepted and routed before conversational interpretation begins.

## Why This File Exists

Adapters, schemas, and builder contracts define what should happen **after** command execution begins.

They do not guarantee that slash-prefixed input is intercepted before conversational interpretation.

The router exists to ensure:

- Slash-prefixed input evaluated before normal chat behavior
- Registered commands validated against canonical registry
- Valid commands dispatched into correct execution mode
- Invalid commands fail explicitly
- Command execution does not drift back into conversation mid-run

## Router Principle

The command router must perform **mode selection before model interpretation**.

Runtime must not allow language model to decide whether `/help`, `/runtime`, or `/client` are commands.

The host must decide that first.

## Entry Rule

For every user message, router must inspect the **first non-whitespace token**.

**Decision rule:**

- If first token begins with `/`, enter command validation
- Otherwise, enter normal conversational routing

Only the first token controls command activation.

Slash appearing later in sentence does not activate command mode unless host policy intentionally expands support.

## Registry Authority

Router must validate slash-prefixed input against canonical command registry only.

**Current valid public commands:**

- `/profile`
- `/client`
- `/advice`
- `/reveal`
- `/help`

**Current valid developer commands:**

- `/runtime`
- `/verify`
- `/debug`
- `/test`
- `/memory`
- `/trace`
- `/remember`

**Current legacy compatibility commands:**

- `/pipeline`
- `/product`
- `/strategy`
- `/agents`
- `/genome`
- `/os`
- `/reflect`

**Rules:**

- Only commands listed in registry are valid
- Adapters may not invent, rename, or remove commands at runtime
- Schemas may not introduce commands absent from registry
- Help output must not surface legacy commands publicly

## Validation Outcomes

After reading first token, router must return exactly one of these outcomes:

### A. Valid public command

Dispatch to **Public Command Mode**.

### B. Valid developer command

Dispatch to **Developer Command Mode**.

### C. Valid legacy compatibility command

Dispatch to **Legacy Compatibility Mode** only if host policy allows it.

If legacy compatibility disabled, return `status: invalid_command` or other explicit host-defined rejection state.

### D. Unrecognized slash token

Return command-form output with:

- `command: /<token>`
- `status: invalid_command`

Then stop.

Invalid slash input must never fall through into conversational interpretation.

## No Conversational Fallback

Once input classified as command input, runtime must not reinterpret it as normal conversation.

**Disallowed behaviors:**

- Treating `/help` as question about help
- Treating `/runtime` as request for explanation instead of execution
- Turning `/rofile` into plain chat
- Guessing user "probably meant" another command unless typo recovery intentionally implemented
- Asking for permission to execute valid command

Command input either routes successfully or fails explicitly.

## Routing Modes

Router must support these execution modes:

- Direct Answer Mode
- Public Command Mode
- Developer Command Mode
- Reflective Runtime Mode
- Legacy Compatibility Mode

Router selects the mode.

Model does not choose mode after fact.

## Dispatch Rule

After validation, router must bind command to its registered schema path.

Examples:

- `/help` → `/help` schema
- `/runtime` → `/runtime` schema
- `/verify` → `/verify` schema
- `/debug` → `/debug` schema
- `/profile [target]` → `/profile` schema with target hydration behavior
- `/client [target]` → `/client` schema with build-mode behavior

Router does not generate content body.

It selects correct execution lane and prevents cross-mode drift.

## Shell Contract Rule

For any routed command, output must begin with canonical shell contract.

Minimum required fields:

- `command: /<name>`
- `status: <value>`

Additional fields may be required by command schema.

Only allowed exception: one-time host-supported introductory bridge explicitly allowed by adapter (e.g., minimal Orin introduction on first `/help` or `/reveal`).

Outside that exception, command output must not begin with conversational framing.

## Status Model

Router and command executor must preserve these top-level status values:

- `executed` — Command completed per schema and, when applicable, build contract
- `blocked` — Command recognized but execution prevented by rule/boundary/capability
- `incomplete` — Command recognized but required inputs unresolved
- `invalid_command` — Slash token does not match valid command

## Execution Lock

Once valid command starts, execution must lock.

**Rules:**

- No mid-execution reinterpretation
- No mode switching during same command response
- No opportunistic conversion into normal chat
- If blocking condition appears, halt and return `status: blocked`
- Once complete, stop cleanly

Rule exists to prevent command spillover into open-ended conversation.

## Completion Rule

Completed command response must stop when command payload delivered.

Runtime must distinguish:

- Command complete
- Conversation continues

These are not the same state.

Router and host must preserve that boundary so commands do not auto-extend into advisory chat.

## Mixed-Mode Handling

System must preserve real boundary between conversation and commands.

**Examples:**

Conversational input: `I'm feeling stuck in my work.`

Expected: route to normal conversational flow; do not enter command mode.

Command input: `/runtime`

Expected: route to developer command mode; return schema-shaped runtime output; do not blend with advisory language.

Stylistic consistency is not enough.

Execution paths must actually differ.

## /client Special Rule

`/client` must always route into **build mode**, not reflective mode.

**Rules:**

- First token after `/client` is target identifier
- Treat that identifier as build subject, not automatically current speaker
- Resolve any available `/profile`-derived context for that same target before missing-input validation
- Hydrate known fields first
- Run missing-input validation only on still-unresolved fields
- Do not fall back into descriptive chat when build-mode dispatch required

If `/client` never enters build mode, downstream signal confidence testing not meaningful.

## /client Build-Stage Expectations

Once `/client [target]` successfully routed, downstream builder must attempt build contract in order:

1. Generate profession operating system content
2. Generate reflection content
3. Generate agent prompt files
4. Attempt required PDF rendering
5. Verify PDF theme compliance
6. Write outputs into delivery package path
7. Package delivery bundle when supported
8. Return completion status only after file generation succeeds

**Required outputs:**

- `artifacts/delivered/[slug]/profession_os.pdf`
- `artifacts/delivered/[slug]/reflection.pdf`
- `artifacts/delivered/[slug]/agent_prompts/`

If not created, `/client` must not return `status: executed`.

## Host Capability Separation

Runtime must keep these questions separate:

### A. Was the command recognized?

This is a router question.

### B. Could the host complete execution?

This is an execution or builder question.

Recognized command may still end as `blocked` if host cannot complete file writing, PDF rendering, packaging, or another required build step.

That does not change fact that routing succeeded.

## Capability Probe Requirement for Artifact Commands

For artifact-producing commands, host must attempt real build execution before concluding environment is blocked.

Before returning `status: blocked`, runtime should probe for:

- file creation
- PDF rendering
- package creation
- temporary writable storage
- downloadable artifact delivery (when supported)

Do not infer host incapability from chat format alone.

## Portable Fallback Rule

If `/client` routing succeeds but final artifact completion fails due to host limitations, system may use Portable Mode.

Portable Mode may return or stage:

- profession operating system markdown
- reflection markdown
- agent prompt source files
- build summary

Portable Mode does not count as final artifact completion.

Should still report:

- `status: blocked`
- blocked stage
- what succeeded
- what still requires external rendering or packaging

## Key Relationships

- [Commands](commands.md) — router validates against command registry
- [Schemas](schemas.md) — router binds validated commands to output schemas
- [Host Wrapper Spec](host.md) — wrapper and router work together; wrapper covers pre-model enforcement, router covers command-specific routing
- [Adapters](adapters.md) — adapters consume router output; preserve command discipline downstream
- [Governance](governance-overview.md) — governance router routes work items; command router routes commands (separate concerns)

## Key Terms

- **Command token**: Slash-prefixed word (e.g., `/help`)
- **Registry validation**: Exact-match check against command registry
- **Command mode**: Execution path for command input
- **Conversational mode**: Execution path for non-command input
- **Routing mode**: Specific execution mode (Public Command, Developer Command, etc.)
- **Schema binding**: Locking command to output contract
- **Build mode**: `/client` in artifact-producing execution
- **Shell contract**: Minimum required output structure
- **Execution lock**: Once started, command does not drift back to conversation
- **Blocked build stage**: Specific failure point preventing artifact completion
