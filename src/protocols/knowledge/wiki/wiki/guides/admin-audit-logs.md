# Admin Audit Logs

## What this is
A table of all access and system events across the OBEXGATE deployment, with date filters and the ability to export a full audit bundle. This screen is for super-administrators only.

## How to get here
Click **Admin Audit Logs** in the left navigation menu. Only visible to accounts with the super-administrator role.

## Key terms explained

- **Access log** — A record of every time a user or system accessed the API, including what they did and whether it succeeded.
- **Outcome** — Whether the access attempt was allowed or denied.
- **Audit bundle** — A downloadable zip file containing all compliance evidence, suitable for submitting to an auditor or regulator.
- **Offset / pagination** — Because there can be many thousands of log entries, the table shows up to 100 at a time. Use the navigation controls to see more.

## Steps

### Viewing logs

1. **Log table** — Each row is one access event. Columns include:
   - Timestamp — when the event occurred
   - Actor — who or what made the request (user ID or system identifier)
   - Action — what was attempted (e.g. "GET /api/workflows", "POST /api/evf/sessions")
   - Outcome — whether it was allowed or denied
   - Details — additional context if available

2. **Refresh button** — Reloads the log entries.

### Filtering logs

3. **Start Date field** — Enter a date to show only events from that date onwards. Click the field to use a date picker.

4. **End Date field** — Enter a date to show only events up to and including that date.

5. **Outcome filter dropdown** — Show only "allowed" events, only "denied" events, or all events.

6. **Apply Filters button** — Reloads the table with the selected filters applied.

### Exporting the audit bundle

7. **Download Audit Bundle button** (download icon) — Downloads a zip file of all compliance audit records. The button label changes to "Preparing..." while the file is being created. The download begins automatically when ready.

### Navigating pages

8. **Next / Previous buttons** — Move between pages of log entries (100 per page).

## What the statuses mean

| Outcome value | Meaning |
|---|---|
| allowed | The request was permitted and completed. |
| denied | The request was blocked (e.g. insufficient permissions, compliance violation). |

## If something goes wrong

**"API key not available" error**
You must have an API key configured. Go to the Roles page and ensure your API key is set in the API Key section.

**Table is empty after applying filters**
No events match the selected filters. Try widening the date range or removing the outcome filter.

**Audit bundle download fails**
Check your internet connection. If the problem persists, contact your system administrator. The bundle may be too large — try filtering to a shorter date range first.

**You cannot access this page**
This page requires the super-administrator role. Contact your system administrator if you believe you should have access.
