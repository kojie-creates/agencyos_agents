# InnerLight — Queue Layer Rules

Status: Canonical
Owner: InnerLight OS
Purpose: Define the rules governing work item selection and queue management.

---

## 1. Scope

This file governs the queue layer only.

The queue layer is responsible for:

- identifying which work item is active
- providing the source of truth for item status
- preventing stale or prior-run artifacts from influencing selection

It does not govern routing, execution, validation, or packaging.

---

## 2. Item Selection

Rules:

- Select only the first item with `status: open`
- Process exactly one item per run
- Selection is determined by `work_queue.md` only

---

## 3. Status Values

Valid status values for queue items:

- `open`: item is available for selection
- `in_progress`: item is actively being worked
- `closed`: item is complete and no longer eligible for selection
- `blocked`: item cannot proceed until a dependency is resolved

Rules:

- Do not select `in_progress`, `closed`, or `blocked` items
- Do not invent new status values
- Status transitions must reflect actual completion, not claimed completion

---

## 4. Stale Artifact Exclusion

The queue layer must not use the following as input for item selection or status evaluation:

- `handoff_packets/`
- prior-run outputs
- previously saved packets
- archived workspace files

Rules:

- Do not read, inspect, compare, or reconcile against `handoff_packets/`
- Do not check whether a handoff packet already exists for an item
- Do not infer authority from past packets or prior runs
- Prior handoff packets are not part of the execution context

---

## 5. Already-Satisfied Detection

Before routing a work item, check whether its requested end state is already present in the current source-of-truth files:

- `work_queue.md`
- `role_handoff_schema.md`
- `role_descriptions.md`

If the end state is already satisfied:

- Do not create a new implementation or structural handoff
- Route directly to Product Steward for closure
- Do not reference `handoff_packets/` in the closure decision

---

## 6. Queue Authority

`work_queue.md` is the single source of truth for:

- which items exist
- which items are open
- which item is selected for the current run

No other file may override or supplement queue item selection.
