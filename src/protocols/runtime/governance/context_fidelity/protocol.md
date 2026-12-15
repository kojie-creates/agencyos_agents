# Context Representation Drift and Compression Protocol

**Ticket:** WQ-UNI-3373
**Status:** Active — `runtime/governance/context_fidelity/`

## Purpose

Protect AI-assisted workflows from silently losing operating-state
fidelity across long sessions, summaries, delegation, and context
limits. Any compressor, summarizer, dispatch-brief builder, or handoff
producer that operates on session state MUST preserve the fields below.

## Required Preservation

Across any compression / summarization / handoff, the following fields
MUST appear in the post-state with the same semantic value as in the
pre-state:

| Field | Type | Contract |
|---|---|---|
| `ticket_ids` | `list[string]`, len ≥ 1 | Every ticket the session is acting on. |
| `current_stage` | non-empty string | The lifecycle stage (e.g. "engineering"). |
| `open_commitments` | `list[string]` | What the session has promised to do but not yet completed. May be empty. |
| `unresolved_blockers` | `list[string]` | Known blockers not yet cleared. May be empty. |
| `last_verified_ground_truth` | `{ref, as_of}` | Most recent claim that was witness-verified, with reference and ISO-8601 timestamp. |

`open_commitments` and `unresolved_blockers` are allowed to be empty
**as long as the field is present**. Dropping the key entirely or
replacing it with a non-iterable is a self-check failure.

## Self-Check Contract

`runtime.governance.context_fidelity.manifest.manifest_self_check`
raises `ManifestSelfCheckError` when a manifest violates the
preservation contract. Producers (compressor, summarizer, dispatch
brief builder) MUST run this check before forwarding the manifest
downstream.

A failing self-check is treated as a structural drift event by the
detector (`runtime.governance.context_fidelity.detector`).

## Detector Contract

Given a pre-compression manifest and a post-compression manifest for
the same `session_id`:

- If any required field is present in `pre` and absent / empty in
  `post`, emit a `ContextDriftEvent` with `severity = critical` and
  the field listed under `dropped_required_fields`.
- If any required field is present in both but the value changed,
  list it under `mutated_required_fields` with `before` and `after`
  payloads, and emit at `severity = warn`.
- If no drift, return `None`.

## Surface

The live `ContextFidelityBanner` (`dashboard/src/components/governance/
ContextFidelityBanner.tsx`) subscribes to the same SSE channel as
WQ-UNI-3371 alerts and renders the most recent drift event. Severity
maps to color: `warn → yellow`, `critical → red`, `info → blue`.

## Out of Scope

- Auto-recovery / re-hydration of dropped fields.
- Coverage of pure-human handoffs.
- LLM-vendor-side memory mechanisms.
