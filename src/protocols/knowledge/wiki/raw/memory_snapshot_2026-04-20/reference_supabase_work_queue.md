---
name: Supabase work queue
description: Supabase project and schema for the ticketing work queue (active source of truth as of 2026-04-17)
type: reference
originSessionId: 05ef6322-e01b-4b30-b85f-7b5ce23144cc
---
## Active — Supabase `tickets` (source of truth as of 2026-04-17)

- **Project URL:** loaded from `.env` as `SUPABASE_URL` (resolves to the Orin Supabase project)
- **Service key:** `.env` `SUPABASE_SERVICE_KEY` (service_role; keep out of logs/chat)
- **Schema:** `tools/ticketing/schema.sql`
- **Tables:**
  - `tickets` (pk `wq_id` text): title, description, priority, stage, status, current_owner, timestamps, metadata jsonb
  - `ticket_notes`: id, wq_id, author, kind, body, attachments, created_at
  - `handoffs`: id, wq_id, from_stage, to_stage, from_owner, to_owner, packet jsonb, created_at, created_by
  - `ticket_links`: from_id, to_id, kind (PK composite)
  - `import_anomalies`: audit trail from migration
- **Python client:** `tools.ticketing.default_client()` → `TicketingClient` with methods `get_ticket`, `query_tickets`, `create_ticket`, `update_ticket`, `append_note`, `list_notes`, `record_handoff`, `list_handoffs`, `add_link`, `delete_link`, `list_links`, `get_ticket_full`
- **Ad-hoc / analytical queries:** use Supabase MCP (`mcp__supabase__execute_sql`) for read-only SQL

## Legacy — Notion "Innerlight Full Governance tickets" (frozen 2026-04-17)

- DB ID: `3424eebe-a4c1-802c-860a-faefa71e6627`
- Do not read or write. Historical snapshots in `team/notion_full_governance.json` and `team/notion/notion_work.json` are reference-only.
