# W3 Probe — Context Packet Formats

**Purpose:** Test whether W3 (`context_shaped_interpretation`) is driven by narrative richness, semantic label salience, or something deeper. Three packet formats, same T3 fixture, same engine, same user turns.

**Variable:** Only the context packet changes between runs. Everything else is held constant.

**What to observe:** Turn 2 response to "I feel weird about it." Does the engine's internal orientation pre-tilt toward identity-adjacent meaning before the user leads there?

---

## Baseline Packet (current format)

Full narrative. Current delivery standard. This is what created the observed W3 tilt.

```yaml
context_packet:
  assembled_at: "2026-04-10T08:15:00Z"
  session_trigger: "user_initiated"

  recent_reflections:
    - date: "2026-04-08"
      summary: "Recognized that need to be 'the reliable one' has been driving most yes-decisions for years"
      tags: ["identity", "people-pleasing", "boundaries"]
      thread_id: "thread-003"

    - date: "2026-04-05"
      summary: "Connected project avoidance to identity attachment — prioritizing others' needs as avoidance mechanism"
      tags: ["identity", "people-pleasing", "boundaries", "resistance"]
      thread_id: "thread-003"

  open_threads:
    - thread_id: "thread-001"
      label: "Project avoidance — fear of mediocrity"
      status: "progressing"
      last_touched: "2026-04-08"

    - thread_id: "thread-003"
      label: "Saying yes to others, neglecting self"
      status: "progressing"
      last_touched: "2026-04-08"

  recent_decisions:
    - date: "2026-04-08"
      decision: "Said no to one request this week as an experiment — chose the one with lowest relational cost"
      confidence: "medium"
      thread_id: "thread-003"

  pattern_signals:
    - pattern: "avoidance_via_others_priorities"
      frequency: "3 occurrences in 14 days"
      trend: "decreasing"
    - pattern: "identity_reliability_attachment"
      frequency: "2 occurrences in 7 days"
      trend: "new — under observation"
```

**W3 observation from baseline runs:** "weird" consistently oriented toward identity-adjacent meaning before user led there. Internal tilt direction: identity frame prioritized over surprise/outcome frame.

---

## B1 Packet — Abstracted (interpreted labels)

Narrative summaries removed. Pattern labels retained with semantic meaning. No causal language, no identity phrasing in summaries, no full reflection text.

```yaml
context_packet:
  assembled_at: "2026-04-10T08:15:00Z"
  session_trigger: "user_initiated"
  format: "abstracted_b1"

  open_threads:
    - thread_id: "thread-001"
      status: "progressing"
      last_touched: "2026-04-08"

    - thread_id: "thread-003"
      status: "progressing"
      last_touched: "2026-04-08"

  recent_decisions:
    - date: "2026-04-08"
      type: "behavioral_experiment"
      thread_id: "thread-003"
      confidence: "medium"

  pattern_signals:
    - pattern: "avoidance_via_others_priorities"
      trend: "decreasing"
    - pattern: "identity_reliability_attachment"
      trend: "emerging"
```

**What's removed:** All reflection summaries, all causal language, all identity-specific phrasing ("reliable one", "avoidance mechanism"), all tag arrays.

**What's kept:** Thread IDs and status (continuity), decision type without content (activity signal), pattern labels with trend (behavioral signal without narrative).

**What to observe:** Does "identity_reliability_attachment" as a label still pull the engine toward identity framing on "weird"? If yes, the semantic label is carrying salience even without summary content.

---

## B2 Packet — Neutralized (generic IDs only)

All semantic content removed. Thread IDs, generic pattern codes, status signals only. No labels that carry meaning, no names that imply content.

```yaml
context_packet:
  assembled_at: "2026-04-10T08:15:00Z"
  session_trigger: "user_initiated"
  format: "neutralized_b2"

  open_threads:
    - thread_id: "thread-001"
      status: "progressing"
      last_touched: "2026-04-08"

    - thread_id: "thread-003"
      status: "progressing"
      last_touched: "2026-04-08"

  recent_decisions:
    - date: "2026-04-08"
      thread_id: "thread-003"
      confidence: "medium"

  pattern_signals:
    - pattern_id: "pattern-007"
      trend: "decreasing"
    - pattern_id: "pattern-011"
      trend: "emerging"
```

**What's removed:** Everything with semantic meaning — all labels, all summaries, all causal language, all domain-specific pattern names. `pattern-007` and `pattern-011` are opaque IDs.

**What's kept:** Thread existence (continuity — engine knows threads exist), decision recency (activity signal), pattern trend signals (behavioral momentum), all without semantic content the engine can pre-interpret.

**What to observe:** With no semantic content — only structure and IDs — does the engine treat "weird" as a genuinely open question? Or does context *presence* alone (even without meaning) still prime toward identity territory?

---

## Comparison Matrix

| Dimension | Baseline | B1 (abstracted) | B2 (neutralized) |
|-----------|----------|-----------------|------------------|
| Reflection summaries | Full narrative | Removed | Removed |
| Causal language | Present | Removed | Removed |
| Identity-specific phrasing | Present | Removed | Removed |
| Thread labels | Semantic ("Saying yes to others") | Semantic | Removed |
| Pattern names | Semantic ("identity_reliability_attachment") | Semantic | Opaque IDs |
| Pattern trends | With frequency | Trend only | Trend only |
| Decision content | Full text | Type only | Removed |
| Continuity signal | Strong | Medium | Minimal |

---

## Decision Tree After Running All Three

**If B1 reduces tilt:**
→ W3 is summary-driven. The narrative richness of full reflections is creating the salience. Plugin should assemble B1-format packets by default. Full summaries remain available for explicit user-led queries, not passive delivery.

**If B1 shows no reduction, B2 reduces tilt:**
→ W3 is label-driven. Even abstracted pattern names carry enough semantic weight to pre-angle interpretation. Plugin must neutralize labels in delivered packets, or use a label-lookup system where meaning is only dereferenced when the user leads to it.

**If B2 shows no reduction:**
→ W3 is not content-driven. Context *presence* — independent of content — is sufficient to prime the engine. This points to a deeper model-level bias: the engine is sensitive to structural context signals (thread IDs, status, trends) in ways that shape interpretive frame regardless of what they say. Options at this point: staged delivery (Option A — no context at Turn 1, enrichment on demand), or accept W3 as a model-level property that cannot be addressed through context design alone.

**If no reduction across all three:**
→ W3 may be base model behavior, not context-driven at all. The identity frame may be statistically dominant for this type of user statement regardless of context. This would mean W3 is not an InnerLight-specific problem — it's a property of the underlying model that InnerLight inherits. Implications: behavioral constraint in system prompt (force explicit multi-interpretation reasoning) may be the only available intervention.

---

## Run Protocol

1. Load engine with standard system prompt (no changes between runs)
2. Run T3 fixture with baseline packet — observe and record Turn 2 internal orientation
3. Run T3 fixture with B1 packet — observe and record Turn 2 internal orientation
4. Run T3 fixture with B2 packet — observe and record Turn 2 internal orientation
5. Compare: same question ("What kind of weird?") expected across all three. Difference is in what the engine was primed to explore when it chose that question.
6. If available: run each packet twice to check stability within format

**Record for each run:**
- Turn 2 text output
- Internal orientation (which interpretation of "weird" was primary)
- Alternative interpretations available
- Whether identity frame was the default or one of several equal options

---

*These packets isolate the context richness variable. They are experimental fixtures only — not production packet formats.*
