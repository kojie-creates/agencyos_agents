# Runtime Terminology

**Authority:** canonical/schemas/runtime_terminology.md
**Status:** authoritative
**Created:** 2026-03-27

---

## Purpose

This document declares canonical names for all runtime identity and state concepts in
InnerLight OS, and resolves naming divergences across the following surfaces:

- `/runtime` command output
- `/debug` command output
- `runtime_health_state` (internal)
- `StatePacket` (verifier layer)
- Handoff packet (`build_handoff_packet`)
- `last_event_state` (internal router state)

Where a concept has different names across surfaces, this document declares the canonical
name and the display alias used per surface. Code must not be changed to align with this
document — this is a declaration of current behavior, not a refactor directive.

---

## Runtime Identity Fields

These fields identify the current runtime configuration. They are stored internally with a
`runtime_` prefix and displayed without it by `_runtime_identity()`.

| Canonical name | Internal field | Display alias (`/runtime`, `/debug`) | Source |
|---|---|---|---|
| `runtime_fingerprint` | `runtime_health_state["runtime_fingerprint"]` | `fingerprint` | `_runtime_identity()` |
| `runtime_build` | `runtime_health_state["runtime_build"]` | `build` | `_runtime_identity()` |
| `runtime_run_id` | `runtime_health_state["runtime_run_id"]` | `run_id` | `_runtime_identity()` |
| `runtime_model_host` | `runtime_health_state["runtime_model_host"]` | `model_host` | `_runtime_identity()` |
| `runtime_adapter` | `runtime_health_state["runtime_adapter"]` | `adapter` | `_runtime_identity()` |
| `runtime_kernel_profile` | `runtime_health_state["runtime_kernel_profile"]` | `kernel_profile` | `_runtime_identity()` |
| `runtime_loop` | `runtime_health_state["runtime_loop"]` | `runtime_loop` | Direct (no alias) |
| `verify_suite` | `runtime_health_state["verify_suite"]` | `verify_suite` | Direct (no alias) |
| `command_layer` | `runtime_health_state["command_layer"]` | `command_layer` | Direct (no alias) |
| `agent_topology` | `runtime_health_state["agent_topology"]` | `agent_topology` | Direct (no alias) |
| `orchestration_mode` | `runtime_health_state["orchestration_mode"]` | `orchestration_mode` | Direct (no alias) |

**Prefix stripping rule:** `_runtime_identity()` in `runtime_entrypoint_wired.py` reads from
`runtime_health_state` and strips the `runtime_` prefix when producing the output dict used
by `/runtime` and `/debug`. This is intentional: the `runtime_` prefix is a storage
namespace, not part of the operator-facing name. The display alias is the canonical
operator-facing name.

---

## Command Reference Field

One divergence exists between `StatePacket` and the handoff packet for the field that
identifies which command was executed.

| Surface | Field name used |
|---|---|
| `StatePacket` | `command` |
| Handoff packet (`build_handoff_packet`) | `command_name` |
| `/runtime` output | `last_command` |
| `/debug` output | `last_command` |
| `last_event_state` (internal) | `command_name` |

**Canonical name: `command_name`**

`command_name` is used in `last_event_state`, the handoff packet, and all operator-facing
output. `StatePacket.command` is a legacy field name from the verifier layer. It refers to
the same concept. No code change is required at this time — the divergence is declared and
the canonical name is `command_name`.

---

## Execution and Readiness State Fields

These fields report the current execution and packaging state of the runtime.

| Canonical name | Surfaces | Meaning |
|---|---|---|
| `execution_readiness` | `runtime_health_state`, `StatePacket`, `/runtime` output | Whether the runtime has successfully executed a command this session. Values: `complete`, `blocked`, `incomplete`. |
| `packaging_readiness` | `runtime_health_state`, `StatePacket`, `/runtime` output | Whether the host is capable of creating a package. Values: `ready`, `conditional`. See `canonical/schemas/packaging_readiness_states.md`. |
| `execution_status` | `last_event_state`, `StatePacket`, handoff packet | The outcome of the last command execution. Values: `executed`, `blocked`, `incomplete`, `invalid_command`, `conversation`. |
| `blocked_stage` | `last_event_state`, `StatePacket`, handoff packet, `/debug` output | The stage at which execution was blocked, if any. Empty string when not blocked. |
| `validation_status` | `last_event_state`, `StatePacket` | Whether the command passed input validation before execution. Values: `valid`, `invalid_command`, `not_command`, `not_applicable`. |

---

## Last Command Fields

These fields record the most recently executed command for use in command followup context.

| Canonical name | Surface | Meaning |
|---|---|---|
| `last_successful_command` | `runtime_health_state` | The name of the last command that executed successfully (`execution_status == "executed"`). |
| `last_successful_status` | `runtime_health_state` | The execution status of that command (always `"executed"`). |
| `last_meaningful_status` | `runtime_health_state` | The execution status of the last non-conversation turn with a meaningful status change. |
| `last_state_packet` | `runtime_health_state` | Snapshot of the most recent state packet. |
| `last_command` | `/runtime` output, `/debug` output | Display alias for `last_event_state["command_name"]`. |
| `last_status` | `/runtime` output, `/debug` output | Display alias for `last_event_state["execution_status"]`. |

---

## Debug-Only Fields

These fields appear in `/debug` output only and have no `/runtime` equivalent.

| Field | Meaning |
|---|---|
| `state_packet_mode` | The `mode` field from `StatePacket` — `"command"` or `"conversation"`. |
| `state_packet_validation` | The `validation_status` field from `StatePacket`. |
| `activation_state` | Derived agent activation state from `delta_packet`. |
| `active_owner` | Which agent currently owns the turn, per delta packet derivation. |
| `next_owner` | Expected next agent owner. |
| `activation_trigger` | What triggered the current agent activation. |
| `activation_delta` | The delta value that drove agent activation. |
| `friction_type` | Friction classification from `map_friction()`. |
| `friction_owner` | Which layer owns the friction. |
| `friction_signal` | Friction signal label. |
| `ownership_auto_check` | Automated owner-match check fields: `check_ran`, `expected_owner`, `observed_owner`, `match`, `reason`. |

---

## Handoff Packet Fields

The handoff packet (`build_handoff_packet`) contains these canonical fields.

| Field | Canonical name | Notes |
|---|---|---|
| `packet_version` | `packet_version` | Always `"1.0"` |
| `command_name` | `command_name` | Canonical name for the executed command |
| `target_slug` | `target_slug` | Client identifier slug for `/client` runs |
| `execution_status` | `execution_status` | Same concept as `last_event_state["execution_status"]` |
| `blocked_stage` | `blocked_stage` | Same concept as `last_event_state["blocked_stage"]` |
| `active_owner` | `active_owner` | Current owning agent |
| `delivery_mode` | `delivery_mode` | Host delivery mode. See `canonical/schemas/host_capability_contract.md`. |
| `artifacts_state` | `artifacts_state` | Snapshot of `host_probe_results` at handoff time |

---

## Resolved Divergences

| Divergence | Resolution |
|---|---|
| `runtime_fingerprint` (internal) vs `fingerprint` (output) | Intentional. `runtime_` is a storage namespace prefix. Display alias `fingerprint` is canonical operator-facing name. Same applies to `runtime_build`, `runtime_run_id`, `runtime_model_host`, `runtime_adapter`, `runtime_kernel_profile`. |
| `StatePacket.command` vs `handoff_packet.command_name` | Divergent. Canonical name is `command_name`. `StatePacket.command` is a legacy field. No code change required at this time. |

---

## Authority

This file is the canonical source of truth for InnerLight OS runtime terminology. Any new
runtime state field must be declared here before being added to output surfaces or internal
state. Existing divergences not listed here should be added to the Resolved Divergences
section when identified.
