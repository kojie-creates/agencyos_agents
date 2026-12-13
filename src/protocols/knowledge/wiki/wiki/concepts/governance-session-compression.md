---
authority: derived
source: raw/governance--session_compression_contract.md
last_updated: 2026-04-08
---

# Session Compression Contract

WQ-201 — Context compression strategy for long sessions. Defines when and how accumulated memory events are compressed into summary events while preserving the append-only invariant.

## Compression Triggers

A compression pass is eligible when any threshold is met:

| Condition | Threshold |
|---|---|
| Uncompressed event count | >= 200 |
| Uncompressed byte size (JSONL) | >= 500 KB |
| Oldest uncompressed event age | >= 30 days |

Events already carrying `compression_marker: "summary"` are excluded from compression input.

## Summarization Unit

Events grouped by calendar day (UTC) on the `when` field. Each window produces exactly one summary event. Windows must contain >= 5 uncompressed events and the most recent event must be older than 24 hours (never compress today).

### Preserved Fields (Verbatim)

- `who` — union of all `who` lists (deduplicated, sorted)
- `when` — earliest event timestamp in window
- `where` — deduplicated list joined with ` ; `

### Collapsed Fields (Summarized)

- `what` — concatenation of unique values, prefixed with `[COMPRESSED N events, date]`
- `why` — single sentence, max 300 characters
- `how` — deduplicated execution paths joined with ` ; `

## Append-Only Preservation

Original events are never deleted, modified, or rewritten. Summary events are new events appended via standard `append()` path. `read_all()` prefers summaries over source events in compressed ranges (read-path filter, not write-path mutation).

## Schema Impact

Two new optional fields added to `memory_event_schema.md`: `compression_marker` (string, "summary" or null) and `compressed_range` (object with start, end, source_count). Backward-compatible, additive change.

## Implementation

Pure function `compress_session()` in `runtime/memory/compression.py`. Invoked at session end and session start. 15 test specifications defined. Append-only invariant is non-negotiable.

## Related

- `canonical/schemas/memory_event_schema.md` — event field authority
- `canonical/schemas/memory_tier_definitions.md` — tier boundaries
- `canonical/governance/persistence_construction_rules.md` — construction admissibility
- [Engineering Report 2026-04-07](concepts/engineering-report-2026-04-07.md) — Section VII covers implementation
