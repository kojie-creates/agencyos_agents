# InnerLight — Execution Layer Permission Boundaries

Status: Canonical
Owner: InnerLight OS
Purpose: Define what the execution layer is and is not permitted to do.

---

## 1. Name

Execution Layer Permission Boundaries

---

## 2. Scope

Permission boundaries for the execution layer.

---

## 3. Permitted Operations

The execution layer (Engineering) is permitted to:

- receive a bounded `role_handoff_schema` packet from a support layer role
- read the files named in the packet's `inputs` field
- create or modify files within the scope defined by the packet's `task_goal` and `constraints`
- report `files_created_or_modified` and `completion_status` upon finishing
- report explicit blockers when a required input is missing, ambiguous, or out of scope
- route to Product Steward or Architect when a blocker requires structural resolution

---

## 4. Prohibited Operations

The execution layer is not permitted to:

- redesign architecture
- validate implementation correctness
- perform truth checks
- package or deliver artifacts
- extend scope beyond what is stated in the incoming packet
- fix issues not named in the packet
- make structural decisions left open by the packet
- read files not referenced in the packet's `inputs` or `constraints` unless required to avoid a blocker

---

## 5. Valid Input Conditions

An incoming packet is valid when all of the following are true:

- all required `role_handoff_schema` fields are present: `signal`, `primary_owner`, `supporting_roles`, `task_goal`, `inputs`, `constraints`, `stop_condition`, `handoff_to`
- `task_goal` is bounded — describes a specific, completable outcome
- `constraints` are explicit — state what must and must not be done
- `stop_condition` is defined — states when the work is complete

---

## 6. Invalid Input Conditions

An incoming packet is invalid — and execution must not begin — when any of the following are true:

- one or more required `role_handoff_schema` fields are absent
- `task_goal` is open-ended, unbounded, or requires structural decisions to interpret
- `constraints` are absent or describe only preferences without clear limits
- `stop_condition` is undefined or states only "do your best"

When the packet is invalid, Engineering must report the specific invalid condition as a blocker and route to Product Steward.

---

## 7. Authority

- `canonical/governance/execution_layer_rules.md` — defines Engineering's role scope and blocker reporting rules
- `canonical/governance/governance_router.md` — defines the packet format and routing authority
