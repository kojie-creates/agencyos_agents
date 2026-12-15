# Session Compression Contract
# WQ-201 — Context Compression Strategy for Long Sessions

Authority: innerlight_v_next/canonical/governance/
Relates to:
  canonical/schemas/memory_event_schema.md (event field authority)
  canonical/schemas/memory_tier_definitions.md (tier boundaries, Tier 1/3 scope)
  runtime/memory/memory_store.py (append-only store implementation)
  canonical/governance/persistence_construction_rules.md (WQ-118 — construction admissibility)

---

## Purpose

Define when and how accumulated memory events are compressed into summary events
so that long sessions and large persistent stores do not degrade load time, context
window utilization, or retrieval accuracy. Compression must preserve the append-only
invariant: original events are never deleted or rewritten.

---

## S1 — Compression Trigger

A compression pass is eligible when **any** of the following thresholds are met,
evaluated against the uncompressed event population in the store:

| Condition | Threshold | Rationale |
|---|---|---|
| Uncompressed event count | >= 200 | Linear scan of _store at init becomes measurable |
| Uncompressed byte size (JSONL) | >= 500 KB | File I/O and JSON parse cost at _load_store() |
| Oldest uncompressed event age | >= 30 days | Stale events carry diminishing retrieval value |

**Measurement constraint:** All three conditions are evaluable with a single pass
over `_store` (count = len, byte size = sum of serialized lengths, age = compare
oldest `when` to now). No external system call or disk stat required.

**Uncompressed event** means any event where `compression_marker` is absent or null.
Events that already carry `compression_marker: "summary"` are excluded from
compression input.

---

## S2 — Summarization Unit

### 2.1 — Compression Window

Events are grouped into compression windows by calendar day (UTC), keyed on the
`when` field truncated to date. Each window produces exactly one summary event.

A window is eligible for compression only if:
- It contains >= 5 uncompressed events
- The most recent event in the window is older than 24 hours (never compress today)

### 2.2 — Preserved Fields (Verbatim)

The following fields are carried forward verbatim from the source events into the
summary event:

| Field | Preservation rule |
|---|---|
| `who` | Union of all `who` lists across source events (deduplicated, sorted) |
| `when` | ISO 8601 timestamp of the **earliest** event in the window |
| `where` | Deduplicated list of all `where` values, joined with ` ; ` |

### 2.3 — Collapsed Fields (Summarized)

| Field | Collapse rule |
|---|---|
| `what` | Concatenation of unique `what` values, semicolon-delimited, prefixed with `[COMPRESSED {N} events, {date}]` |
| `why` | Single sentence synthesizing the dominant significance across source events. Must not exceed 300 characters. |
| `how` | Deduplicated list of execution paths, joined with ` ; ` |

### 2.4 — Summary Event Shape

```yaml
memory_event:
  what: "[COMPRESSED 12 events, 2026-03-15] first what; second what; ..."
  when: "2026-03-15T00:12:34+00:00"   # earliest event timestamp
  why: "Summarized significance across 12 state shifts in runtime/memory"
  who: ["agent-a", "agent-b"]          # union of all who lists
  where: "runtime/memory ; runtime/router"
  how: "append() ; session_end_hook()"
  compression_marker: "summary"
  compressed_range:
    start: "2026-03-15T00:12:34+00:00"
    end: "2026-03-15T23:58:01+00:00"
    source_count: 12
```

### 2.5 — Conformance Note

The summary event uses the six canonical fields (what, when, why, who, where, how)
plus two new fields: `compression_marker` and `compressed_range`. See S5 for schema
impact assessment.

---

## S3 — Append-Only Preservation

### 3.1 — Immutability of Source Events

Original events that were inputs to a compression pass are **never** deleted,
modified, or rewritten. They remain in `_STORE_FILE` (Tier 3 JSONL) exactly as
originally appended.

### 3.2 — Summary as New Event

The compressed summary is a new event appended to the store via the standard
`append()` path. It carries `compression_marker: "summary"` to identify it as
a compression product. It is subject to the same construction gate validation
as any other memory event.

### 3.3 — Retrieval Preference

When both a summary event and its source events exist for the same time range:

- **Tier 2 injection** (`read_all`): Prefers summary events. Source events within
  a compressed range are excluded from the injection window. The summary event
  takes their slot.
- **`get_all_events()`**: Returns all events including both summaries and sources.
  Consumers of the full event list must handle both forms.
- **`/memory` operator surface**: Displays summary events. Source events within
  compressed ranges are available via a `--full` flag (future implementation).

### 3.4 — Filtering Mechanism

`read_all()` applies a post-load filter: for any time range covered by a summary
event, individual source events in that range are excluded from the return set.
This is a read-path filter, not a write-path mutation. The underlying `_store`
list is unchanged.

---

## S4 — Retrieval Contract

### 4.1 — Query Equivalence

Post-compression, queries against the following dimensions must return equivalent
results to pre-compression queries:

| Dimension | Equivalence guarantee |
|---|---|
| `who` | Union preservation ensures all agents are discoverable |
| `where` | Deduplicated join preserves all system areas |
| `when` | Earliest timestamp preserves temporal ordering; `compressed_range` preserves span |
| `how` | Deduplicated join preserves all execution paths |
| `what` | Concatenated values preserve all observable events (order may differ) |
| `why` | Synthesized summary preserves dominant significance (detail loss accepted) |

### 4.2 — Accepted Degradation

- `why` field loses per-event granularity. This is acceptable because `why` carries
  significance, not mechanics -- the synthesized summary retains the dominant signal.
- Temporal ordering within a compressed window is lost for individual events. The
  `compressed_range.start` and `compressed_range.end` preserve the span.

### 4.3 — No Silent Data Loss

Every `what` value from every source event appears in the summary's `what` field.
If the concatenated `what` exceeds 2000 characters, it is truncated with a
`[...N more]` suffix indicating how many values were omitted. The `source_count`
in `compressed_range` always reflects the true count.

---

## S5 — Schema Impact Assessment

### 5.1 — New Fields Required

The summary event introduces two fields not present in `memory_event_schema.md`:

| Field | Type | Required | Purpose |
|---|---|---|---|
| `compression_marker` | `str` | No (null for normal events) | Identifies event as a compression product. Only valid value: `"summary"` |
| `compressed_range` | `object` | No (null for normal events) | Temporal span and source count of compressed window |
| `compressed_range.start` | `str` (ISO 8601) | Yes (when compressed_range present) | Earliest source event timestamp |
| `compressed_range.end` | `str` (ISO 8601) | Yes (when compressed_range present) | Latest source event timestamp |
| `compressed_range.source_count` | `int` | Yes (when compressed_range present) | Number of source events compressed |

**These fields are OPTIONAL on the base schema.** Normal (non-compressed) events
do not carry them. This is an additive, backward-compatible change.

### 5.2 — Schema Change Required: YES

`canonical/schemas/memory_event_schema.md` must be updated to:
1. Add `compression_marker` as an optional field with allowed value `"summary"` or null.
2. Add `compressed_range` as an optional object field with the sub-fields above.
3. Add a note that these fields are reserved for the compression system and must
   not be set by normal event creation paths.

### 5.3 — Construction Gate Impact

`runtime/admissibility/construction_gates.py` (`MemoryEventConstructionGate`) must
be updated to:
- Accept (not reject) events carrying the new optional fields.
- Validate that if `compression_marker` is present, `compressed_range` must also
  be present, and vice versa.
- Validate `compressed_range` sub-field types when present.

### 5.4 — Tier Definition Interactions

- **Tier 1**: `_store` will contain both normal and summary events. No structural change.
- **Tier 2**: `read_all()` filtering logic is new behavior (S3.4). Tier 2 injection
  benefits from compression (fewer events, denser signal).
- **Tier 3**: JSONL file grows by one summary line per compressed window. Net growth
  rate decreases because future compression passes skip already-compressed events.
- **Tier 4**: No interaction. Persistent context (facts) is a separate system with
  its own supersession model. Compression does not apply to Tier 4.

---

## S6 — Engineering Implementation Spec

### 6.1 — Function Interface

```
compress_session(
    store: list[dict],           # full _store contents
    *,
    now: datetime | None = None, # injectable clock for testing
) -> list[dict]
    """
    Scan the store for compressible windows. Return a list of summary events
    to be appended. Does NOT mutate the input store. Does NOT append events.
    Caller is responsible for appending returned summaries via append().

    Returns empty list if no windows are eligible.
    """
```

**Module location:** `runtime/memory/compression.py` (new module).

**Pure function:** `compress_session` is a pure computation. It reads the store,
identifies eligible windows, builds summary events, and returns them. Side effects
(appending to store, writing to disk) are the caller's responsibility.

### 6.2 — Lifecycle Integration

Compression is invoked at two points:

1. **Session end** — after the session-end extraction pipeline (WQ-073) completes,
   before process exit. Called from the same hook that triggers Tier 4 extraction.

2. **Session start** — after `_load_store()` completes, before the first turn is
   processed. This catches stores that grew large between sessions without a clean
   shutdown.

At both points, the caller:
1. Calls `compress_session(_store)`.
2. For each returned summary event, calls `append(event)`.
3. Rebuilds any read-path caches if they exist.

### 6.3 — Test Specifications

| Test ID | Description | Assertion |
|---|---|---|
| T-201-01 | Store with < 200 events, no window eligible | `compress_session` returns empty list |
| T-201-02 | Store with 200+ events, single day window with 5+ events older than 24h | Returns exactly 1 summary event |
| T-201-03 | Summary event carries all required fields | `compression_marker == "summary"`, `compressed_range` present with valid sub-fields |
| T-201-04 | Summary `who` is union of source `who` lists | Deduplicated, sorted |
| T-201-05 | Summary `where` contains all source `where` values | Semicolon-joined, deduplicated |
| T-201-06 | Summary `what` is prefixed with `[COMPRESSED N events, date]` | Prefix matches source count and date |
| T-201-07 | Summary `why` does not exceed 300 characters | len(summary["why"]) <= 300 |
| T-201-08 | Events from today are never compressed | Window with most recent event < 24h old is skipped |
| T-201-09 | Already-compressed events are excluded from compression input | Summary events in store are not re-compressed |
| T-201-10 | `read_all` with summary present excludes source events in compressed range | Return set contains summary, not sources |
| T-201-11 | `get_all_events` returns both summaries and sources | Full store contents preserved |
| T-201-12 | `what` field truncation at 2000 chars includes `[...N more]` suffix | Concatenation exceeding limit is truncated correctly |
| T-201-13 | Byte-size trigger fires at >= 500 KB | Store under 500 KB with < 200 events but large payloads triggers compression |
| T-201-14 | Age trigger fires at >= 30 days | Store with < 200 events but events older than 30 days triggers compression |
| T-201-15 | Append-only invariant | Source events remain in `_store` and `_STORE_FILE` after compression |

---

## Hard Constraints

- Append-only is non-negotiable. No deletion, no rewrite, no compaction of the JSONL file.
- Schema changes to `memory_event_schema.md` require a separate WQ item for approval.
- Construction gate changes require corresponding test updates in `test_construction_gates.py`.
- Compression must never run on events from the current calendar day (UTC).
- The `compress_session` function must be pure (no side effects).
- Summary `why` field synthesis is a string operation, not an LLM call.
