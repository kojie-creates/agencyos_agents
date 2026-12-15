# Host Capability Contract

**Authority:** canonical/schemas/host_capability_contract.md
**Status:** authoritative
**Created:** 2026-03-27

---

## Purpose

This document declares the canonical host capability contract for InnerLight OS.

Host capabilities govern what the current execution host can do during a session. They are
determined by active probe at `/client` execution time via `_probe_client_capabilities()` in
`runtime/router/host_router.py`. Prior to that probe, all capabilities default to their
unprobed state.

Host capabilities are not assumed. They are not inferred from the host type or surface label.
They are probed and reported. This contract makes those fields, their meanings, and their
valid values explicit and inspectable.

---

## Declared Capability Fields

### `file_creation`

| Property | Value |
|---|---|
| Type | `bool` |
| Probe method | Write a temp file to `delivered_root`, check existence |
| Valid values | `true` — file write succeeded; `false` — write failed or not yet probed |
| Default (unprobed) | `false` |
| Used by | `packaging_readiness` gate in `_update_runtime_health_state()` |

Indicates whether the host can write files to the delivered output directory. Required for
package creation.

---

### `pdf_rendering`

| Property | Value |
|---|---|
| Type | `bool` |
| Probe method | Check existence of `runtime/build/render_client_package.py` |
| Valid values | `true` — renderer script present; `false` — renderer absent or not yet probed |
| Default (unprobed) | `false` |
| Used by | `packaging_readiness` gate in `_update_runtime_health_state()` |

Indicates whether the host has the PDF renderer available. Does not confirm that the renderer
will execute successfully — only that the renderer script is present at the expected path.

---

### `package_creation`

| Property | Value |
|---|---|
| Type | `bool` |
| Probe method | Check existence of a zip probe artifact in `delivered_root` |
| Valid values | `true` — zip creation confirmed; `false` — zip absent or not yet probed |
| Default (unprobed) | `false` |
| Set at | End of `_execute_client()` after delivery bundle is created |
| Used by | `packaging_readiness` gate in `_update_runtime_health_state()` |

Indicates whether the host successfully created a zip package. Set to `true` after the
delivery bundle is confirmed written during `/client` execution.

---

### `delivery_mode`

| Property | Value |
|---|---|
| Type | `str` |
| Probe method | Read from `host_environment.delivery_mode` (resolved at startup) |
| Valid values | `"none"` — no delivery path configured; `"cowork"` — Cowork desktop delivery; host-defined values |
| Default (unprobed) | `"none"` |
| Used by | Handoff packet `delivery_mode` field; `/client` output reporting |

Declares how the host delivers completed artifacts to the user. A `delivery_mode` of `"none"`
means delivery confirmation cannot be obtained via the standard path.

---

### `delivery_access_confirmed`

| Property | Value |
|---|---|
| Type | `bool` |
| Probe method | Read from `host_environment.delivery_access_confirmed` (resolved at startup) |
| Valid values | `true` — delivery path is accessible and confirmed; `false` — not confirmed |
| Default (unprobed) | `false` |
| Used by | `/client` execution gate; user-visible handoff reporting |

Indicates whether the host has confirmed access to the delivery path. When `false`, `/client`
will report the delivery as unconfirmed even if the package was created. Delivery truth
requires this to be `true`.

---

### `attachment_handoff`

| Property | Value |
|---|---|
| Type | `bool` |
| Status | **Not yet probed** |
| Probe method | Not implemented |
| Valid values | Pending probe implementation |
| Default | Not present in current `host_probe_results` |

Intended to indicate whether the host supports direct attachment handoff (e.g. inline file
delivery to the conversation surface). This field is declared here as a contract placeholder.
It is not currently probed or reported by `_probe_client_capabilities()`.

When implemented, the probe must be added to `_probe_client_capabilities()` and this entry
must be updated with its probe method and valid values.

---

## `packaging_readiness` Gate

`packaging_readiness` is derived from three capability fields and is **not** a capability
itself. It is a health state field governed by `canonical/schemas/packaging_readiness_states.md`.

The derivation rule:
```
packaging_readiness = "ready" if (file_creation AND pdf_rendering AND package_creation) else "conditional"
```

This gate runs inside `_update_runtime_health_state()` when `host_probe_results` is non-empty.

---

## Contract Boundaries

- Host capabilities apply to the current session only. They are not persisted.
- Capabilities are probed at `/client` execution time, not at startup.
- Capability values in `host_probe_results` before a `/client` run reflect default (unprobed) state.
- This contract does not govern model behavior, ingress surface, or runtime identity fields.
  Those are covered by `canonical/schemas/runtime_terminology.md`.

---

## Authority

This file is the canonical source of truth for host capability field names, types, probe
methods, valid values, and defaults. Any new host capability field must be declared here
before being added to `_probe_client_capabilities()`.
