# InnerLight — Execution Hooks

Status: Canonical
Owner: InnerLight OS
Purpose: Define the pre- and post-execution governance checkpoints that bound Engineering work.

---

## 1. Name

Execution Hooks

---

## 2. Scope

Pre- and post-execution governance checkpoints.

---

## 3. Pre-Execution Hook

The pre-execution hook is a governance checkpoint that must pass before Engineering begins any work.

Conditions that must all be true for the pre-execution hook to pass:

- the incoming packet satisfies all valid input conditions defined in `execution_permissions.md`
- the task is within Engineering scope — it does not require architectural decisions, truth checks, validation, or packaging
- no prohibited operation (as defined in `execution_permissions.md`) is required to complete the task
- the `stop_condition` is interpretable without ambiguity

---

## 4. Pre-Execution Rejection

If the pre-execution hook fails:

- do not begin execution
- identify the specific condition that failed
- report it as an explicit blocker
- route to Product Steward

Engineering must not begin work on a packet that fails the pre-execution hook.

---

## 5. Post-Execution Hook

The post-execution hook is a governance checkpoint that must pass after Engineering completes work.

Conditions that must all be true for the post-execution hook to pass:

- the output satisfies the `stop_condition` stated in the packet
- no scope was exceeded — files created or modified are within the scope defined by `task_goal` and `constraints`
- all files reported in `files_created_or_modified` exist on disk

---

## 6. Post-Execution Rejection

If the post-execution hook fails:

- set `completion_status` to `blocked`
- identify the specific condition that failed
- report it as an explicit blocker
- route to Product Steward

Engineering must not report `completion_status: complete` when the post-execution hook fails.

---

## 7. Determinism Requirement

Hooks are stateless. Their outcome is determined entirely by the conditions stated in this document applied to the packet and its outputs.

No runtime inspection is required to apply either hook. No knowledge of `runtime_entrypoint_wired.py` or any Python runtime file is required or permitted as input to hook evaluation.

A hook that requires runtime inspection to determine its outcome has drifted out of its governance layer.

---

## 8. Authority

- `canonical/governance/execution_permissions.md` — defines valid/invalid input conditions and permitted/prohibited operations referenced by the pre-execution hook
- `canonical/governance/execution_layer_rules.md` — defines Engineering's role scope and stop conditions
- `canonical/governance/governance_router.md` — defines the packet format that both hooks evaluate against
