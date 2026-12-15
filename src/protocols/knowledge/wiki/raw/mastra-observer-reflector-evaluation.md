# Mastra Observer/Reflector vs. InnerLight Memory Architecture — Evaluation

*March 31, 2026 · Action item from morning briefing*

---

## What Mastra Does

Mastra's Observational Memory (OM) uses two background agents — Observer and Reflector — that run alongside the primary agent to compress conversation history into a dense, structured observation log.

**Observer:** When unobserved messages hit ~30k tokens, it compresses them into dated, priority-tagged observations (🔴 high / 🟡 medium / 🟢 low). Each observation captures a specific event: a user statement, an agent action, a tool call result, a preference.

**Reflector:** When observations hit ~40k tokens, it restructures and condenses the log — combining related items, reflecting on patterns, removing superseded information.

**Result:** The context window splits into two blocks: compressed observations (first) and raw recent messages (second). This stays bounded, predictable, and prompt-cacheable.

**Performance:** 94.87% on LongMemEval (gpt-5-mini), 84.23% (gpt-4o). Beats the oracle baseline by 2 points. 3–6x compression on text, 5–40x on tool-heavy workloads. Enables 4–10x cost reduction via prompt caching.

---

## How InnerLight's Memory Works (Current)

InnerLight's architecture is fundamentally different. The engine is stateless — zero persistence between turns, zero mid-session retrieval. Memory lives entirely in the user's vault (Obsidian), external to the guidance engine.

**Pre-session:** The plugin assembles a `context_packet` containing recent reflections, open threads, recent decisions, and pattern signals — all structured YAML, all traceable to prior session artifacts.

**During session:** The engine receives only the context packet (injected once at session start) and the current user turn. No vault queries mid-cycle. No background agents.

**Post-session:** The engine emits a structured `session_artifact` — a YAML block containing reflection summary, depth state, decision, next step, tags, and thread links. This becomes the memory record.

**Compression approach:** Not algorithmic compression — structured summarization. Depth states (`surface_recognition` → `root_cause_identified` → `settling` → `integration` → `momentum`) abstract patterns while preserving causality. Pattern signals track frequency and trend, not raw events.

---

## Structural Comparison

| Dimension | Mastra OM | InnerLight |
|---|---|---|
| **Where memory lives** | Inside the agent's context window | External vault (Obsidian) |
| **Compression mechanism** | Background Observer/Reflector agents | Structured artifact summarization |
| **When compression runs** | Continuously during session (at token thresholds) | Post-session only (artifact emission) |
| **What gets compressed** | Raw conversation + tool outputs | Session transcript → artifact YAML |
| **Semantic classification** | Priority emojis (🔴🟡🟢) | Depth states + semantic event types |
| **Context assembly** | Observations + recent raw messages | Context packet injected at session start |
| **Mid-session retrieval** | No (observations already in context) | No (by design — engine isolation) |
| **Temporal model** | Three-date model (observation, reference, relative) | Session date + thread last-touched |
| **Pattern detection** | Reflector combines related observations | Plugin tracks pattern frequency + trend |
| **Traceability** | Observations → source messages | Artifacts → user inputs (enforced) |
| **Boundary enforcement** | None (agent and memory are unified) | Strict (engine/plugin/harness separation) |

---

## What's Architecturally Adjacent

Mastra's Observer/Reflector pattern and InnerLight's session-to-memory pipeline solve the same core problem: **how to carry forward what matters from past interactions without drowning in raw history.**

The Observer agent is conceptually similar to InnerLight's harness layer — both watch the conversation and extract structured signal from raw turns. The Reflector is analogous to InnerLight's pattern compression in the plugin layer — both consolidate, deduplicate, and prune.

The three-date temporal model (observation date, referenced date, relative date) is a genuine innovation that InnerLight doesn't currently replicate. InnerLight tracks session dates and thread last-touched, but doesn't separate "when was this observed" from "when did the referenced event happen" — a distinction that matters for temporal reasoning about personal growth.

---

## What Doesn't Transfer

**1. Continuous in-session compression breaks engine isolation.**
InnerLight's core architectural constraint is that the engine operates in isolation — no background processes, no mid-session memory writes, no side-channel agents. Mastra's Observer runs continuously alongside the main agent. Adopting this pattern would violate the engine/plugin/harness separation that makes InnerLight's behavioral testing possible.

**2. Priority tagging is too shallow for personal clarity.**
Mastra's 🔴🟡🟢 priority system works for task-oriented agents (customer support, coding assistants) where urgency is the key dimension. InnerLight's depth vocabulary (`surface_recognition` through `momentum`) captures something fundamentally different: the quality of a person's self-understanding. You can't priority-tag a moment of integration.

**3. Compression-for-cost isn't the right objective.**
Mastra optimizes for bounded context windows and prompt caching — cost and latency at scale. InnerLight optimizes for summarization fidelity — every compressed record must preserve causality and specificity. These are different optimization targets. Lossy compression that saves tokens but drops the "because" from a causal insight would be a regression.

**4. Unified agent/memory architecture conflicts with trust boundaries.**
Mastra treats the Observer and Reflector as the agent's "subconscious mind." InnerLight explicitly rejects this framing — the engine does not have a subconscious. Memory is external, auditable, user-owned. Merging memory management into the agent would blur the trust boundary that defines what InnerLight is.

---

## What IS Worth Adopting

**1. Three-date temporal model — YES.**
Separating observation-date, reference-date, and relative-date is a clean improvement to InnerLight's context packets. Currently, `recent_reflections` carry only a session date. Adding a "referenced date" (when did the underlying event happen?) and preserving the temporal distance would improve the engine's ability to reason about pattern timelines without violating isolation constraints. This can be implemented in the plugin's context assembly layer without touching the engine.

**2. Configurable compression thresholds — MAYBE.**
Mastra's token-threshold triggers (30k Observer, 40k Reflector) are a useful design pattern for InnerLight's plugin layer. As vault history grows, the plugin will need rules for how many reflections, threads, and patterns to include in context packets. Threshold-based assembly (rather than fixed-count) could keep context packets right-sized as user history deepens.

**3. Observation-level granularity — WORTH EXPLORING.**
InnerLight's current artifact is one structured block per session. Mastra's observation log is many small dated entries per session. For sessions that cover multiple threads or topics, per-observation granularity could improve future retrieval precision. This could be explored as a sub-artifact structure within the existing session artifact — not as a replacement, but as optional detail.

---

## Verdict

Mastra's Observer/Reflector is a well-engineered solution for a different problem. It optimizes for long-running, cost-sensitive, task-oriented agents that need to carry context across many sessions without blowing up the context window.

InnerLight optimizes for something else: structured self-reflection where every output is traceable, the engine has no hidden state, and cognitive ownership stays with the user. These constraints are not optional — they're the product.

**Adopt:** The three-date temporal model in context packets.
**Evaluate further:** Threshold-based context assembly and sub-artifact observation granularity.
**Do not adopt:** Continuous in-session compression, priority tagging, or unified agent/memory architecture.

The 3–6x compression ratio is impressive but irrelevant to InnerLight's current scale. When vault history reaches hundreds of sessions, compression will matter — but the right approach is smarter context assembly at the plugin layer, not background agents inside the engine.

---

*This evaluation should be revisited when InnerLight moves from prototype to production plugin, at which point context packet sizing will become a real constraint.*
