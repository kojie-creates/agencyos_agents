# Skill Definition — Work Queue

Status: Canonical
Owner: InnerLight OS

---

## 1. Name

Work Queue

---

## 2. Scope

Governance surface for work item selection and routing.

---

## 3. Purpose

Define the governance surface through which work items are selected, classified, and routed in the InnerLight project.

---

## 4. Input

The current state of `work_queue.md`, specifically the first item with `status: open`.

---

## 5. Output

The selected open work item and its routing classification, expressed as a bounded `role_handoff_schema` packet.

---

## 6. Invocation

Invoked by Product Steward at the start of each routing cycle.

Not user-invokable directly. The user does not call this skill. The system invokes it when a new work item must be selected and routed.

---

## 7. Boundary

This skill does not:

- implement work items
- execute routing logic at the runtime level
- modify queue status directly
- inspect `handoff_packets/` or prior-run artifacts
- infer work items from sources other than `work_queue.md`
- close runtime comparison items without raw paired evidence from both environments in the same session (see `canonical/governance/validation_layer_rules.md` Section 8)

---

## 8. Authority

- `canonical/governance/queue_rules.md` — defines item selection rules and status values
- `canonical/governance/governance_router.md` — defines routing signal classification and packet format
- `canonical/governance/command_skill_boundary.md` — defines what this skill is and is not

Note: The `work_queue.md` file at the project root is the data source this skill reads. It is not this skill definition.
