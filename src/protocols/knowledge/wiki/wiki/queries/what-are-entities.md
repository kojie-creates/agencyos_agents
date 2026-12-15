---
authority: derived
type: query-output
date: 2026-04-05
question: What are entities?
sources:
  - wiki/index.md
  - wiki/concepts/innerlight-os-whitepaper.md
---

## Definition

Entities are named, distinct things that appear across multiple sources — people, systems, products, components — that deserve their own page because they show up repeatedly and have relationships to other things.

In this wiki, entities live in `wiki/entities/`. A concept page explains an idea (e.g. "execution boundary"). An entity page covers a named thing (e.g. "HostRouter", "work_queue.md").

## Current State

`wiki/entities/` is currently empty. The initial ingest produced concept pages grouped by source folder, but did not break out individual named entities. That happens naturally as sources are ingested and the same named thing appears across multiple pages.

## Candidates from Existing Content

These named things appear across multiple wiki pages and qualify for entity pages:

- **Orin Blade** — the named identity of InnerLight (`identity--IDENTITY.md`, `identity--SOUL.md`)
- **HostRouter** — the core routing class in the runtime
- **work_queue.md** — the single authority for work item selection
- **Product Steward / Architect / Engineering / QA Tester / RTK** — the named roles in the execution chain
- **Claude / GPT / Grok** — the three supported host adapters

## When to Create an Entity Page

Create one when a named thing:
- Appears in three or more wiki pages
- Has attributes, relationships, and a lifecycle worth tracking
- Would be confusing if described inline on every page that references it
