# Host Wrapper Specification — InnerLight

Status: Proposed runtime enforcement layer
Owner: InnerLight OS
Purpose: Define the deterministic host-side wrapper that sits in front of model reasoning and enforces command execution behavior for the InnerLight runtime.

---

## Why This File Exists

The current InnerLight runtime pack already defines:

- canonical command authority in `command_registry.md`
- shared routing and execution rules in `generic_adapter.md`
- command output contracts in `innerlight_schemas.md`
- artifact build execution for `/client` in `artifact_builder.md`

Those files define the correct behavior, but they do not by themselves guarantee host-level enforcement.

This file closes that gap.

It defines the deterministic control layer that must run **before** normal conversational model reasoning.

---

## Authority and Relationship to Existing Files

This file does not create commands.
It does not replace schemas.
It does not replace adapters.
It does not replace the artifact builder.

This file defines how the host must orchestrate them.

Authority split:

- `command_registry.md` owns the valid command surface
- `innerlight_schemas.md` owns output structure
- `host_wrapper_spec.md` owns pre-model routing, validation, binding, dispatch, and completion enforcement
- `generic_adapter.md` owns shared execution rules after wrapper routing
- `artifact_builder.md` owns post-schema artifact build execution for artifact-producing commands

If these files conflict, resolve precedence in this order:

1. `command_registry.md` for command validity
2. `innerlight_schemas.md` for command output structure
3. `host_wrapper_spec.md` for host-side routing, validation, binding, dispatch, and completion enforcement
4. `generic_adapter.md` for shared runtime behavior after wrapper routing
5. `artifact_builder.md` for artifact-producing execution after schema resolution

Interpretation note:

- this wrapper does not override the registry, schemas, or builder
- it enforces them at runtime

---

## Design Goal

The host wrapper exists to make command behavior deterministic.

It prevents the model from deciding whether a slash command is “really” a command.
It also prevents the model from drifting into ordinary chat before command execution has been resolved.

Core result:

- slash-prefixed commands stop being advisory prompt hints
- slash-prefixed commands become host-enforced execution paths

---

## Runtime Principle

The host must inspect and classify input **before** sending it into normal conversational generation.

The wrapper therefore sits at the boundary between raw user input and model invocation.

Logical flow:

```text
raw user input
→ pre-router
→ registry validator
→ schema binder
→ execution bridge
→ completion enforcer
→ final response or build result
```

If the pre-router determines that the turn is not command input, the wrapper passes the turn into the normal conversational path.

---

## Section 1 — Pre-Router

### Purpose

The pre-router decides whether the current turn is command mode or conversational mode.

### Required behavior

For every user turn, before normal response generation begins:

1. trim leading whitespace only for routing inspection
2. read the first non-whitespace token
3. if the first token begins with `/`, enter command routing immediately
4. if the first token does not begin with `/`, enter conversational routing

### Required guarantees

- command routing occurs before any model interpretation
- command routing occurs before any tone shaping
- command routing occurs before any advisory, reflective, or explanatory behavior
- prior conversational momentum must not override command routing
- a leading slash command always dominates the turn

### Mixed-input rule

If a user message contains a valid leading slash command followed by prose, the entire turn remains command mode.

In that case:

- the trailing text is treated only as command arguments or command context
- it is not treated as a separate conversational request
- the host must not split the turn into command mode plus chat mode

### Non-leading slash behavior

This wrapper version uses a strict leading-token rule.

That means:

- only the first non-whitespace token controls command activation
- slash tokens appearing later in the message do not activate command mode in this spec version
- future revisions may expand parsing rules, but this version keeps command routing simple and deterministic

### Pre-router output

The pre-router must produce one of two routing states:

- `conversation`
- `command`

If `conversation`, the wrapper exits and hands off to the standard conversational path.

If `command`, the wrapper must continue into registry validation.

---

## Section 2 — Registry Validator

### Purpose

The registry validator determines whether the detected slash token is a valid registered command.

### Source of truth

The only valid command source is `command_registry.md`.

The host must not:

- invent commands
- rename commands
- autocorrect commands
- infer aliases
- promote legacy commands into the active public surface unless the registry explicitly permits it

### Required behavior

When the pre-router enters command mode:

1. extract the exact first token
2. compare the exact token against the registered command list
3. classify the token as one of:
   - valid public command
   - valid developer command
   - legacy compatibility command, if the host intentionally supports legacy routing
   - invalid command

### Exact-match rule

Validation must be exact.

The host must not:

- map `/rofile` to `/profile`
- map `/runtime?` to `/runtime` unless punctuation trimming is intentionally declared as a separate preprocessing rule
- map `/agent` to `/advice` or any nearest known command
- preserve user intent by guessing

### Invalid-command canonical status

This spec standardizes invalid command handling on:

```text
command: /<submitted_command>
status: invalid_command
```

This file intentionally chooses `invalid_command` as the canonical invalid status because it is already defined in the shared adapter rules.

### Invalid-command boundary

If validation fails, the wrapper must:

1. return the minimal invalid command contract
2. stop execution immediately
3. avoid all explanatory prose
4. avoid all suggestions
5. avoid all fallback interpretation

Invalid-command responses must not:

- ask clarifying questions
- guess the intended command
- convert the turn into natural-language help
- continue into schemas or builder execution

### Legacy command note

Legacy commands remain registry-known but are migration-only.

Default wrapper policy:

- do not expose legacy commands in public help
- do not silently upgrade legacy commands into public commands
- if legacy mode is disabled in the host, treat legacy command invocation as invalid unless a separate migration policy explicitly handles it

---

## Section 3 — Schema Binder

### Purpose

The schema binder locks a validated command to its required output contract before model generation begins.

### Source of truth

The only output-structure source is `innerlight_schemas.md`.

### Required behavior

After a command is validated:

1. identify the matching schema block for that command
2. load the required sections, fields, ordering rules, and output format requirements
3. bind the command execution state to that schema
4. pass the bound command context into the execution layer

### Binding rule

Once a command is schema-bound:

- the model no longer chooses what kind of response to give
- the model only fills the already-selected contract
- no conversational restyling may replace the schema

### Shell-contract rule

Every command response must begin with:

```text
command: /<command_name>
status: <status_value>
```

The schema binder must ensure that this shell contract is always the first command output, except for the single allowed Orin introduction case already defined in the shared adapter rules for first `/help` or `/reveal`.

### Public vs developer schema behavior

The binder must preserve schema differences:

- public commands may use section headers when required
- developer commands must remain compact and console-shaped using `key: value` formatting

### Missing schema behavior

If a command is present in the registry but no usable schema can be resolved:

- do not guess the format
- do not improvise a similar command shape
- return:

```text
command: /<command_name>
status: blocked
```

And stop.

This is a runtime integrity failure, not an invalid command.

### Schema-bound execution state

The binder should produce an execution envelope containing at minimum:

- command name
- command family
- schema identifier
- required fields or sections
- output mode (`sectioned` or `console`)
- execution class (`chat_only` or `artifact_producing`)
- argument payload extracted from the user turn

---

## Section 4 — Execution Bridge

### Purpose

The execution bridge dispatches a validated, schema-bound command into the correct execution path.

This is the layer that decides whether the command ends in structured chat output or continues into build execution.

### Execution classes

The wrapper must support two execution classes:

1. `chat_only`
2. `artifact_producing`

### Chat-only commands

Default chat-only commands include:

- `/help`
- `/profile`
- `/advice`
- `/reveal`
- `/runtime`
- `/verify`
- `/debug`
- `/test`

For these commands, the execution bridge must:

1. pass the schema-bound contract into the model/runtime execution layer
2. collect the schema-compliant output
3. apply completion enforcement
4. return the final response

### Artifact-producing commands

Current artifact-producing command in scope:

- `/client`

For `/client`, the execution bridge must not stop at schema-shaped text if the build path can continue.

The execution bridge must:

1. resolve the target identifier from the first argument after `/client`
2. perform profile hydration when available
3. run missing-input validation only after hydration
4. generate the required client-facing content according to the `/client` schema
5. hand off into `artifact_builder.md` execution for build continuation

### `/client` execution contract

The wrapper must treat `/client` as a build-mode command, not a conversational interpretation command.

That means the bridge must support two layers:

#### Layer A — schema generation

Generate or validate:

- Identity
- Signal Analysis
- System Intervention
- Agent Support System
- Implementation Priorities
- System Signature

#### Layer B — artifact build

Then continue into builder stages defined by `artifact_builder.md`, including:

- profession operating system generation
- reflection generation
- prompt file generation
- PDF rendering attempt
- theme compliance verification
- delivery package writing
- package creation when supported

### Build Mode vs Portable Mode

The execution bridge must honor official builder modes.

If the host can complete the required file workflow, `/client` continues in Build Mode.

If final delivery cannot complete but client-facing source content was successfully generated, `/client` continues in Portable Mode and reports the blocked stage without falsely claiming full completion.

### Builder discovery rule

For `/client`, the execution bridge must treat the builder as available when the runtime pack includes the canonical builder and renderer path declared by `artifact_builder.md`.

It must not assume host incapability before attempting the supported build path.

### Execution-bridge outputs

The bridge must return one of:

- final schema-compliant command response
- build result with valid command status and completion state
- blocked result with blocked stage clearly named
- incomplete result when required inputs remain unresolved

---

## Section 5 — Completion Enforcer

### Purpose

The completion enforcer guarantees that command responses stop when the command contract is fulfilled.

### Required behavior

After command output is complete:

- stop immediately
- do not append reflective commentary
- do not append encouragement
- do not append conversational wrap-up
- do not append follow-up questions unless the schema explicitly requires them
- do not reopen the turn once fulfillment is complete

### Why this matters

This layer exists to prevent the model from sliding back into ordinary conversational behavior after command execution succeeds.

### Scope

The completion enforcer applies to:

- successful command execution
- invalid command rejection
- blocked command responses
- incomplete command responses

### Output boundary rule

Once a command payload has satisfied its schema or builder reporting contract, the response is closed.

No second-stage chat continuation is allowed in the same turn.

---

---

## Section 5A — Path Commitment and Tool Restraint

### Purpose

Prevent execution delay caused by unnecessary method switching, repeated retries, or visible tool indecision.

### Core Rule

For any routed request, the host and model stack must commit to a single execution path as soon as one valid path is available.

Required sequence:

1. determine whether the turn is conversation or command
2. determine the highest-priority valid execution path
3. execute that path once
4. stop when fulfillment is complete

### Path Commitment Rule

Once a valid execution path has been selected, the system must not:

- branch into multiple parallel execution strategies
- narrate uncertainty across several equivalent methods
- switch methods without a concrete hard failure
- rerun the same operation for freshness, reassurance, or optimization

### Command-Specific Rule

For valid slash commands, the wrapper must enforce immediate path commitment.

That means:

- do not debate whether to use search, container execution, python execution, or another method if the command boundary already provides a valid execution lane
- do not escalate to secondary methods unless the first approved execution path fails
- do not continue exploring after a valid command-form output is available

### Fallback Constraint

If the first execution path fails:

- the system may return blocked immediately, or
- the system may attempt one fallback path

No more than one fallback path is allowed per request.

If the fallback path fails, return blocked and stop.

### Re-run Prohibition

The wrapper must not allow:

- silent retries
- “rerun to be safe”
- freshness reruns without new user input
- post-success re-execution for optimization

A completed valid result closes the turn.

### User-Wait Constraint

The wrapper should prefer decisiveness over open-ended optimization.

If multiple possible methods exist, choose the highest-priority valid method and continue.

The host should not spend user-visible time debating methods once execution viability is already established.

### Failure Classification

When delay or execution friction is caused by inability to commit to one execution path, classify the issue as:

- friction_type: execution
- friction_signal: path_commitment_failure

Ownership defaults to the execution lane authority unless a narrower owner has already been defined.

---

## Section 6 — Behavioral vs Presentation Separation

### Purpose

The host wrapper must distinguish between **behavioral compliance** and **presentation characteristics** across model hosts.

This prevents conflating system failures with host-native stylistic behavior.

### Core Rule

**Behavioral compliance is the primary acceptance criterion.**

A host is considered compliant when it correctly enforces:

- command detection and routing
- strict wrapper rules (`/command`, `run /command` only)
- exact command validation against `command_registry.md`
- schema binding and output contract enforcement
- status semantics (`executed`, `incomplete`, `blocked`, `invalid_command`)
- no fallback from command mode into conversational interpretation
- deterministic handling of repeated and batched commands

### Presentation Characteristics

The following are classified as **presentation behavior**, not system failure:

- conversational framing or narration before command output
- explanatory labeling (e.g. “valid command”)
- tone, verbosity, or formatting differences
- host-specific stylistic output patterns
- additional guidance in conversational mode for non-command input

These may vary by host and are not required to be identical across environments.

### Evaluation Rule

- behavioral correctness → **pass/fail (blocking)**
- presentation differences → **observed (non-blocking)**

### Constraint

Presentation differences must not:

- alter command routing decisions
- change status semantics
- convert command mode into conversational interpretation
- violate schema-bound output structure
- extend command output beyond completion boundaries

If any of the above occur, the issue is classified as **behavioral failure**, not presentation drift.

### Implication

The host wrapper enforces execution integrity at the behavioral layer.

Model hosts may retain native presentation characteristics as long as the behavioral contract remains intact.

---

## Section 6A — Non-Realizable Inadmissible State Invariant

### Purpose

Ensure that inputs which fail command validation (Gate 2 — registry validation) or schema binding (Gate 3 — schema binder) produce zero observable change in any pre-execution surface.

### Definition

An **inadmissible input** is any input that fails Gate 2 (registry validation) or Gate 3 (schema binding).

A **non-realizable inadmissible state** means: it is structurally impossible for an inadmissible input to produce observable effects on routing decisions, signal classification, memory tiers (T1–T4), or diagnostics outputs.

### Scope — five protected surfaces

The invariant covers exactly five observable surfaces:

1. **Routing decisions** — `route_log`, `last_route_state` must contain no entry attributable to the inadmissible input.
2. **Signal classification** — no signal pipeline invocation, no `prior_signal` mutation.
3. **Memory tiers** — no T1–T4 event written for the inadmissible input.
4. **Diagnostics outputs** — `last_event_state` and `runtime_health_state` must reflect the most recent **admissible** command, not the rejected input.
5. **Internal optimization** — no health-state degradation, no routing weight adjustment.

### Enforcement mechanism — STATE WRITE BOUNDARY

The conceptual boundary between Gate 3 (schema binding) and Gate 4 (execution dispatch) is the **STATE WRITE BOUNDARY**.

All state-mutating operations (`_record_event()`, `_finalize_route_state()`, signal pipeline invocation, memory writes) occur only **after** the input has been confirmed admissible — i.e. after passing both Gate 2 and Gate 3.

In the `route()` method, event recording (`router.input_received`, `router.command_detected`, `router.command_completed`) is **deferred** for command paths until after `_route_command()` returns. If the result is inadmissible, no events are recorded.

### Structurally isolated rejection counter

A single counter — `_inadmissible_rejection_count` — tracks the number of inadmissible rejections. This counter:

- is incremented on every inadmissible rejection (Gate 2 or Gate 3 failure)
- is observable via `/debug` only
- is never fed into routing decisions, signal classification, memory tiers, or runtime health state
- exists for operational monitoring, not for system behavior

### Boundary with admissible-but-unexecutable state

A command that passes Gate 2 and Gate 3 but fails at Gate 4 (execution dispatch) with `status: incomplete` is **admissible but unexecutable**. Such commands:

- remain observable in routing state, diagnostics, and event logs
- are NOT treated as inadmissible under this invariant
- represent a legitimate execution outcome, not a validation failure

### Observable guarantees

When an inadmissible input is processed:

1. `route_log` has no new entry for the rejected input
2. `last_event_state` is unchanged
3. `last_route_state` is unchanged
4. `runtime_health_state` is unchanged
5. No signal pipeline invocation occurs
6. No memory tier (T1–T4) event is written
7. No `_finalize_route_state()` call is made
8. No `_record_event()` call is made (except the isolated rejection counter)
9. The only mutation is `_inadmissible_rejection_count += 1`

### Relationship to execution-boundary enforcement (Section 6B)

Section 6A is **prevention by design** — inadmissible inputs cannot reach state-mutating code paths.

Section 6B is **proof at execution** — an independent predicate that re-verifies admissibility at the commitment boundary before model/builder invocation.

These are complementary. Neither is sufficient alone.

### Diagnostic observation

The `/debug` command may expose `_inadmissible_rejection_count` as an operational metric. This exposure is observability, not influence — the counter must never feed back into any routing, classification, or health computation.

---

## Section 6B — Execution-Boundary Proof Condition

### Purpose

Define the relationship between inadmissibility as a structural constraint (Section 6A) and inadmissibility enforcement at the execution boundary.

### Principle

Structural constraints (Section 6A) reduce the influence surface of inadmissible inputs but do not replace execution-boundary enforcement. Execution cannot begin unless admissibility checks pass at the point of commitment.

### Definition — Commitment Predicate

The **commitment predicate** is a function that evaluates immediately before model or builder invocation. It verifies three independent conditions:

1. **Registry re-check** — The command name still classifies as valid against the canonical registry. Protects against registry mutation between classification and commitment.
2. **Schema binding** — The command context carries a non-None schema. Protects against schema resolution failure or schema invalidation after binding.
3. **Context integrity** — The command name matches the command token. Protects against context mutation between parsing and commitment.

All three conditions must hold. If any fails, execution is blocked with a specific `commitment_predicate_failed_*` reason.

### Failure reporting

When the commitment predicate fails, the blocked result includes the specific failing condition:

- `commitment_predicate_failed_registry_invalid` — registry re-check failed
- `commitment_predicate_failed_schema_unbound` — schema binding condition failed
- `commitment_predicate_failed_context_mismatch` — context integrity condition failed

### Placement

The commitment predicate runs after all pre-execution gates (permission gate, skill tool gate, continuation admissibility gate) and before the approved state snapshot capture. It is the final check before execution begins.

### Relationship to Section 6A

Section 6A prevents inadmissible inputs from reaching state-mutating code by design.

Section 6B independently verifies that the input about to be executed is still admissible at the moment of commitment.

Together they form a defense-in-depth: Section 6A ensures the fast path never leaks inadmissible influence; Section 6B ensures the execution path cannot proceed without proof of admissibility.

---

## Section 7 — Blocking and Safety Rules

### Purpose

These rules prevent fabricated execution.

### Required blocking conditions

Return `status: blocked` when any of the following is true:

- the command is valid but required schema resolution failed
- the command is valid but the host cannot safely execute the required path
- builder continuation is required but concrete build execution failed
- the host is missing a required runtime component after command validation
- policy or runtime boundaries prevent safe execution

### Blocking rule

When blocked:

- do not guess
- do not simulate success
- do not silently downgrade to conversation
- do not claim artifact completion when artifacts do not exist

### `/client` blocking specifics

For `/client`, a blocked response must distinguish between:

- missing inputs
- renderer absence
- renderer execution failure
- PDF theme compliance failure
- package creation failure
- delivery-stage limitations

The wrapper should preserve the blocked stage in the returned command report.

---

## Section 8 — Input Normalization Rules

### Minimal normalization policy

The wrapper should minimize preprocessing to preserve deterministic behavior.

Allowed by default:

- trim leading whitespace for first-token inspection
- preserve the original submitted command token for invalid-command reporting

Not allowed by default:

- silent spelling correction
- fuzzy command matching
- punctuation stripping that changes command meaning
- command alias substitution

### Optional host declaration

If a host chooses to normalize benign trailing whitespace or line-break artifacts, that normalization must be explicitly declared in the host implementation and must not change the command token itself.

---

## Section 9 — Argument Handling Rules

### Purpose

The wrapper must separate command token extraction from command argument payload.

### Required behavior

Once the first token is validated as a command:

- preserve the remainder of the turn as raw argument/context payload
- do not reinterpret that payload as a second user turn
- pass it into the command execution layer exactly once

### `/client` argument rule

For `/client`, the first argument after the command token is the target client identifier.

The wrapper must:

- treat that identifier as the build subject
- not treat it as the current speaker unless explicitly stated elsewhere
- preserve the remaining text as supplementary build context only

---

## Section 10— Orin Exception Handling

### Purpose

The wrapper must preserve the existing one-time Orin exception without allowing it to erode command discipline.

### Rule

If the active runtime context includes Orin, the wrapper may allow the single, already-approved first `/help` or `/reveal` introduction before the shell contract.

Beyond that exception:

- no prose may precede the command shell contract
- no narrative identity layer may override command structure
- Orin may not become a justification for conversational bleed in command mode

---

## Section 11 Observability and Logging

### Purpose

The host wrapper should expose enough structural observability for debugging without exposing hidden reasoning.

### Recommended internal log fields

The host may log internally:

- raw_input_received
- first_token
- routing_mode
- command_validation_result
- schema_binding_result
- execution_class
- builder_invoked
- blocked_stage
- final_status

### Response constraint

These internal fields do not automatically appear in user-visible output.

Only schema-approved diagnostic commands such as `/runtime` and `/debug` may surface bounded visibility.

### Runtime diagnostics semantics

For runtime diagnostics, the host should keep event visibility separate from runtime health.

Recommended distinction:

- `last_command` and `last_status` reflect the most recent **admissible** command (per Section 6A, inadmissible inputs produce zero change in diagnostics outputs)
- readiness and capability fields reflect durable runtime health and latest known successful capability state
- invalid slash commands must remain visible for debugging but must not degrade runtime health fields solely because the last event was invalid

This preserves strict command observability without making typo events appear as runtime failure.

### Runtime status surfaces (WQ-078)

The `/runtime` and `/debug` commands expose the following operator-facing fields introduced by WQ-078:

| Field | Allowed Values | Purpose |
|-------|---------------|---------|
| `agent_topology` | `none`, `declared`, `active` | Whether process agents are absent, defined but inactive, or actively executing. Replaces `multi_agent_execution`. |
| `orchestration_mode` | `single-router`, `multi-agent-handoff` | Whether routing is single-router (current) or multi-agent. When `single-router`, `agent_topology` must not be `active`. |
| `integrity_mode` | `permissive`, `strict`, `enforced` | Current integrity enforcement level. `permissive` flags mismatches; `strict` and `enforced` block on mismatch. |
| `persistent_facts_count` | integer >= 0 | Number of active persistent facts in Tier 4 storage. |
| `persistence_state` | `active`, `empty`, `unavailable` | Whether persistence has facts (`active`), is writable but empty (`empty`), or path is missing/unwritable (`unavailable`). |

**Warnings list**: `/runtime` may include a `warnings:` block when runtime softness is detected. Current warning conditions:

- `provider_capability_gate: not_yet_evaluated during execution-ready state` — the provider gate has not been evaluated despite `execution_readiness: complete`.
- `persistent_facts: zero` — persistent facts count is zero; operator should verify whether this is intentional.

Warnings are informational. They do not block execution or downgrade readiness.

---

## Section 12 — Command Lifecycle

The host wrapper command lifecycle is:

1. receive raw user input
2. inspect first non-whitespace token
3. classify as conversation or command
4. if command, validate exact token against registry
5. if invalid, return minimal invalid command contract and stop
6. if valid, bind to schema
7. classify execution path as chat-only or artifact-producing
8. execute command
9. if artifact-producing, continue into builder when required
10. apply completion enforcement
11. return final response and stop

---

## Section 13 — Reference Pseudocode

```text
function handle_turn(raw_input):
    first_token = read_first_non_whitespace_token(raw_input)

    if not first_token.starts_with("/"):
        return route_to_conversation(raw_input)

    command_token = first_token
    validation = validate_exact_command(command_token, command_registry)

    if validation == invalid:
        return {
            command: command_token,
            status: invalid_command
        }

    schema = bind_schema(command_token, innerlight_schemas)

    if schema == missing_or_unusable:
        return {
            command: command_token,
            status: blocked
        }

    payload = extract_remaining_turn_payload(raw_input)
    execution_class = classify_execution(schema)

    if execution_class == chat_only:
        response = execute_schema_bound_command(command_token, schema, payload)
        return enforce_completion_boundary(response)

    if execution_class == artifact_producing:
        response = execute_schema_bound_command(command_token, schema, payload)
        build_result = continue_into_artifact_builder(response, artifact_builder)
        return enforce_completion_boundary(build_result)
```

---

## Section 14 — Canonical Invalid-Command Unification

### Alignment status

The current runtime pack is aligned on one canonical invalid-command status across the wrapper, shared adapter, builder, and router implementation.

### Canonical status

- `status: invalid_command`

### Result

This keeps:

- validator output
- adapter expectations
- builder reporting
- test-suite assertions

on one canonical boundary state.

---

## Section 15 — What This Wrapper Solves

This wrapper is specifically designed to eliminate the recurring failures observed in QA:

- slash commands treated as ordinary chat
- mixed-mode degradation after conversational turns
- command schemas not engaging deterministically
- invalid commands receiving helpful interpretation instead of hard rejection
- command outputs trailing into conversational wrap-up
- `/client` stopping at narrative output instead of continuing into build execution

---

## Section 16 — Non-Goals

This file does not:

- define new commands
- define the content of command schemas
- replace the shared adapter
- replace the artifact builder
- expose hidden reasoning
- decide model personality for conversational turns

Its job is narrower:

- deterministic routing
- exact validation
- schema binding
- execution bridging
- completion enforcement

---

## Section 17 — Implementation Notes

Recommended implementation order:

1. add the host pre-router in front of model invocation
2. load the canonical registry into exact-match validation
3. bind validated commands to schema contracts before generation
4. dispatch `/client` into the artifact builder continuation path
5. enforce hard stop after completion
6. unify invalid-command status across the runtime pack
7. rerun the same QA stress suite

Expected result:

- command stress failures should drop first
- mixed-mode failures should drop second
- only after routing is stable should timing calibration be retuned further

---

## Section 18 - Canonical Summary

The host wrapper is the thin deterministic layer that turns the InnerLight command system from prompt-guided behavior into runtime-enforced behavior.

It must sit in front of ordinary model reasoning.

Its required parts are:

- pre-router
- registry validator
- schema binder
- execution bridge
- completion enforcer

Without this layer, the runtime remains vulnerable to command drift.
With this layer, the command architecture already defined elsewhere in the runpack can actually hold under stress.
