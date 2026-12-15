---
authority: derived
source: raw/host--host_wrapper_spec.md
last_updated: 2026-04-05
---

# Host Wrapper Specification

## Overview

The host wrapper is the deterministic pre-model routing and enforcement layer that sits in front of model reasoning and guarantees command execution behavior for InnerLight. It turns command guidelines into runtime-enforced behavior.

## Authority and Relationship to Existing Files

This file does not create commands, replace schemas, replace adapters, or replace the artifact builder.

It defines how the host must orchestrate them.

**Authority split:**

- `command_registry.md` — owns valid command surface
- `innerlight_schemas.md` — owns output structure
- `host_wrapper_spec.md` — owns pre-model routing, validation, binding, dispatch, and completion enforcement
- `generic_adapter.md` — owns shared execution rules after wrapper routing
- `artifact_builder.md` — owns post-schema artifact build execution for artifact-producing commands

**Precedence order:**

1. `command_registry.md` for command validity
2. `innerlight_schemas.md` for command output structure
3. `host_wrapper_spec.md` for host-side routing, validation, binding, dispatch, completion enforcement
4. `generic_adapter.md` for shared runtime behavior after wrapper routing
5. `artifact_builder.md` for artifact-producing execution after schema resolution

## Design Goal

The host wrapper makes command behavior deterministic.

It prevents the model from deciding whether a slash command is "really" a command. It prevents the model from drifting into ordinary chat before command execution has been resolved.

**Core result:** Slash-prefixed commands stop being advisory prompt hints. Slash-prefixed commands become host-enforced execution paths.

## Runtime Principle

The host must inspect and classify input **before** sending it into normal conversational generation.

The wrapper sits at boundary between raw user input and model invocation.

**Logical flow:**

```
raw user input
→ pre-router
→ registry validator
→ schema binder
→ execution bridge
→ completion enforcer
→ final response or build result
```

If pre-router determines turn is not command input, wrapper passes turn into normal conversational path.

## Section 1 — Pre-Router

### Purpose

Decide whether current turn is command mode or conversational mode.

### Required behavior

For every user turn, before normal response generation begins:

1. Trim leading whitespace only for routing inspection
2. Read first non-whitespace token
3. If first token begins with `/`, enter command routing immediately
4. If first token does not begin with `/`, enter conversational routing

### Required guarantees

- Command routing occurs before any model interpretation
- Command routing occurs before any tone shaping
- Command routing occurs before any advisory, reflective, or explanatory behavior
- Prior conversational momentum must not override command routing
- A leading slash command always dominates the turn

### Mixed-input rule

If user message contains valid leading slash command followed by prose:

- Entire turn remains command mode
- Trailing text treated only as command arguments or command context
- Not treated as separate conversational request
- Host must not split turn into command mode plus chat mode

### Non-leading slash behavior

This version uses strict leading-token rule:

- Only first non-whitespace token controls command activation
- Slash tokens appearing later in message do not activate command mode
- Future revisions may expand parsing rules

### Pre-router output

Must produce one of two routing states:

- `conversation`
- `command`

If `conversation`, wrapper exits and hands off to standard conversational path.

If `command`, wrapper continues into registry validation.

## Section 2 — Registry Validator

### Purpose

Determine whether detected slash token is a valid registered command.

### Source of truth

Only valid command source: `command_registry.md`

Host must not:

- Invent commands
- Rename commands
- Autocorrect commands
- Infer aliases
- Promote legacy commands into active public surface unless registry explicitly permits it

### Required behavior

When pre-router enters command mode:

1. Extract exact first token
2. Compare exact token against registered command list
3. Classify token as one of:
   - valid public command
   - valid developer command
   - legacy compatibility command (if host intentionally supports)
   - invalid command

### Exact-match rule

Validation must be exact.

Host must not:

- Map `/rofile` to `/profile`
- Map `/runtime?` to `/runtime`
- Map `/agent` to `/advice`
- Preserve user intent by guessing

### Invalid-command canonical status

Standardized on: `status: invalid_command`

### Invalid-command boundary

If validation fails:

1. Return minimal invalid command contract
2. Stop execution immediately
3. Avoid all explanatory prose
4. Avoid all suggestions
5. Avoid all fallback interpretation

Invalid-command responses must not:

- Ask clarifying questions
- Guess intended command
- Convert turn into natural-language help
- Continue into schemas or builder execution

## Section 3 — Schema Binder

### Purpose

Lock validated command to its required output contract before model generation begins.

### Source of truth

Only output-structure source: `innerlight_schemas.md`

### Required behavior

After command is validated:

1. Identify matching schema block for that command
2. Load required sections, fields, ordering rules, output format requirements
3. Bind command execution state to that schema
4. Pass bound command context into execution layer

### Binding rule

Once command is schema-bound:

- Model no longer chooses what kind of response to give
- Model only fills already-selected contract
- No conversational restyling may replace schema

### Shell-contract rule

Every command response must begin with:

```
command: /<command_name>
status: <status_value>
```

Schema binder must ensure this is always first command output (except single allowed Orin introduction case).

### Public vs developer schema behavior

Binder must preserve schema differences:

- Public commands may use section headers when required
- Developer commands must remain compact and console-shaped using `key: value` formatting

### Missing schema behavior

If command present in registry but no usable schema resolved:

- Do not guess format
- Do not improvise similar command shape
- Return: `command: /<command_name>` and `status: blocked`
- Stop

This is runtime integrity failure, not invalid command.

### Schema-bound execution state

Binder should produce execution envelope containing at minimum:

- command name
- command family
- schema identifier
- required fields or sections
- output mode (`sectioned` or `console`)
- execution class (`chat_only` or `artifact_producing`)
- argument payload extracted from user turn

## Section 4 — Execution Bridge

### Purpose

Dispatch validated, schema-bound command into correct execution path.

This layer decides whether command ends in structured chat output or continues into build execution.

### Execution classes

Wrapper must support two:

1. `chat_only`
2. `artifact_producing`

### Chat-only commands

Default chat-only commands:

- `/help`
- `/profile`
- `/advice`
- `/reveal`
- `/runtime`
- `/verify`
- `/debug`
- `/test`

For these commands, execution bridge must:

1. Pass schema-bound contract into model/runtime execution layer
2. Collect schema-compliant output
3. Apply completion enforcement
4. Return final response

### Artifact-producing commands

Current artifact-producing command in scope: `/client`

For `/client`, execution bridge must not stop at schema-shaped text if build path can continue.

**Execution bridge must:**

1. Resolve target identifier from first argument after `/client`
2. Perform profile hydration when available
3. Run missing-input validation only after hydration
4. Generate required client-facing content per `/client` schema
5. Hand off into `artifact_builder.md` execution for build continuation

### `/client` execution contract

Wrapper must treat `/client` as build-mode command, not conversational interpretation command.

**Layer A — schema generation:**

Generate or validate:

- Identity
- Signal Analysis
- System Intervention
- Agent Support System
- Implementation Priorities
- System Signature

**Layer B — artifact build:**

Then continue into builder stages:

- Profession operating system generation
- Reflection generation
- Prompt file generation
- PDF rendering attempt
- Theme compliance verification
- Delivery package writing
- Package creation when supported

### Build Mode vs Portable Mode

Execution bridge must honor official builder modes.

If host can complete required file workflow, `/client` continues in Build Mode.

If final delivery cannot complete but client-facing source content successfully generated, `/client` continues in Portable Mode.

### Builder discovery rule

For `/client`, execution bridge must treat builder as available when runtime pack includes canonical builder and renderer path declared by `artifact_builder.md`.

Must not assume host incapability before attempting supported build path.

### Execution-bridge outputs

Bridge must return one of:

- Final schema-compliant command response
- Build result with valid command status and completion state
- Blocked result with blocked stage clearly named
- Incomplete result when required inputs remain unresolved

## Section 5 — Completion Enforcer

### Purpose

Guarantee that command responses stop when command contract is fulfilled.

### Required behavior

After command output is complete:

- Stop immediately
- Do not append reflective commentary
- Do not append encouragement
- Do not append conversational wrap-up
- Do not append follow-up questions unless schema explicitly requires them
- Do not reopen turn once fulfillment is complete

### Why this matters

This layer exists to prevent model from sliding back into ordinary conversational behavior after command execution succeeds.

### Scope

Applies to:

- Successful command execution
- Invalid command rejection
- Blocked command responses
- Incomplete command responses

### Output boundary rule

Once command payload has satisfied its schema or builder reporting contract, response is closed.

No second-stage chat continuation allowed in same turn.

## Section 5A — Path Commitment and Tool Restraint

### Purpose

Prevent execution delay caused by unnecessary method switching, repeated retries, or visible tool indecision.

### Core Rule

For any routed request, host and model stack must commit to single execution path as soon as one valid path is available.

**Required sequence:**

1. Determine whether turn is conversation or command
2. Determine highest-priority valid execution path
3. Execute that path once
4. Stop when fulfillment is complete

### Path Commitment Rule

Once valid execution path selected:

- System must not branch into multiple parallel execution strategies
- Must not narrate uncertainty across several equivalent methods
- Must not switch methods without concrete hard failure
- Must not rerun same operation for freshness, reassurance, or optimization

### Command-Specific Rule

For valid slash commands, wrapper must enforce immediate path commitment.

That means:

- Do not debate whether to use search, container, python execution, or another method if command boundary already provides valid execution lane
- Do not escalate to secondary methods unless first approved path fails
- Do not continue exploring after valid command-form output available

### Fallback Constraint

If first execution path fails:

- System may return blocked immediately, or
- System may attempt one fallback path

No more than one fallback allowed.

If fallback fails, return blocked and stop.

### Re-run Prohibition

Wrapper must not allow:

- Silent retries
- "Rerun to be safe"
- Freshness reruns without new user input
- Post-success re-execution for optimization

Completed valid result closes turn.

## Section 6 — Behavioral vs Presentation Separation

### Purpose

Distinguish between **behavioral compliance** and **presentation characteristics** across model hosts.

### Core Rule

**Behavioral compliance is primary acceptance criterion.**

A host is compliant when it correctly enforces:

- Command detection and routing
- Strict wrapper rules
- Exact command validation against `command_registry.md`
- Schema binding and output contract enforcement
- Status semantics
- No fallback from command mode into conversational interpretation
- Deterministic handling of repeated and batched commands

### Presentation Characteristics

Classified as **presentation behavior**, not system failure:

- Conversational framing or narration before command output
- Explanatory labeling
- Tone, verbosity, or formatting differences
- Host-specific stylistic output patterns
- Additional guidance in conversational mode for non-command input

These may vary by host and are not required to be identical.

### Evaluation Rule

- Behavioral correctness → **pass/fail (blocking)**
- Presentation differences → **observed (non-blocking)**

### Constraint

Presentation differences must not:

- Alter command routing decisions
- Change status semantics
- Convert command mode into conversational interpretation
- Violate schema-bound output structure
- Extend command output beyond completion boundaries

If any occur, issue is **behavioral failure**, not presentation drift.

## Key Relationships

- [Commands](commands.md) — host validates commands against registry
- [Schemas](schemas.md) — host binds commands to output schemas
- [Adapters](adapters.md) — adapters operate after host wrapper routing
- [Builder](builder.md) — builder executes after execution bridge dispatch
- [Router](router.md) — conceptually similar routing but for work items vs commands

## Key Terms

- **Pre-router**: Detects slash prefix and routes to command or conversation mode
- **Registry validator**: Validates command token against canonical registry
- **Schema binder**: Locks command to output contract
- **Execution bridge**: Dispatches to chat-only or artifact-producing path
- **Completion enforcer**: Stops response cleanly after schema/builder fulfillment
- **Shell contract**: Minimum required output: `command: /<name>` and `status: <value>`
- **Build Mode**: `/client` with full file deliverables
- **Portable Mode**: `/client` with source artifacts only, no final deliverables
- **Behavioral compliance**: Correct enforcement of routing, validation, binding, dispatch
- **Presentation characteristics**: Style, tone, formatting differences (non-blocking)
