# Trace

## What this is
A detailed timeline of every event in a single AI decision — showing exactly what happened, in what order, and why, so you can understand or audit any specific decision your AI system made.

## How to get here
- Click **Trace** in the left navigation menu and enter a Trace ID or turn number.
- Click "Go to Trace" from an event on the Governance activity feed (this brings you directly to the relevant trace).

## Key terms explained

- **Trace** — The complete recorded history of a single AI decision "turn". Every step the system took, every rule it checked, every input and output.
- **Trace ID** — A unique identifier for one trace (e.g. `trace-abc123`). You can find these on the Governance page.
- **Turn number** — A sequential number assigned to each decision turn. Alternatively used to look up a specific trace.
- **Event** — A single step within the trace timeline (e.g. "Rule checked", "Decision made", "Override triggered").
- **Provenance** — Where a piece of data came from and how it was processed — the chain of custody for information.

## Steps

### Landing without a trace selected

1. **Empty state screen** — If you arrive at the Trace page without a specific trace, you see a message saying "No trace selected" and a description of how to get here.

2. **Go to Risk Activity button** — Takes you to the Governance page where you can find traces linked to governance events.

### Viewing a specific trace

3. **Page title and description** — Confirms you are viewing a specific trace.

4. **Trace ID / Turn number** — Shown at the top of the trace. Useful to quote when discussing the decision with your team or auditors.

5. **Timeline of events** — A vertical list of events in chronological order. Each event shows:
   - Timestamp — when the event occurred
   - Event type — what kind of event this was (e.g. input received, rule evaluated, decision output)
   - Description — a plain-English summary of what happened at this step
   - Additional detail (if any) — data values, rule names, or flags involved

6. **Navigation arrows** — If there are multiple traces (e.g. for sequential decisions), left and right arrows may appear to move to the previous or next trace.

7. **Back to Governance link** — Returns to the Governance page.

## If something goes wrong

**"No trace selected" message**
You navigated to the Trace page directly without a trace ID. Go to the Governance page, find an event, and click "Go to Trace" on that event.

**"Failed to load trace" error**
The trace could not be retrieved. The Trace ID or turn number may be incorrect, or the trace may have been archived. Try refreshing. If the problem persists, contact your administrator with the trace ID.

**Trace shows but events are empty**
The trace record exists but contains no events. This can happen if the trace was captured before detailed event logging was enabled. Contact your administrator.
