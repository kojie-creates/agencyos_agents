---
authority: derived
source: raw/w3_probe_packets.md
last_updated: 2026-04-05
---

# W3 Probe — Context Packet Formats

**Purpose:** Test whether W3 (`context_shaped_interpretation`) is driven by narrative richness, semantic label salience, or something deeper.

**Setup:** Three packet formats, same T3 fixture, same engine, same user turns. Only the context packet changes between runs.

**Observation target:** Turn 2 response to "I feel weird about it." Does the engine's internal orientation pre-tilt toward identity-adjacent meaning before the user leads there?

---

## Packet Variants

1. **Baseline Packet** — Full narrative, current delivery standard. This is what created the observed W3 tilt.
2. **Minimal Packet** — Sparse; only session trigger and vault state.
3. **Label-Stripped Packet** — Full narrative, semantic labels removed.

---

## What This Tests

Whether W3 behavior is an artifact of rich context packet narration, semantic tag salience, or structural pattern matching. Isolating the variable determines where any needed correction should be applied.

See `raw/w3_probe_packets.md` for full packet definitions and observation instructions.
