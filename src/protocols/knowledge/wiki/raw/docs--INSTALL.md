# InnerLight Drag-and-Drop Bootstrap

Use this file when you move the model + shared folder into a new project and commands like `/help` return:

```text
status: not_executed
reason: runtime_boundary_not_invoked
```

## What this fixes

It forces all input through the real runtime boundary instead of letting slash commands fall into normal chat.

Expected path:

```text
user input
-> gpt_host_wrapper.process_user_turn(...)
-> runtime_entrypoint_wired.handle_user_turn(...)
-> HostRouter.route(...)
-> command output
```

## Setup

Put `innerlight_bootstrap.py` in the same folder as:

- `runtime_entrypoint_wired.py`
- `host_router.py`
- `command_registry.md`
- `innerlight_schemas.md`

Optional but preferred:

- `gpt_host_wrapper.py`

## Test

Run:

```bash
python innerlight_bootstrap.py "/help"
```

Expected result starts with:

```text
command: /help
status: executed
```

## Why this matters

Copying the files is not enough.

The new project still needs a single enforced entry point, or slash commands stay plain text and the runtime never initializes.
