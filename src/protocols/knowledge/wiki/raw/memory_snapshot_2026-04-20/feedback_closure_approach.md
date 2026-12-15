---
name: Ticket closure approach
description: How to close tickets — call TicketingClient.update_ticket(wq_id, status="closed") on Supabase; do not write to work_queue.json
type: feedback
originSessionId: 05ef6322-e01b-4b30-b85f-7b5ce23144cc
---
Close tickets by calling `client.update_ticket(wq_id, status="closed", closed_at=<ts>)` via `tools.ticketing.default_client()`. Do NOT update `status: "closed"` in `team/work_queue.json` (deprecated).

**Why:** Supabase is the sole source of truth as of 2026-04-17. Per-row writes avoid the concurrent-instance merge conflicts that motivated the earlier Notion-only rule.

**How to apply:** When a ticket completes the full lifecycle (Product Steward final closure), call `update_ticket` with `status="closed"` and a `closed_at` timestamp. Routing transitions (stage/current_owner changes) go through `update_ticket` as well; handoff packets go to the `handoffs` table via `record_handoff`.
