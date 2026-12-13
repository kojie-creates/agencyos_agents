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

## Optional Compression Fields

These fields are reserved for the session compression system (WQ-201). They are
**optional** on all memory events. Normal (non-compressed) events do not carry them
and remain fully valid without them.

When present, both fields must appear together. A memory event must not carry
`compression_marker` without `compressed_range`, or vice versa.

These fields must not be set by normal event creation paths. Only the compression
system (`compress_session`) may produce events that carry them.

```yaml
# Optional — present only on compression-produced summary events
compression_marker: "summary"     # identifies this event as a compression product
                                  # only valid value: "summary" (or absent/null)
compressed_range:
  start: ""                       # ISO 8601 timestamp — earliest source event
  end: ""                         # ISO 8601 timestamp — latest source event
  source_count: 0                 # int — number of source events compressed
```

| Field | Type | Required | Purpose |
|---|---|---|---|
| `compression_marker` | `str` | No (null for normal events) | Identifies event as a compression product. Only valid value: `"summary"` |
| `compressed_range` | `object` | No (null for normal events) | Temporal span and source count of compressed window |
| `compressed_range.start` | `str` (ISO 8601) | Yes (when `compressed_range` present) | Earliest source event timestamp |
| `compressed_range.end` | `str` (ISO 8601) | Yes (when `compressed_range` present) | Latest source event timestamp |
| `compressed_range.source_count` | `int` | Yes (when `compressed_range` present) | Number of source events compressed |

Relates to: `canonical/governance/session_compression_contract.md` (WQ-201)

---

## Constraints

- Do not introduce emotion into schema fields
- Do not duplicate data across fields
- Do not treat this as a logging system
- Do not modify existing command output schemas
- No retrieval system required at initial implementation; append-only
- Compression fields (`compression_marker`, `compressed_range`) are reserved for the compression system only
