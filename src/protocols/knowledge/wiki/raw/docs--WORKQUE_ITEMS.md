Absolutely — keeping this aligned with your system (minimal, clear, no overreach).

Here’s a clean README you can drop directly into your `documents/` folder:

---

# InnerLight — Ticket Writing Guide

## Purpose

This guide defines how to write work queue items in InnerLight.

Tickets are the **only unit of work** the system executes.
Well-formed tickets ensure:

- clear ownership
- bounded execution
- no scope creep
- predictable outcomes

---

## Core Principle

> **A ticket defines exactly one unit of work — no more, no less.**

If a ticket can expand, it is not yet ready.

---

## Ticket Structure

All tickets must follow this format:

```md
### YYYY-MM-DD — [Title]

status: open

goal:

- what must be achieved (clear, singular outcome)

success_criteria:

- observable conditions that prove completion
- must be testable and unambiguous

constraints:

- what must NOT happen
- scope boundaries
- system rules that must be preserved

stop_condition:

- when execution must stop
- prevents over-execution
```

---

## Field Definitions

### `goal`

Defines the **intent** of the work.

- must be singular
- must not contain multiple tasks
- must not imply future steps

Good:

- implement minimal conversation mediation layer

Bad:

- implement and refine conversation system

---

### `success_criteria`

Defines **what “done” looks like**.

- must be observable
- must not be subjective
- must not require interpretation

Good:

- `_route_conversation()` invokes mediation before return

Bad:

- conversation feels better

---

### `constraints`

Defines **what is off-limits**.

Used to prevent:

- scope creep
- unintended side effects
- role overreach

Good:

- do not modify command routing logic
- do not introduce new roles

---

### `stop_condition`

Defines **when to stop execution**.

This is critical.

Without it, systems will:

- continue acting
- expand scope
- over-complete

Good:

- mediation applied, command path unchanged

---

## Signal Types (Implicit)

Tickets map to one of three signals:

- `structural_design` → Architect
- `implementation` → Engineering
- `validation` → QA / truth

Do not explicitly include signal in ticket — system determines it.

---

## Ticket Quality Rules

A valid ticket must:

- define one unit of work
- be executable without interpretation
- not contain multiple outcomes
- not include future steps
- not require system creativity to complete

---

## What NOT to Do

### ❌ Combine multiple tasks

Bad:

- design and implement feature

---

### ❌ Leave ambiguity

Bad:

- improve system behavior

---

### ❌ Allow expansion

Bad:

- implement initial version and iterate

---

### ❌ Include system instructions

Bad:

- “Engineering should…”

Tickets define **what**, not **who/how**.

---

## When to Create a New Ticket

Create a new ticket when:

- a decision produces a next step
- a task completes and reveals a new need
- a gap is discovered

Do NOT extend the current ticket.

---

## Lifecycle Alignment

InnerLight follows:

```
decision → ticket → execution → validation → truth → closure
```

Tickets must align to a **single stage** in this flow.

---

## Example (Good)

```md
### 2026-03-24 — Implement minimal conversation mediation layer v1

status: open

goal:

- implement minimal mediation for non-command input

success_criteria:

- `_route_conversation()` invokes mediation
- command path unchanged

constraints:

- no agent expansion
- no workflow changes

stop_condition:

- mediation applied, command path intact
```

---

## Final Rule

> **If a ticket feels like it could grow, it is not ready.**

Refine it until it cannot.

---

If you want, next session we can also create a **“bad vs good ticket examples” appendix** — that’s usually what helps teams adopt this fastest.
