# InnerLight — Escalation Rules

Status: Canonical
Owner: InnerLight OS
Purpose: Define the stop rules and escalation thresholds that govern unexpected output during execution.

---

## 1. Name

Escalation Rules

---

## 2. Scope

Stop rules and escalation thresholds for unexpected output.

---

## 3. Escalation Trigger: unexpected_output

An `unexpected_output` event occurs when execution produces output that meets either of the following conditions:

- the output does not conform to the `stop_condition` defined in the active handoff packet
- the output contains content outside the scope of the packet's `task_goal` — including files, behavior, or claims not named in the packet

A single `unexpected_output` event does not trigger escalation. It is logged and the buffer count advances by one.

---

## 4. Buffer Threshold

The escalation buffer tracks consecutive `unexpected_output` events within the same execution cycle.

- 1 occurrence: logged; execution may continue if the output can still satisfy `stop_condition`
- 2 occurrences: escalation fires immediately; execution halts

The buffer is per execution cycle. It does not carry over across separate handoff packets.

---

## 5. Escalation Action

When the buffer reaches 2 occurrences:

- halt the active execution loop
- surface both unexpected output events as evidence
- route to Product Steward with the evidence attached
- do not attempt to self-correct, retry, or interpret the unexpected output as valid

---

## 6. Reset Condition

The escalation buffer resets to zero when:

- a new bounded handoff packet is received and the pre-execution hook passes
- execution begins cleanly under the new packet

The buffer does not reset on partial completion or self-reported retry.

---

## 7. What Escalation Is Not

Escalation is not:

- a Python runtime exception handler
- a try/catch or error recovery mechanism
- a modification to `runtime_entrypoint_wired.py` or any runtime file
- an automatic retry mechanism
- a signal that the output was incorrect (that determination belongs to QA Tester)

Escalation is a governance threshold — it routes control to Product Steward when output unexpectedly exceeds the bounds of the active packet twice in sequence.

---

## 8. Authority

- `canonical/governance/execution_layer_rules.md` — defines the execution layer scope that escalation governs
- `canonical/governance/governance_router.md` — defines the packet format and routing model that escalation feeds into
