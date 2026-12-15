---
authority: derived
source: raw/docs--WORKQUE_ITEMS.md, raw/docs--WorkItemTicket_Template.md, raw/docs--innerlight_work_queue_tickets.md
last_updated: 2026-04-05
---

# Work Queue Ticket Conventions

Purpose: Define how to write work queue items in InnerLight. Tickets are the only unit of work the system executes.

## Core Principle

A ticket defines exactly one unit of work — no more, no less. If a ticket can expand, it is not yet ready.

## Required Structure

```md
### YYYY-MM-DD — [Title]

status: open

goal:
- What must be achieved (clear, singular outcome)

success_criteria:
- Observable conditions that prove completion
- Must be testable and unambiguous

constraints:
- What must NOT happen
- Scope boundaries
- System rules that must be preserved

stop_condition:
- When execution must stop
- Prevents over-execution
```

## Field Definitions

### `goal`
Defines the **intent** of the work. Must be singular and not imply future steps.

**Good**: Implement minimal conversation mediation layer
**Bad**: Implement and refine conversation system

### `success_criteria`
Observable, testable, unambiguous conditions proving completion. Must be written so a third party can evaluate completion.

### `constraints`
Boundaries and system rules that must not be violated during execution.

### `stop_condition`
When to halt execution. Prevents over-execution and scope creep.

## Templates

### Full Ticket Template

```md
### YYYY-MM-DD — [Ticket title]

**source:** [system_observation | live_output_gap | qa_advisory | blocker_followup | architecture_decision]
**status:** [open | done]

**goal:**
[One clear statement of what must become true.]

**tasks:**
- [task 1]
- [task 2]

**files_to_review:**
- `[path/to/file]`

**success_criteria:**
- [observable condition 1]
- [observable condition 2]

**constraints:**
- [constraint 1]
- [constraint 2]

**owner:** [Architecture | Runtime Integration | Engineering | Product Steward | Distribution]
```

## Ticket Lifecycle

All open items have been migrated to `innerlight_v_next/work_queue.md` (canonical source) as of 2026-03-31.

## Related Pages

- [docs-project-one-sheet.md](docs-project-one-sheet.md) — current open queue status
- [docs-maturity-map.md](docs-maturity-map.md) — closed work items by audit cycle
