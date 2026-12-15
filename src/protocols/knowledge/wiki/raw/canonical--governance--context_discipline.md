# InnerLight — Context and Cost Discipline

Status: Canonical
Owner: InnerLight OS
Purpose: Define what the execution loop is permitted to receive, what it must exclude, and what context discipline means in governance terms.

---

## 1. Name

Context and Cost Discipline

---

## 2. Scope

Context and cost discipline rules for the execution loop.

---

## 3. Allowed Execution Inputs

The execution loop is permitted to receive exactly two categories of input:

**The active bounded handoff packet (Bridge Packet)**
The structured `role_handoff_schema` packet issued for the current execution cycle. This is the only authorized source of task definition, constraints, and stop conditions.

**The current observed state**
The result of the most recently completed execution cycle only. This includes: the current runtime status and the current packet result. It does not extend to prior cycles, accumulated history, or session state beyond the immediate prior result.

Nothing beyond these two categories may enter the execution loop.

---

## 4. Excluded Execution Inputs

The following must not enter the execution loop:

- full conversation history or accumulated prior turns from the session
- outputs from execution cycles prior to the immediately preceding one
- session memory contents injected as ambient context
- any data accumulated across multiple cycles without a new bounded packet
- prior reasoning or intermediate conclusions carried forward from earlier turns
- context loaded from external sources not named in the active packet's `inputs` field

---

## 5. Compactness Requirement

Compact execution is defined as:

- each execution cycle receives only what is named in Section 3
- no context carries forward between cycles without a new bounded handoff packet
- no prior reasoning, session state, or accumulated output is pre-loaded into the loop
- the execution loop starts from the packet, not from session history

An execution cycle that cannot be completed using only the allowed inputs in Section 3 must surface a blocker — it must not expand its input surface to compensate.

---

## 6. Unnecessary Context Expansion

An unnecessary context expansion occurs when any of the following is present:

- more than the Bridge Packet and current observed state enters the execution loop
- outputs from prior cycles accumulate without being cleared between packets
- prior turn content is replayed or treated as equivalent to current state
- the execution loop reasons from session history rather than from the active packet

When an unnecessary context expansion is detected, it must be surfaced as a violation — not silently absorbed.

---

## 7. What Context Discipline Is Not

Context discipline is not:

- a memory system or memory management layer
- a new schema or schema field for tracking context volume
- a new data structure that accumulates and manages what enters the loop
- a runtime change to how context is internally managed
- a compression algorithm or token-counting mechanism
- a filter that dynamically selects what to include

Context discipline is a restriction on input — a governance boundary that states what may enter, not a mechanism that manages what accumulates.

---

## 8. Authority

- `canonical/governance/execution_permissions.md` — defines the valid input conditions that context discipline enforces at the execution layer
- `canonical/governance/execution_layer_rules.md` — defines Engineering's scope and blocker reporting rules
- `canonical/governance/governance_router.md` — defines the packet format that constitutes the authorized input surface
