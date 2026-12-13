# InnerLight — Governance Router

Status: Canonical
Owner: InnerLight OS
Purpose: Define how work items are selected, classified, and routed through the InnerLight role chain.

---

## 1. Source of Truth

`work_queue.md` is the only authority for work item selection.

Rules:

- Select only the first item with `status: open`
- Process exactly one item per run
- Do not infer work from handoff packets, prior outputs, or prior runs
- Do not inspect `handoff_packets/` for item selection, status, or context

---

## 2. Pre-Selection Check

Before classifying a work item, inspect the current source-of-truth files to determine whether the requested end state is already satisfied.

Current source-of-truth files:

- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`

If the requested end state is already present in those files, route directly to Product Steward for closure.

Do not create a new downstream role path for an already-satisfied item.

---

## 3. Signal Classification

Classify each work item using exactly one canonical signal name.

Canonical signal names:

- `implementation`
- `structural_design`
- `validation`
- `resolution`

Rules:

- Do not invent, derive, subclass, or vary signal names
- Disallowed variants include: `implementation_task`, `implementation_normalization`, or any non-canonical form
- Signal must be derived only from `work_queue.md`, `role_handoff_schema.md`, and `role_descriptions.md`

---

## 4. Routing Rules

After classification, produce a bounded `role_handoff_schema` packet.

Packet field requirements:

- `signal`: canonical signal name only
- `primary_owner`: role that owns the work based on classified signal
- `handoff_to`: must equal `primary_owner` for the initial packet — no exceptions
- `supporting_roles`: roles that may assist but do not own
- `task_goal`: bounded description of the requested end state
- `inputs`: source files and context required
- `constraints`: explicit limits on scope and execution
- `stop_condition`: when the role's work is complete

Rules:

- `handoff_to` must exactly equal `primary_owner` in the initial routing packet
- Do not set `handoff_to` to a downstream role that would only receive work after the current role completes
- Only the currently executing role may produce a new packet with a new downstream `handoff_to`

---

## 5. Execution Modes

Execution mode controls lifecycle depth.

- `full`: run full role chain to closure
- `lightweight`: continue through any downstream `handoff_to` required by pass/fail flow, then stop after first decisive role completion, blocker, or final report with no required downstream handoff
- `silent`: follow lifecycle but suppress non-essential narration

---

## 6. Already-Satisfied Routing

If the first open item's requested end state is already satisfied in the current source-of-truth files:

- `primary_owner`: Product Steward
- `handoff_to`: Product Steward
- Do not create a new downstream role path
- Do not reference, inspect, or mention existing handoff packets

---

## 7. Role Chain Sequence

Standard role chain for unresolved work items:

1. Product Steward — classify and route
2. Architect — structural design when required
3. Engineering — implement scoped changes
4. QA Tester — validate implementation
5. Runtime Truth Keeper — confirm claims are supported by evidence
6. Distribution Packager — package when packaging is required

Not every item traverses the full chain.

The signal and stop conditions determine which roles are active.

---

## 8. Authority Boundary

This file governs project work routing only.

It does not govern:

- runtime command routing (see `canonical/router/command_router.md`)
- command registry authority (see `canonical/commands/command_registry.md`)
- schema definitions (see `canonical/schemas/`)
