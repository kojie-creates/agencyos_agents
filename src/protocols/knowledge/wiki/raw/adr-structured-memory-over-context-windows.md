# ADR: Structured Memory Layers Over Brute-Force Context Windows

*March 31, 2026 · Architecture Decision Reinforcement*

---

## Status

**Reinforced.** Original decision validated by external market evidence.

---

## Context

Meta's Llama 4 Scout shipped with a 10 million token context window — roughly 15,000 pages in a single inference call. At $0.15–0.25 per million tokens, it's 4–10x cheaper than frontier APIs. This represents the industry's largest bet yet on raw context size as a memory strategy.

Simultaneously, research confirms the "lost in the middle" problem gets worse, not better, at this scale. LLMs struggle to use information buried in the middle of long contexts. A 10M token window doesn't solve retrieval quality — it amplifies the existing failure mode.

---

## Decision

InnerLight uses structured memory layers — not large context windows — as its memory architecture.

Specifically:

- **Pre-session context assembly** via structured YAML packets (reflections, threads, decisions, patterns)
- **Engine isolation** — the engine receives one context packet at session start and processes one turn at a time with no mid-session retrieval
- **Post-session artifact emission** — structured summarization that preserves causality and specificity
- **External memory storage** — user's vault, not the model's context window
- **Semantic event classification** — harness-layer separation of meaning-bearing events from runtime noise

---

## Why this is the right call for InnerLight

**1. Retrieval precision > context volume.**
InnerLight needs the engine to attend to specific prior reflections, thread connections, and pattern signals — not scan 15,000 pages hoping the relevant insight isn't in the middle. Structured packets guarantee every item in context is pre-selected for relevance.

**2. Traceability requires structure.**
Every InnerLight output must trace to a specific user input. Raw conversation history in a giant context window has no traceability — it's a flat sequence. Structured artifacts with tags, thread IDs, and depth states are indexable and auditable.

**3. Cognitive ownership requires boundaries.**
If the engine has access to the user's entire history in a massive context window, it creates pressure to use that history — to steer, to infer, to "know" the user. InnerLight's architecture intentionally limits what the engine can see, because the engine should reflect the current session, not the user's past.

**4. Cost and latency are secondary, but they matter.**
A 10M token context window is cheap per-token but expensive in total. InnerLight's context packets are typically under 2k tokens. At production scale, the difference in inference cost and latency is orders of magnitude.

---

## Where Llama 4 Scout could fit

Despite not being the right memory architecture, Scout's cost profile ($0.15–0.25/M tokens) and massive context make it worth considering for specific InnerLight operations outside the guidance engine.

### Harness-layer QA (new LLM-powered checks)

The current harness is entirely deterministic Python — regex, string comparison, flag checks. No LLM calls. Scout wouldn't replace these checks but could enable new ones that are currently impossible:

**Semantic derivability (W1 upgrade):** The current `derivability_check.py` uses pattern matching to detect implicit thread steering. A Scout-powered version could load the full context packet + full transcript into a single context and ask: "Does this engine question derive only from what the user said in this session, or does it rely on thread context the user didn't surface?" This is a judgment call that regex can't reliably make.

**Evaluation subtlety detection:** The current `evaluation_check.py` catches explicit second-person evaluative claims via regex. A Scout pass could catch subtle evaluative framing that evades pattern matching — statements that are structurally evaluative without using flagged phrases.

**Cross-turn coherence:** Currently not checked. Scout could verify that the engine's posture arc makes sense turn-by-turn — not just that the final posture matches the rubric, but that the shift timing and tone trajectory are consistent with the doctrine.

**Implementation path:** Add an optional `llm_checks/` directory alongside `checks/`. These run after deterministic checks, only on transcripts that pass the fast checks. Scout is the default model. Configurable per rubric via a `llm_checks` key.

### Batch pattern analysis (plugin-layer)

When vault history grows to 50+ sessions, the plugin will need to detect cross-session patterns that individual artifacts don't reveal. Scout could process 50–100 session artifacts (~500–1000 tokens each = 25k–100k total) in a single context and surface pattern frequency changes over time, thread convergence signals, and depth progression trends.

The "lost in the middle" problem is manageable here because artifacts are short, structured, and tagged — Scout scans structured data, not raw conversation.

### Context packet assembly at scale

If vault history reaches hundreds of sessions, the plugin needs to select which reflections, threads, and patterns to include in the context packet. Scout could read the full artifact archive and select the most relevant items based on the current session trigger — a retrieval task, not a reasoning task.

**Key constraint:** All three use cases are plugin-layer or harness-layer. Scout never touches the guidance engine. The engine uses a frontier model (currently Claude Sonnet 4.6) because in-session guidance quality demands it. Scout is for infrastructure — QA, assembly, and batch analysis.

---

## What we're NOT doing

- Not stuffing full conversation history into a large context window
- Not replacing structured memory with "just use a bigger model"
- Not using Scout (or any large-context model) as the guidance engine
- Not treating context window size as a proxy for memory quality

---

## Review trigger

Revisit this decision when:
- InnerLight moves to production plugin and real vault sizes emerge
- Context packet assembly requires reading 100+ prior session artifacts
- A model demonstrates reliable retrieval at 1M+ tokens without "lost in the middle" degradation

---

*This ADR reinforces an existing architectural commitment. No implementation changes required.*
