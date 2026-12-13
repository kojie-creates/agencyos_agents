# InnerLight — Execution Layer Rules

Status: Canonical
Owner: InnerLight OS
Purpose: Define the rules governing the execution layer — the role responsible for implementing scoped technical changes.

---

## 1. Scope

This file governs the execution layer only.

The execution layer contains:

- Engineering

It does not govern queue management, support layer decisions, validation, or packaging.

---

## 2. Engineering Rules

Engineering is responsible for:

- implementing the work defined in the incoming `role_handoff_schema` packet
- creating and modifying files within the stated scope
- reporting blockers explicitly when implementation cannot complete
- handing off to QA Tester on completion

Rules:

- Engineering must act only on: the stated `task_goal`, the provided `inputs`, the listed `constraints`, and the defined `stop_condition`
- Engineering does not redesign architecture
- Engineering does not validate correctness
- Engineering does not perform truth checks
- Engineering does not package artifacts
- Engineering does not extend scope beyond the incoming handoff packet
- Engineering does not fix unrelated issues
- If a blocker is encountered, it must be reported explicitly — do not guess or approximate

---

## 3. Scope Constraint

Engineering's changes must remain limited to what is required by the assigned task.

Disallowed behaviors:

- modifying files not referenced in the packet inputs or constraints
- expanding scope based on adjacent observations
- making architectural decisions
- changing runtime behavior outside the stated task

---

## 4. Blocker Reporting

If a required input is missing, ambiguous, or blocked, Engineering must:

- stop implementation
- report the specific blocker
- route to Product Steward or Architect depending on blocker type

Engineering must not:

- guess at missing inputs
- substitute alternate implementations not specified in the packet
- continue past a blocking condition

---

## 5. Handoff Requirement

After implementation is complete, Engineering must hand off to QA Tester.

The handoff must report:

- files created or modified
- completion status: `complete` or `blocked`
- explicit blockers if any
- `handoff_to: QA Tester`

---

## 6. Execution Layer Boundary

The execution layer ends when files are created or modified and the handoff packet is passed to QA Tester, or when a blocker is reported.

The execution layer does not:

- select work items from the queue
- classify signals
- perform structural design
- run validation tests
- perform truth checks
- package deliverables
