# Notion Mirror Corruption Notice

**Date:** 2026-04-16
**Affected file:** `team/notion_full_governance.json`
**Status:** ⚠ DO NOT USE FOR ROUTING, STATUS, OR OWNER QUERIES
**Authoritative source:** Notion database `3424eebe-a4c1-802c-860a-faefa71e6627` ("Innerlight Full Governance tickets") — query it directly.

## What is wrong with the mirror

`team/notion_full_governance.json` is a 539 KB JSON snapshot derived from a CSV export of the Notion work-queue database. The CSV export did not escape newlines inside quoted multi-line cells. As a result, single logical rows were split into multiple JSON records, and field values bled across rows.

Observable symptoms in the mirror:

- **~111 phantom "title-only" rows** with no `wq_id`, no `primary_owner`, no canonical fields. Their titles are actually lifecycle comment lines (`"QA Tester (2026-04-14): Validation PASS..."`, `"Runtime Truth Keeper: PRE-SATISFIED..."`, `"Product Steward (2026-04-14): Closed..."`). These are NOT separate tickets in Notion — they are content lines from the `notes` / `evidence_required` fields of real tickets.
- **~64 rows with free-text status** values (`"Replay validation logs"`, `"created_at ISO8601"`, `"inspection_log"`, `"EscalationAction"`, etc.). These are fragments of adjacent multi-line cells, not real status values.
- **Owner-casing drift** (`engineering` / `architect` instead of canonical `Engineering` / `Architect`) that does NOT exist in live Notion. Live ticket pages use canonical casing.
- **Stale statuses.** Confirmed drift as of 2026-04-16:
  - `WQ-UNI-245` — mirror says `closed`; live Notion says `architect_review`
  - `WQ-UNI-228` — mirror says `closed`; live Notion says `engineering` (reopened by Truth Keeper with reason: "no NVDA/VoiceOver tests, no ARIA live regions evidence. Original closure violated status_integrity")

## What this means for anything reading the mirror

Any code, agent, or query that treats `notion_full_governance.json` as ground truth for:

- status counts / distribution
- owner distribution
- which tickets are closed vs open
- routing decisions
- lifecycle enforcement checks

…will produce wrong answers. It WILL miss tickets Truth Keeper has reopened. It WILL over-count corruption. It WILL report owner-casing problems that aren't real.

## Correct usage

- **Routing, status, closure checks:** query live Notion. Use `mcp__claude_ai_Notion__notion-search` with `data_source_url=collection://3424eebe-a4c1-8089-a676-000bfb569057` to list and filter; use `notion-fetch` to read a single page.
- **Bulk analytical snapshots over time:** the mirror is acceptable if you treat it as a specific-point-in-time export, cross-checked against live Notion for anything acted upon.

## Lifecycle evidence location caveat

Lifecycle artefacts (Product Steward handoff, Architect design, Engineering diff, QA verdict, Truth Keeper clearance, Product Steward closure) are stored **inconsistently** on live ticket pages:

- Some tickets (e.g. `WQ-UNI-090`, `WQ-UNI-112`) have full lifecycle recorded in the **page body**.
- Other tickets (e.g. `WQ-UNI-030`, `WQ-UNI-054`) have full lifecycle recorded in the `notes` property as a single multi-line string (this is what the mirror mangled).
- Some older tickets (early `WQ-UNI-001..030` and flagged outliers like `WQ-UNI-100`, `WQ-UNI-235`) have neither — genuine evidence gaps.

When auditing a ticket, read **both** the page body AND the `notes` property before concluding evidence is missing.

## Remediation

- `notion_full_governance.json` stays on disk (historical snapshot) but with this notice as its flag.
- Code paths reading it for routing decisions are being removed (tracked separately).
- Notion DB schema hardening is being proposed separately (strict-SELECT on `status` and `primary_owner`).
- The mirror should only ever be regenerated via an export mechanism that properly handles newlines inside quoted cells (JSON export, not CSV).
