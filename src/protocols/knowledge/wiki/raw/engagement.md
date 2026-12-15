# Regulatory Engagement

## What this is

A read-only table of open regulator engagements — inquiries, audit challenges, and compliance disputes that have been auto-opened by the compliance orchestrator when a blocking governance outcome occurs. Each engagement represents an active interaction with a regulatory body that requires tracking.

The surface is populated by the PRISM engagement-state block at `runtime/prism/api/engagement_state/build_engagement_state_block()`.

## How to get here

Click **Engagement** in the left navigation menu.

## Key terms explained

- **Engagement** — An open interaction with a regulator: an inquiry received, an audit in progress, or a compliance dispute that has been raised.
- **Regulator** — The regulatory body or authority involved (e.g. ICO, CNIL, EU AI Office).
- **Engagement type** — The category of interaction (e.g. "inquiry", "audit", "dispute").
- **Status** — Current state of the engagement (e.g. "open", "awaiting_response", "escalated").
- **Auto-opened** — Engagements are created automatically by the compliance orchestrator when a blocking outcome occurs, not manually.

## Steps

### View open engagements

1. Open the **Engagement** page. A summary bar shows the total number of engagements and a breakdown by status.

2. Below the summary, a table lists all open engagements with columns:
   - **ID** — the unique engagement identifier (monospace font)
   - **Type** — the category of engagement (e.g. inquiry, audit, dispute)
   - **Status** — current state
   - **Regulator** — the regulatory body
   - **Subject** — a short description of what the engagement concerns

3. If there are no open engagements, the page shows "No open engagements." and an empty table.

### Understand the data source

The engagement list is fetched from `/api/engagement/list`. Data is read-only — engagements cannot be created, edited, or closed from this screen. They are auto-opened by the compliance orchestrator and closed through regulatory workflow processes.

## If something goes wrong

**Page shows "Loading…" indefinitely**
The API endpoint may be down. Check that the PRISM engagement-state service is running. Refresh the page.

**Error message displayed**
The API returned an error. Note the error text and contact your administrator.

**Expected engagement not appearing**
Engagements are created automatically only on blocking compliance outcomes. If the outcome was not blocking, no engagement is opened. Verify the compliance decision that you expect to have triggered the engagement.
