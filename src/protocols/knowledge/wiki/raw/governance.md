# Governance

## What this is
A live activity feed showing every governance event in your organisation — blocked actions, override requests, approvals, and rejections — with filters and a demo mode for testing.

## How to get here
Click **Governance** in the left navigation menu.

## Key terms explained

- **Activity entry** — A single governance event, such as "an override was requested for workflow X" or "an action was blocked".
- **Override** — A request to allow an action that was blocked by the compliance engine. Overrides must be approved by an authorised person.
- **Enforcement mode** — Whether the system is currently blocking non-compliant actions (ENFORCE) or just recording them (OBSERVER).
- **Demo scenario** — A pre-built test case you can trigger to see how the system responds to a known governance problem. Useful for demonstrations and training.
- **Trace** — A detailed step-by-step record of a single decision or event. Clicking a link in an activity entry takes you to the Trace page.

## Steps

### Viewing the activity feed

1. **Activity list** — Each row is a governance event. The most recent events appear at the top.

2. **Expanding an entry** — Click on an entry row to expand it and see more detail (workflow name, who was involved, timestamps, and a link to the full trace).

3. **Entry icons** — A small icon on the left of each entry indicates the event type:
   - Shield with tick (green) — override approved or applied
   - Prohibition sign (red) — override rejected
   - Clock (yellow) — override pending
   - Red shield alert — action blocked

4. **"Go to Trace" link** — Opens the Trace page for this specific event, showing the full decision history.

### Filtering the feed

5. **Start Date / End Date fields** — Enter dates to show only events within a specific period. Click the field to enter a date.

6. **Workflow filter dropdown** — Select a specific workflow to see only events related to it.

7. **User filter dropdown** — Select a specific user to see only events they were involved in.

8. **Refresh button** (spinning arrows) — Reloads the activity feed. The feed also updates automatically every 10 seconds.

### Demo scenarios

9. **Demo Mode toggle** — Enables the demo controls section. Use this only in a testing or demonstration environment — not in production.

10. **Scenario dropdown** — Select which scenario to simulate:
    - *Missing Provenance* — simulates a decision where the source of the data cannot be traced
    - *Assumed Authority* — simulates a decision where a system acted without proper authorisation
    - *Stale Inputs* — simulates a decision based on outdated data

11. **Workflow field** (in demo controls) — Type the name of the workflow you want the simulation to run against.

12. **Actor field** (in demo controls) — Type the name or identifier of the actor (user or system) performing the simulated action.

13. **Simulate button** — Triggers the selected scenario. A confirmation message appears briefly at the top of the screen.

14. **Reset Demo Artifacts button** (red) — Removes all events created by previous simulations. Use this to clean up after a demonstration.

## What the statuses mean

| Entry colour | Icon | Meaning |
|---|---|---|
| Green | Shield + tick | Override was approved or successfully applied. |
| Red | Prohibition circle | Override was rejected. |
| Yellow/orange | Clock | Override is pending — waiting for approval. |
| Orange | Clock | Override expired or was blocked before resolution. |
| Red | Alert shield | An action was blocked by the compliance engine. |

## If something goes wrong

**Activity feed is empty**
No governance events have occurred yet. This is normal for a new installation. You can trigger a demo scenario to create test events.

**Simulate button does nothing or shows an error**
Make sure you have entered a workflow name and actor name, and that Demo Mode is enabled. If the error persists, check that the workflow name matches an existing workflow on the Dashboard.

**"Reset failed" message**
The demo cleanup failed. Try refreshing the page and trying again.

**Feed is not updating**
The feed refreshes automatically every 10 seconds. If it seems stuck, click the Refresh button manually. If problems persist, check your internet connection.
