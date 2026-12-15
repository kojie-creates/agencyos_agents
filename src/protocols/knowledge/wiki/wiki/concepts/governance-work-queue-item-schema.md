---
authority: derived
source: raw/governance--work_queue_item_schema.md
last_updated: 2026-04-07
---

# Work Queue Item Schema (WQ-119)

## Overview

Defines the canonical schema for `work_queue` items with explicit structural gates preventing ungrounded, speculative, or source-less work from reaching `status: open`. Incomplete items are structurally prevented from becoming executable.

**Canonical source:** `canonical/governance/work_queue_item_schema.md`

## Required Fields

All fields required. Incomplete items cannot be constructed with `status: open`.

- `wq_id` — stable unique identifier (format: `WQ-NNN`)
- `title` — non-empty descriptive title
- `status` — `open | in_progress | closed | blocked`
- `owner` — recognized role identifier
- `success_criteria` — non-empty list; each criterion grounded to canonical source
- `scope` — explicit scope declaration; unbounded scope is inadmissible
- `source_reference` — at least one `raw/` or `canonical/` file citation
- `created_at` — ISO8601 UTC timestamp
- `authority_context` — bound authority context at admission time

## Admission Gate

A `work_queue_item` may only transition to `status: open` after passing the queue admissibility check (WQ-114). Items that fail the check do not exist as open items — they are either rejected (not created) or remain in a draft state with no execution eligibility.

## Relations

- Formation governed by: WQ-116 §3.3 (Formation-Time Admissibility Contract)
- Upstream enforcement: WQ-114 (Queue Admissibility Contract)
- Foundational: WQ-111 (Extended Admissibility Invariant)
- Item selection and status: `queue_rules.md`
