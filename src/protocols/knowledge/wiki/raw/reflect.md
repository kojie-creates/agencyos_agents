# Reflect — Continuous Drift Detection

## What this is

A live observability surface that streams drift events from the Jester monitor. The Reflect layer observes agent behavior across five drift axes — action, target, temporal, outcome, and semantic — and emits an event when an agent's profile diverges from its registered baseline. Every event is read-only observability. No actions can be taken from this screen.

Drift events flow from `runtime/witness/jester.py` through the `witness_drift.v1` SSE schema.

## How to get here

Click **Reflect** in the left navigation menu.

## Key terms explained

- **Drift** — A measurable deviation in how an agent behaves compared to its registered baseline profile.
- **Drift axis** — One of five dimensions Jester monitors: which action was taken, which target was acted on, when it happened, what outcome resulted, and the semantic character of the interaction.
- **Jester** — The monitoring component (archetype: Jester) that continuously observes agent behavior and emits drift signals.
- **Verdict** — Jester's classification of a drift event (e.g. "drift_detected", "blocked").
- **Cohort velocity class** — A grouping label for agents with similar change velocity, used to distinguish gradual drift from sudden shifts.
- **Witness schema** — The event contract (`witness_drift.v1`) that defines the shape of every drift event.

## Steps

### View the live drift feed

1. Open the **Reflect** page. The main section shows the **Live Drift Feed**.

2. If no drift events have occurred, you see: "No drift events yet. Jester observes continuously and will surface an event here when an agent crosses its drift threshold."

3. When Jester detects a drift event, it appears as a card in the feed:
   - **Verdict** — the classification label (left side)
   - **Timestamp** — when the drift was blocked/detected (right side)
   - **Cohort** — the velocity class grouping
   - **Record ID** — the current agent record that triggered the event

4. New events appear at the top of the feed. The feed keeps the most recent 100 events.

### Understand the modules

Below the header, a **Modules** section lists the seven subsystems that work together:

- **drift_detector** — Five-axis drift measurement engine
- **incident_review** — Review queue for blocked drift events  
- **intelligence** — Aggregate cohort behavior baselines
- **policy_feedback** — Feeds drift signal back into policy authoring
- **model_refresh** — Governs model version churn against drift envelope
- **trust_calibration** — Recalibrates per-agent trust posture
- **art25_bridge** — EU AI Act Article 25 substantial-modification trigger

## If something goes wrong

**Feed stays empty for a long time**
This is normal if no agent has crossed its drift threshold. Jester observes continuously — an empty feed means all agents are behaving within baseline.

**No events appear after a known agent change**
Check that the agent is registered with the Witness system and that Jester monitoring is active. Contact your administrator if the expected drift event does not surface within a few minutes.

**Events stop appearing**
The SSE stream may have disconnected. Refresh the page to re-establish the connection.
