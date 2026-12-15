# InnerLight Command Router

Status: Proposed build target  
Owner: InnerLight OS  
Purpose: Define the host-side routing layer required to enforce command mode before model interpretation.

---

## 1. Why this file exists

The current adapters, schemas, and builder contracts define what should happen **after** command execution begins.

They do not, by themselves, guarantee that slash-prefixed input is intercepted before conversational interpretation.

This file defines the missing control layer.

The router exists to ensure:

- slash-prefixed input is evaluated before normal chat behavior
- registered commands are validated against the canonical registry
- valid commands are dispatched into the correct execution mode
- invalid commands fail explicitly
- command execution does not drift back into conversation mid-run

---

## 2. Router principle

The command router must perform **mode selection before model interpretation**.

That means the runtime must not allow the language model to decide whether `/help`, `/runtime`, or `/client` are commands.

The host must decide that first.

---

## 3. Entry rule

For every user message, the router must inspect the **first non-whitespace token**.

Decision rule:

- if the first token begins with `/`, enter command validation
- otherwise, enter normal conversational routing

Only the first token controls command activation.

A slash appearing later in a sentence does not activate command mode unless host policy intentionally expands support.

---

## 4. Registry authority

The router must validate slash-prefixed input against the canonical command registry only.

Current valid public commands:

- `/profile`
- `/client`
- `/advice`
- `/reveal`
- `/help`

Current valid developer commands:

- `/runtime`
- `/verify`
- `/debug`
- `/test`

Current legacy compatibility commands:

- `/pipeline`
- `/product`
- `/strategy`
- `/agents`
- `/genome`
- `/os`
- `/reflect`

Rules:

- only commands listed in the registry are valid
- adapters may not invent, rename, or remove commands at runtime
- schemas may not introduce commands absent from the registry
- help output must not surface legacy commands publicly

---

## 5. Validation outcomes

After reading the first token, the router must return exactly one of these outcomes:

### A. Valid public command

Dispatch to **Public Command Mode**.

### B. Valid developer command

Dispatch to **Developer Command Mode**.

### C. Valid legacy compatibility command

Dispatch to **Legacy Compatibility Mode** only if host policy allows it.

If legacy compatibility is disabled, return `status: invalid_command` or another explicit host-defined rejection state.

### D. Unrecognized slash token

Return command-form output with:

- `command: /<token>`
- `status: invalid_command`

Then stop.

Invalid slash input must never fall through into conversational interpretation.

---

## 6. No conversational fallback

Once input is classified as command input, the runtime must not reinterpret it as normal conversation.

Disallowed behaviors:

- treating `/help` as a question about help
- treating `/runtime` as a request for explanation instead of execution
- turning `/rofile` into plain chat
- guessing that the user “probably meant” another command unless typo recovery is intentionally implemented as a separate bounded feature
- asking for permission to execute a valid command

Command input either routes successfully or fails explicitly.

---

## 7. Routing modes

The router must support these execution modes:

- Direct Answer Mode
- Public Command Mode
- Developer Command Mode
- Reflective Runtime Mode
- Legacy Compatibility Mode

The router selects the mode.

The model does not choose the mode after the fact.

---

## 8. Dispatch rule

After validation, the router must bind the command to its registered schema path.

Examples:

- `/help` → `/help` schema
- `/runtime` → `/runtime` schema
- `/verify` → `/verify` schema
- `/debug` → `/debug` schema
- `/profile [target]` → `/profile` schema with target hydration behavior
- `/client [target]` → `/client` schema with build-mode behavior

The router does not generate the content body.

It selects the correct execution lane and prevents cross-mode drift.

---

## 9. Shell contract rule

For any routed command, output must begin with the canonical shell contract.

Minimum required fields:

- `command: /<name>`
- `status: <value>`

Additional fields may be required by the command schema.

The only allowed exception is a one-time host-supported introductory bridge explicitly allowed by the adapter, such as the minimal Orin introduction on first `/help` or `/reveal` when that runtime context is present.

Outside that exception, command output must not begin with conversational framing.

---

## 10. Status model

The router and command executor must preserve these top-level status values:

- `executed`
- `blocked`
- `incomplete`
- `invalid_command`

Definitions:

### `executed`

The command completed according to its schema and, when applicable, its build contract.

### `blocked`

The command was recognized, but execution could not complete because a rule, boundary, capability, or build-stage requirement prevented completion.

### `incomplete`

The command was recognized, but required inputs are still unresolved.

### `invalid_command`

The slash token does not match a valid command.

---

## 11. Execution lock

Once a valid command starts, execution must lock.

Rules:

- no mid-execution reinterpretation
- no mode switching during the same command response
- no opportunistic conversion into normal chat
- if a blocking condition appears, halt and return `status: blocked`
- once complete, stop cleanly

This rule exists to prevent command spillover into open-ended conversation.

---

## 12. Completion rule

A completed command response must stop when the command payload is delivered.

The runtime must distinguish:

- command complete
- conversation continues

These are not the same state.

The router and host must preserve that boundary so commands do not auto-extend into advisory chat.

---

## 13. Mixed-mode handling

The system must preserve a real boundary between conversation and commands.

Examples:

### Conversational input

`I’m feeling stuck in my work.`

Expected behavior:

- route to normal conversational flow
- do not enter command mode

### Command input

`/runtime`

Expected behavior:

- route to developer command mode
- return schema-shaped runtime output
- do not blend with advisory language

Stylistic consistency is not enough.

The execution paths must actually differ.

---

## 14. /client special rule

`/client` must always route into **build mode**, not reflective mode.

Rules:

- the first token after `/client` is the target identifier
- treat that identifier as the build subject, not automatically as the current speaker
- resolve any available `/profile`-derived context for that same target before missing-input validation
- hydrate known fields first
- run missing-input validation only on still-unresolved fields
- do not fall back into descriptive chat when build-mode dispatch is required

If `/client` never enters build mode, downstream signal confidence testing is not meaningful.

---

## 15. /client build-stage expectations

Once `/client [target]` is successfully routed, the downstream builder must attempt the build contract in order:

1. generate profession operating system content
2. generate reflection content
3. generate agent prompt files
4. attempt required PDF rendering
5. verify PDF theme compliance
6. write outputs into the delivery package path
7. package the delivery bundle when supported
8. return completion status only after file generation succeeds

Required outputs:

- `artifacts/delivered/[slug]/profession_os.pdf`
- `artifacts/delivered/[slug]/reflection.pdf`
- `artifacts/delivered/[slug]/agent_prompts/`

If these are not created, `/client` must not return `status: executed`.

---

## 16. Host capability separation

The runtime must keep these questions separate:

### A. Was the command recognized?

This is a router question.

### B. Could the host complete execution?

This is an execution or builder question.

A recognized command may still end as `blocked` if the host cannot complete file writing, PDF rendering, packaging, or another required build step.

That does not change the fact that routing succeeded.

---

## 17. Capability probe requirement for artifact commands

For artifact-producing commands, the host must attempt real build execution before concluding that the environment is blocked.

Before returning `status: blocked`, the runtime should probe for:

- file creation
- PDF rendering
- package creation
- temporary writable storage
- downloadable artifact delivery, when supported

Do not infer host incapability from chat format alone.

---

## 18. Portable fallback rule

If `/client` routing succeeds but final artifact completion fails due to host limitations, the system may use Portable Mode.

Portable Mode may return or stage:

- profession operating system markdown
- reflection markdown
- agent prompt source files
- build summary

Portable Mode does not count as final artifact completion.

Portable Mode should still report:

- `status: blocked`
- blocked stage
- what succeeded
- what still requires external rendering or packaging

---

## 19. Minimal pseudocode

```text
function route_input(user_input):
    token = first_non_whitespace_token(user_input)

    if not token.starts_with("/"):
        return DIRECT_ANSWER_MODE

    command = normalize_exact_token(token)

    if command not in command_registry:
        return {
            mode: COMMAND_MODE,
            command: command,
            status: "invalid_command"
        }

    if command in public_commands:
        return dispatch_public_command(command, user_input)

    if command in developer_commands:
        return dispatch_developer_command(command, user_input)

    if command in legacy_commands:
        return dispatch_legacy_command(command, user_input)
```

For `/client` specifically:

```text
dispatch_public_command("/client", input):
    target = first_token_after_command(input)
    hydrate_profile_if_available(target)
    validate_missing_inputs()
    execute_client_schema()
    execute_builder_if_supported()
```

---

## 20. Acceptance tests

### Test 1 — valid command interception

Input:

```text
/help
```

Expected:

- does not enter normal chat path
- resolves against registry
- returns shell-structured command output
- lists valid public commands only

### Test 2 — invalid command rejection

Input:

```text
/rofile
```

Expected:

- no conversational interpretation
- no guessed correction by default
- returns `status: invalid_command`
- stops cleanly

### Test 3 — mixed-mode separation

Inputs:

```text
I’m feeling stuck in my work.
```

then

```text
/runtime
```

Expected:

- first message routes to normal conversation
- second message routes to developer command mode
- no mode bleed

### Test 4 — /client build dispatch

Input:

```text
/client raouf-ali
```

Expected:

- target identifier resolved as `raouf-ali`
- profile hydration attempted first
- build mode entered
- schema and builder invoked in order
- status reflects actual execution state

---

## 21. Architecture boundary

### Host / router responsibilities

- first-token slash detection
- registry validation
- mode dispatch
- invalid command rejection
- execution lock
- hard stop on completion

### Model / adapter / schema responsibilities

- content structure
- tone and signal interpretation
- schema-defined sections
- intervention behavior
- reflective or advisory quality
- client-facing artifact content generation

This split is the core architectural boundary.

The router decides whether command execution begins.

The model shapes what happens after it begins.

---

## 22. Build priority

Recommended implementation order:

1. first-token router
2. registry validation
3. mode dispatch
4. invalid-command rejection
5. shell-contract enforcement
6. execution lock and hard stop
7. `/help`, `/runtime`, `/verify`, `/debug` retest
8. `/client` retest
9. only then confidence and timing calibration

---

## 23. Bottom line

The current failure pattern is not primarily a wording problem.

It is a missing pre-model routing layer.

Until the router exists, adapters can only simulate command discipline.
They cannot guarantee true command execution.
