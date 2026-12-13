# InnerLight — Memory Event Schema

## Purpose

Defines the canonical schema for `memory_event` records in the InnerLight Memory Layer.

A `memory_event` captures a meaningful, verified state shift in the system.
It is not a log, not a signal, and not a handoff packet.

---

## Schema Definition

```yaml
memory_event:
  what: "" # observable, verifiable event (no interpretation)
  when: "" # ISO timestamp (machine precision)
  why: "" # significance only (no duplication of what/how)
  who: [] # agents present + active_owner at time of event
  where: "" # system area or failure domain
  how: "" # execution path / mechanism
```

---

## Field Authority (Locked)

- **what** — must be observable and verifiable; no interpretation
- **when** — ISO 8601 timestamp; machine precision required
- **why** — significance of the event only; no mechanics, no duplication of what/how
- **who** — snapshot of active agents and ownership at time of event
- **where** — system boundary or failure domain where the event occurred
- **how** — execution mechanics only; the path or mechanism that produced the event

---

## Selection Rule

A `memory_event` is created **only** when an event produces a meaningful state shift in the system.

### Examples (create a memory_event)

- First successful end-to-end runpack execution
- First cross-host handshake (e.g., Claude)
- First verified proof of runtime behavior

### Non-examples (do not create a memory_event)

- Routine command executions
- Repeated successful runs without new state change
- Intermediate steps within a known workflow

---

## Layer Placement

Memory events sit alongside — and are distinct from — the following layers:

| Layer | Temporal Orientation | Purpose |
|---|---|---|
| signals | present | Input classification for current turn |
| experiments | forward | Future state exploration |
| memory_events | past | Verified, high-weight state shift records |

---

## Constraints

- Do not introduce emotion into schema fields
- Do not duplicate data across fields
- Do not treat this as a logging system
- Do not modify existing command output schemas
- No retrieval system required at initial implementation; append-only
