# InnerLight — Bridge Packet Schema

Status: Canonical
Owner: InnerLight OS
Purpose: Define the contract for MCP tool call input and output between the Claude host and the InnerLight runtime.

---

## 1. What is the Bridge Packet

The Bridge Packet is the structured data contract for the MCP ingress path.

It describes:

- the input payload sent to the InnerLight MCP tool
- the output payload returned by the InnerLight MCP tool

The Bridge Packet is the interface between the Claude host layer (`innerlight_mcp.py`) and the InnerLight runtime subprocess.

---

## 2. Input Contract

### Common Optional Input Fields

The following optional field applies to all runtime-executing MCP tools: `runtime_status`, `verify_runtime`, `debug_runtime`, `trace_runtime`, `client_run`, and `profile_run`.

| Field  | Type   | Required | Description                                                                 |
|--------|--------|----------|-----------------------------------------------------------------------------|
| `host` | string | no       | Host identity to use for this call (e.g. `claude`, `gpt`, `grok`). When omitted, the MCP server reports `host_unspecified`. Do not fabricate a value. |

The behavioral rule for when and how to pass `host` is owned by `canonical/adapters/generic_adapter.md` § **MCP Host Propagation Rule**.

---

### Tool: `client_run`

Input fields:

| Field | Type   | Required | Description                                        |
|-------|--------|----------|----------------------------------------------------|
| `slug` | string | yes      | Profile slug identifying the target client (e.g. `kojie-montanez`) |
| `host` | string | no       | See Common Optional Input Fields above             |

Rules:

- `slug` must be non-empty after stripping whitespace
- `slug` must match an available profile in `runtime/data/profile_candidates/`

---

## 3. Output Contract

### Success response

Fields returned when the tool executes successfully:

| Field | Type   | Description                                                       |
|-------|--------|-------------------------------------------------------------------|
| `ok` | boolean | `true` when execution completed without error                    |
| `command` | string | The command string dispatched (e.g. `/client kojie-montanez`) |
| `status` | string | Execution status: `executed` or `blocked`                     |
| `raw_output` | string | Full text output from the InnerLight runtime subprocess    |
| `delivery_path` | string | Absolute path to the delivery bundle on the host filesystem (present only when `status: executed` and artifact handoff succeeded) |
| `timestamp_utc` | string | ISO 8601 UTC timestamp of tool execution                  |
| `runtime_host` | string | Identifies the host adapter used (e.g. `claude`)          |
| `source` | string | Ingress surface identifier (e.g. `mcp`)                       |

### Error response

Fields returned when the tool encounters an error before execution:

| Field | Type   | Description                                                       |
|-------|--------|-------------------------------------------------------------------|
| `ok` | boolean | `false`                                                          |
| `error_type` | string | Classification of the error (e.g. `invalid_tool_input`)   |
| `detail` | string | Human-readable description of the error                       |

---

## 4. Status Values

| Value | Meaning |
|-------|---------|
| `executed` | Command completed according to its schema; artifact handoff succeeded |
| `blocked` | Command was recognized but could not complete; a specific build stage prevented completion |

---

## 5. Artifact Handoff Upgrade

When the runtime subprocess returns `blocked_stage: artifact_handoff` in `raw_output`, the host layer may upgrade `status: blocked` to `status: executed` if:

- the delivery bundle path is present in `raw_output` (`delivery_bundle: <path>`)
- the bundle file exists at that path
- the host-layer handoff handler successfully copies the bundle to a user-visible location (e.g. Mac Desktop)

Only the host layer (`_finalize_client_handoff` in `innerlight_mcp.py`) performs this upgrade.

The runtime subprocess does not self-upgrade its status.

---

## 6. Ingress Surface Declaration

The MCP ingress surface must declare `INNERLIGHT_SURFACE=mcp` as an environment variable before invoking the runtime subprocess.

This allows the runtime to apply surface-appropriate behavior without requiring the model to determine the ingress path.

---

## 7. Scope Boundary

This schema defines the MCP tool call contract only.

It does not govern:

- internal runtime execution (see `canonical/schemas/innerlight_schemas.md`)
- command routing rules (see `canonical/router/command_router.md`)
- command registry authority (see `canonical/commands/command_registry.md`)
- artifact lifecycle (see `canonical/schemas/artifact_lifecycle.md`)
- host propagation behavior (see `canonical/adapters/generic_adapter.md` § MCP Host Propagation Rule)

---

## 8. Host Propagation Contract

This schema declares `host` as an optional input field on runtime-executing MCP tools (see Section 2).

**Authority boundary:** This schema owns the field declaration only. The behavioral rule — when to pass `host`, what values are valid, what the fallback is when `host` is omitted — is owned exclusively by `canonical/adapters/generic_adapter.md` § **MCP Host Propagation Rule**.

Do not duplicate the behavioral rule here. Changes to host propagation behavior are made in `generic_adapter.md`, not in this schema.
