# InnerLight Command Router — Implementation Brief

Status: Proposed implementation brief
Owner: InnerLight OS
Purpose: Define the concrete host-side behaviors required to implement the command router described in `command_router.md`.

---

## 1. Goal

Build a host-side routing layer that decides whether a user message enters:

- normal conversation
- public command mode
- developer command mode
- legacy compatibility mode

The decision must happen **before** normal model interpretation.

This brief focuses on implementation behavior, execution order, state handling, and observable outcomes.

---

## 2. Non-negotiable runtime rule

The model must not be the first system that decides whether `/help`, `/runtime`, `/verify`, `/debug`, `/profile`, or `/client` are commands.

The host must decide that first.

That means command classification must occur in the wrapper, middleware, controller, gateway, or equivalent pre-model layer.

---

## 3. Minimum architecture

The smallest viable implementation requires four components:

### A. Input classifier

Reads the first non-whitespace token of each user message.

### B. Command registry loader

Loads the canonical allowed command set from the registry source used by runtime.

### C. Dispatcher

Routes validated commands into the correct execution lane.

### D. Response guard

Ensures command outputs remain command-shaped and terminate cleanly.

Without all four, the system will still drift.

---

## 4. Required processing order

For every incoming user message, process in this exact order:

1. capture raw input
2. trim leading whitespace for routing only
3. extract first token
4. determine whether token begins with `/`
5. if not slash-prefixed, route to conversation
6. if slash-prefixed, validate against registry
7. determine mode from command class
8. dispatch to command executor
9. enforce command response guard
10. terminate response after command payload

Do not let conversational generation begin before step 6 completes.

---

---

## Path Commitment Enforcement

### Goal

Prevent user-visible latency caused by execution-path indecision.

The router must not only detect and dispatch commands correctly.
It must also prevent unnecessary method churn once a valid path exists.

### Rule

After command classification and dispatch selection, the system must commit to the first valid approved execution path.

Required behavior:

1. classify input
2. validate command
3. choose execution lane
4. execute once
5. terminate on valid result

### Disallowed behavior

Do not allow:

- tool deliberation beyond the first valid path
- switching from direct execution to search or code execution without a hard failure
- repeated retries for reassurance
- reruns for freshness when no state changed
- open-ended “maybe this method instead” loops

### Fallback behavior

If the first path fails concretely:

- either return blocked immediately
- or attempt one fallback path only

No second fallback.
No recursive fallback ladder.

### Priority guidance

For slash commands, use the highest-priority host-approved path first.

Do not search for a “better” method if an approved execution path is already available.

The router's job is not to explore all possible solutions.
Its job is to commit quickly to the correct lane.

### Observability

Recommended additional log field:

- `path_commitment_result`

Suggested values:

- `committed_primary`
- `committed_fallback`
- `blocked_primary_failure`
- `blocked_fallback_failure`
- `path_commitment_failure`

### Diagnostic classification

When a request hangs or stalls because the system cannot settle on one execution method, classify it as:

- friction_type: execution
- friction_signal: path_commitment_failure

This is not a capability failure.
It is an execution-discipline failure.

### Implementation note

This rule should be enforced before the system enters any extended tool-selection loop.

If the command boundary is already sufficient, the router should not broaden the problem into a multi-tool search.

---

## 5. Input classification details

### Routing token rule

Use the first non-whitespace token only.

Examples:

- `   /help` → command
- `/runtime now` → command
- `please run /runtime` → not command by default
- `I typed /help earlier` → not command by default

This keeps command activation deterministic.

### Normalization rule

Normalize only enough to compare exact command tokens reliably.

Recommended:

- trim leading whitespace
- extract first token by whitespace split
- preserve case policy intentionally

Recommended default:

- treat commands as case-sensitive exact matches
- `/help` valid
- `/Help` invalid unless you intentionally support case folding

Exact matching keeps the contract tight.

---

## 6. Registry loading

The host must load commands from the canonical registry source, not duplicate them manually in multiple places.

Required categories:

### Public commands

- `/profile`
- `/client`
- `/advice`
- `/reveal`
- `/help`

### Developer commands

- `/runtime`
- `/verify`
- `/debug`
- `/test`

### Legacy compatibility commands

- `/pipeline`
- `/product`
- `/strategy`
- `/agents`
- `/genome`
- `/os`
- `/reflect`

Implementation guidance:

- load once at startup
- support refresh on deploy or reload
- avoid duplicating command constants inside model adapters
- treat registry as source of truth

---

## 7. Validation behavior

When the first token begins with `/`:

### If command is valid public

- set mode = `public_command`
- dispatch to public command executor

### If command is valid developer

- set mode = `developer_command`
- dispatch to developer command executor

### If command is valid legacy

- if compatibility enabled: dispatch to legacy executor
- if compatibility disabled: reject explicitly

### If command is invalid

Return immediately with command-form output:

```text
command: /rofile
status: invalid_command
```

Then stop.

Do not ask follow-up questions.
Do not convert to chat.
Do not infer intended meaning.

---

## 8. Dispatcher contract

The dispatcher must map command names to execution handlers.

Recommended structure:

```text
/help    -> execute_help()
/profile -> execute_profile(target, context)
/client  -> execute_client(target, context)
/advice  -> execute_advice(context)
/reveal  -> execute_reveal(context)
/runtime -> execute_runtime(context)
/verify  -> execute_verify(context)
/debug   -> execute_debug(context)
/test    -> execute_test(context)
```

Legacy handlers should be isolated so they can be disabled without changing the main dispatcher.

---

## 9. Command execution context

Each command handler should receive a structured execution object.

Recommended fields:

```text
raw_input
command_token
arguments
resolved_target
mode
conversation_id
user_id
runtime_flags
host_capabilities
profile_context
prior_command_context
```

This prevents handlers from reparsing the raw message inconsistently.

---

## 10. Argument extraction

After the command token, parse the remaining input as arguments.

### `/client`

The first argument is the target slug.

Example:

```text
/client raouf-ali
```

Parse as:

- command_token = `/client`
- resolved_target = `raouf-ali`

### `/profile`

The first argument may be the target slug.

### `/help`, `/runtime`, `/verify`, `/debug`

No required positional argument by default unless schema expands later.

Implementation rule:

- parse arguments once in host layer
- pass normalized arguments into handler
- do not make every downstream handler guess differently

---

## 11. Response guard

After dispatch, the host must enforce command-form output.

Required:

- command outputs begin with shell-style structure
- command outputs do not drift into plain conversation
- command outputs terminate after payload delivery

Recommended guard checks:

### A. Header presence

Ensure the response begins with:

- `command: ...`
- `status: ...`

### B. Mode consistency

Ensure a command response does not contain normal conversational opener behavior unless explicitly allowed.

### C. Termination

Do not append extra conversational follow-up after command completion.

This is what fixes the completion-pressure failure.

---

## 12. Unknown command handler

Implement a single shared invalid-command handler.

Recommended output pattern:

```text
command: /invalid-token
status: invalid_command
```

Optional additional field:

```text
message: command not recognized
```

But keep it minimal.

Do not include suggestions until the base router is stable.

Why: typo-suggestion logic introduces ambiguity and can weaken strict boundary enforcement.

---

## 13. Legacy compatibility gate

Legacy commands should not ride along casually.

Use a host flag such as:

```text
legacy_commands_enabled = true|false
```

Behavior:

- if enabled, legacy commands route to isolated compatibility handlers
- if disabled, legacy slash input returns explicit rejection

Do not let disabled legacy commands silently become chat.

---

## 14. /client execution path

`/client` needs special treatment because it is not just a formatting command.

Once `/client` is validated:

1. parse target slug
2. attempt to hydrate target profile context
3. resolve known fields before missing-input checks
4. validate unresolved required fields
5. enter build-mode handler
6. attempt artifact pipeline stages in order
7. return status based on actual execution result

This must happen even when final build completion is not possible.

Routing success and build success are different states.

---

## 15. /client status logic

Recommended host-visible state machine:

### `invalid_command`

- command token invalid

### `incomplete`

- `/client` recognized
- target missing or required build inputs unresolved

### `blocked`

- `/client` recognized
- build execution attempted
- host capability or required stage failure prevents completion

### `executed`

- `/client` recognized
- required outputs created successfully
- completion contract satisfied

This distinction is essential for debugging.

---

## 16. Host capability probes for /client

Before returning `blocked`, probe what the host can actually do.

Minimum recommended probes:

- writable temporary storage
- file creation
- PDF rendering support
- ZIP/package creation
- downloadable artifact handoff support

Record probe results in runtime diagnostics so `/debug` or `/runtime` can surface them.

---

## 17. Portable mode for /client

If routing succeeds but final artifact packaging fails, allow a portable fallback path.

Portable mode may generate:

- profession OS source markdown
- reflection source markdown
- prompt source files
- build summary

Portable mode should still return `status: blocked` if final required outputs were not produced.

Do not mislabel portable source generation as full execution success.

---

## 18. Logging requirements

The host should log router behavior at the control-plane level.

Recommended log events:

### `router.input_received`

- raw input length
- first token

### `router.command_detected`

- token
- classification result

### `router.command_validated`

- command
- category

### `router.command_rejected`

- token
- reason

### `router.dispatched`

- command
- handler
- mode

### `router.command_completed`

- command
- status
- duration_ms

### `router.command_blocked`

- command
- blocked_stage
- reason

These logs make the QA loop much faster.

---

## 19. Suggested state object

Recommended routing state:

```text
router_state = {
  input_type,
  first_token,
  command_name,
  command_category,
  mode,
  target_slug,
  validation_result,
  execution_status,
  blocked_stage,
  host_probe_results
}
```

Store it per request so downstream diagnostics can inspect it.

---

## 20. Suggested implementation modules

A practical split could look like this:

```text
router/
  classify_input.py
  load_registry.py
  validate_command.py
  dispatch_command.py
  response_guard.py
  legacy_gate.py
  capability_probe.py
  handlers/
    help.py
    runtime.py
    verify.py
    debug.py
    profile.py
    client.py
```

The exact language can change. The separation should stay.

---

## 21. Failure modes to defend against

### A. Model-first drift

The model starts answering before routing completes.

Fix:

- enforce pre-model classification

### B. Invalid slash fallback

Unknown commands become normal chat.

Fix:

- hard invalid-command return

### C. Mixed-mode bleed

Conversation tone leaks into command outputs.

Fix:

- response guard + mode lock

### D. False success on /client

Build reports success without required outputs.

Fix:

- validate file creation before `executed`

### E. Hidden host limitation

System claims environment block without capability probe.

Fix:

- probe first, block second

---

## 22. Acceptance checklist

A router implementation is not ready unless all are true:

- `/help` is intercepted before normal chat
- `/runtime` returns command-form output
- `/rofile` returns `status: invalid_command`
- plain-language messages still route normally
- `/client target-slug` enters build-mode dispatch
- command outputs stop after payload delivery
- invalid commands do not bleed into advisory chat
- logs clearly show routing outcome

---

## 23. Recommended rollout order

### Phase 1

Implement:

- classifier
- registry loader
- validation
- invalid-command rejection

Then test:

- `/help`
- `/runtime`
- `/rofile`

### Phase 2

Implement:

- dispatcher
- response guard
- execution lock

Then test:

- mixed mode
- completion pressure
- invalid boundary

### Phase 3

Implement:

- `/profile`
- `/client` routing
- capability probes
- blocked vs incomplete vs executed handling

Then test:

- low-confidence `/client`
- high-confidence `/client`
- artifact host limits

### Phase 4

Tune:

- confidence-sensitive phrasing
- runtime diagnostics detail
- legacy compatibility behavior

Only tune language after routing works.

---

## 24. Bottom line

The command router is not a style improvement.

It is the control-plane layer that makes the OS real.

Without it, the model can only imitate command behavior.
With it, command mode becomes an actual execution path.
