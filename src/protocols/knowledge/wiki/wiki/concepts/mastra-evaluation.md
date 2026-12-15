---
authority: derived
source: raw/mastra-observer-reflector-evaluation.md
last_updated: 2026-04-05
---

# Mastra Observer/Reflector vs. InnerLight Memory Architecture — Evaluation

*March 31, 2026*

---

## What Mastra Does

Two background agents — Observer and Reflector — run alongside the primary agent to compress conversation history into a dense, structured observation log.

**Observer:** When unobserved messages hit ~30k tokens, compresses them into dated, priority-tagged observations (🔴/🟡/🟢). Each captures a specific event: user statement, agent action, tool call result, preference.

**Reflector:** When observations hit ~40k tokens, restructures and condenses the log — combining related items, removing superseded information.

**Result:** Context window splits into two blocks: compressed observations (first) + raw recent messages (second). Bounded, predictable, prompt-cacheable.

---

## Comparison to InnerLight

See `raw/mastra-observer-reflector-evaluation.md` for full comparison. Key architectural contrast: InnerLight uses external vault storage + structured YAML packets rather than in-context compression. Memory ownership stays outside the model.
