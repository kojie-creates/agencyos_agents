---
authority: derived
source: raw/prototype_architecture.md
last_updated: 2026-04-05
---

# InnerLight — First Prototype Architecture

**Goal:** Behavioral test rig. Not the product. Not the UI. Not the plugin.
Single question it answers: **can the engine behave correctly?**

---

## Governing Principle

One mind. One transcript. One artifact. External harness.

The engine produces behavior. The harness judges behavior. Nothing shared between those two processes during a run.

---

## Stack

```
Layer 4 — Fixtures
Layer 3 — Harness (judgment, scoring, outcome classification)
Layer 2 — Engine (posture selection, turn execution, artifact emission)
Layer 1 — Context Packet (assembled pre-session, injected once)
```

---

## Key Constraints

- Engine receives context packet once at session start — no mid-session retrieval
- Harness is external; it cannot influence engine behavior during a run
- Artifacts are emitted at session end, not during

See `raw/prototype_architecture.md` for full stack definition.
