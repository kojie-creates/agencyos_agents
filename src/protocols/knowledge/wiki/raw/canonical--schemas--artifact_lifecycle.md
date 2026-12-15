# Artifact Lifecycle Model

**Authority:** canonical/schemas/artifact_lifecycle.md
**Status:** authoritative
**Created:** 2026-03-27

---

## Purpose

This document defines the canonical artifact lifecycle for InnerLight OS.

Artifact delivery is not a binary condition. An artifact moves through observable states from
initial staging through user-visible delivery. Each state transition has a real trigger — a
runtime event that can be inspected, logged, or reported.

This model formalizes those states so that delivery truth is represented as a lifecycle
rather than a simple exists-or-not condition.

---

## Lifecycle States

### `staged`

**Definition:** The artifact's source data has been written to the local staging directory.

**Observable trigger:** Profile JSON file written to `delivered_root/{target}.json` during
`_execute_client()`. The staging directory (`profile_json_path.parent`) is populated with
the source data for the build.

**Evidence fields:**
- `profile_json_path` exists on disk
- Staging directory is non-empty

**Prior state:** None (initial state)
**Next state:** `rendered`

---

### `rendered`

**Definition:** The artifact's human-facing output files have been generated from the staged
source data.

**Observable trigger:** PDF files (`profession_pdf`, `reflection_pdf`) have been created by
the renderer (`render_client_package.py`) during `/client` execution. Both PDFs pass
`_verify_client_pdf_theme_compliance()`.

**Evidence fields:**
- `profession_pdf` exists and passes theme compliance check
- `reflection_pdf` exists and passes theme compliance check
- PDF renderer returned without error

**Prior state:** `staged`
**Next state:** `packaged`

---

### `packaged`

**Definition:** The rendered artifact outputs have been assembled into a delivery bundle.

**Observable trigger:** Zip archive created at `delivered_root` by `_create_delivery_bundle()`.
`host_probe_results["package_creation"]` is set to `true` after the bundle is confirmed written.

**Evidence fields:**
- Delivery bundle zip exists at `delivered_root`
- `host_probe_results.package_creation == true`
- `packaging_readiness == "ready"` (requires `file_creation`, `pdf_rendering`, `package_creation`)

**Prior state:** `rendered`
**Next state:** `outcome_validated`

---

### `outcome_validated`

**Definition:** The packaged output has passed outcome validation and is cleared for delivery.
Outcome validation confirms that the output meets release conditions — structurally distinct
from execution admissibility (pre-execution) and delivery mechanics (artifact_handoff).

**Observable trigger:** Runtime Truth Keeper has validated the output against release conditions
and issued a release clearance verdict (`release_cleared`).

**Evidence fields:**
- `outcome_validation_verdict` is `release_cleared`
- `outcome_validation_timestamp` is set
- `outcome_validation_verifier` is `runtime_truth_keeper`

**Prior state:** `packaged`
**Next state:** `handed_off`

**Blocked stage when failed:** `outcome_validation` — output is packaged but does not meet
release conditions. Reason is reported explicitly.

**Authority:** `canonical/governance/outcome_boundary.md`

---

### `handed_off`

**Definition:** The delivery bundle has been placed at the host-accessible delivery path and
a handoff packet has been issued.

**Observable trigger:** `_update_handoff_packet()` called after `/client` execution completes.
The `last_handoff_packet` on the router reflects the completed delivery event. `delivery_mode`
in the handoff packet is non-`"none"`.

**Evidence fields:**
- `router.last_handoff_packet` is non-empty
- `handoff_packet.delivery_mode != "none"`
- `handoff_packet.execution_status == "executed"`

**Prior state:** `outcome_validated`
**Next state:** `user_visible`

---

### `user_visible`

**Definition:** The host has confirmed that the artifact is accessible to the user.

**Observable trigger:** `host_probe_results["delivery_access_confirmed"] == true` at the time
of `/client` completion. This is the highest-confidence delivery state.

**Evidence fields:**
- `host_probe_results.delivery_access_confirmed == true`
- `/client` output block reports `delivery_mode` as confirmed
- No `artifact_handoff` blocked stage present

**Prior state:** `handed_off`
**Next state:** None (terminal state)

---

## Lifecycle Summary

```
staged → rendered → packaged → outcome_validated → handed_off → user_visible
```

| State | Trigger | Key Evidence |
|---|---|---|
| `staged` | Profile JSON written | `profile_json_path` exists |
| `rendered` | PDFs generated and verified | Both PDFs pass compliance check |
| `packaged` | Zip bundle created | `package_creation: true` |
| `outcome_validated` | RTK release clearance issued | `outcome_validation_verdict: release_cleared` |
| `handed_off` | Handoff packet issued | `last_handoff_packet` non-empty, `delivery_mode != "none"` |
| `user_visible` | Delivery access confirmed | `delivery_access_confirmed: true` |

---

## Stalled and Blocked Lifecycle

A lifecycle may halt at any state if a blocker is encountered.

| Halted at | Blocked stage | Typical reason |
|---|---|---|
| Before `staged` | `artifact_inputs_missing` | Profile not found or hydration failed |
| `staged` | `pdf_render_or_delivery` | Renderer failed or PDFs did not pass compliance |
| `rendered` | `pdf_render_or_delivery` | Package creation failed |
| `packaged` | `outcome_validation` | Output does not meet release conditions |
| `outcome_validated` | `artifact_handoff` | Delivery bundle could not be placed |
| `handed_off` | *(reported, not blocked)* | `delivery_access_confirmed: false` — delivery unconfirmed |

When a lifecycle halts, the `blocked_stage` field in the handoff packet and event state
reflects the last known point of failure. The artifact does not advance past its current state.

---

## Relationship to Existing State Fields

This lifecycle model does not replace existing state fields. It provides a named layer on top
of them.

| Lifecycle state | Existing field it maps to |
|---|---|
| `staged` | Profile JSON on disk (no dedicated field) |
| `rendered` | PDF compliance check result (internal) |
| `packaged` | `host_probe_results.package_creation` |
| `outcome_validated` | `outcome_validation_verdict` (new — WQ-077) |
| `handed_off` | `last_handoff_packet.delivery_mode` |
| `user_visible` | `host_probe_results.delivery_access_confirmed` |

The `packaging_readiness` field reports capability, not lifecycle position. A host may be
`packaging_readiness: ready` without any artifact having been packaged in the current session.
These concepts are distinct and must not be conflated.

---

## Authority

This file is the canonical definition of artifact lifecycle states for InnerLight OS. Any new
lifecycle state or transition must be declared here with an observable trigger before being
referenced in runtime reporting or handoff packets.
