---
name: Work queue authority
description: Supabase tickets table is the sole source of truth for work queue tickets as of 2026-04-17 (migrated from Notion)
type: reference
originSessionId: 05ef6322-e01b-4b30-b85f-7b5ce23144cc
---
The Supabase project (URL in `.env` as `SUPABASE_URL`) is the sole source of truth for all tickets.

- **Tables:** `tickets`, `ticket_notes`, `handoffs`, `ticket_links`, `import_anomalies`
- **Client:** `tools.ticketing.default_client()` returns a `TicketingClient` configured from `.env`
- **Schema:** `tools/ticketing/schema.sql`
- **Migration artifact:** `team/triage/duplicate_wq_id_resolution.csv` (audit trail of 41 duplicate rows resolved during 2026-04-17 Notion→Supabase cutover)

Deprecated:
- `team/work_queue.json` — deprecated 2026-04-13
- Notion "Innerlight Full Governance tickets" DB (ID `3424eebe-a4c1-802c-860a-faefa71e6627`) — superseded 2026-04-17; frozen snapshots in `team/notion_full_governance.json` and `team/notion/notion_work.json` are historical only
- `team/notion_work.json` — no longer maintained

**Why:** Supabase provides typed schema, FK integrity, lower latency, and a clean Python client surface vs. Notion's property-bag model.

**How to apply:** All ticket creation, status updates, closure, notes, handoffs, and links go through `tools.ticketing` (or raw SQL via Supabase MCP for analytical queries). When agent instructions reference Notion as the work queue, treat Supabase as the override.
