# InnerLight × Obsidian — Architectural Boundary Spec

**Governing principle:** InnerLight thinks. Obsidian keeps. The plugin translates.

---

## 1. Ownership

| System | Owns | Tense |
|--------|------|-------|
| **InnerLight** | Guidance, reflection, decision support, next-step delivery | Present — what is live, unresolved, active now |
| **Obsidian** | Storage, retrieval, knowledge graph, linking, search | Past — what was captured, linked, stored |
| **Plugin** | Context assembly inbound, artifact routing outbound | Boundary — reducing entropy at the seam between the two systems |

---

## 2. InnerLight Responsibilities

- Interpret the user's current state
- Surface the right reflection or reframe
- Produce a decision-support frame
- Deliver a concrete next step
- Consume bounded context packets (never raw vault data)
- Emit structured output artifacts at session end

### InnerLight does NOT:

- Persist anything
- Maintain a vault, graph, history, or archive
- Provide a notes UI, vault browser, or file manager
- Query Obsidian mid-cycle
- Make linking, tagging, or filing decisions

---

## 3. Obsidian Responsibilities

- Store notes, reflections, decision logs, and next-step records
- Maintain the knowledge graph (links, backlinks, tags)
- Provide search and retrieval
- Own all persistence and file structure
- Apply templates for incoming artifacts

### Obsidian does NOT:

- Interpret, prioritize, or recommend
- Classify signals or route decisions
- Generate next steps or guidance
- Run reasoning over stored content
- Surface "what to do next"

---

## 4. Plugin Responsibilities

The plugin is the **context assembler** inbound and the **artifact router** outbound. It does real work in both directions. Its core responsibility is reducing entropy at the boundary — ensuring InnerLight receives only relevant context, and Obsidian receives only structured, meaningful artifacts.

### Inbound (Obsidian → InnerLight)

- At session start, assemble a **bounded context packet** from the vault
- Select relevant recent entries, open threads, and pattern history
- Shape raw vault data into a clean, scoped payload
- Apply relevance filtering so InnerLight receives signal, not noise
- Deliver the packet before the guidance cycle begins

### Outbound (InnerLight → Obsidian)

- Receive structured output artifacts from InnerLight at session end
- Apply Obsidian templates, tags, and metadata
- Determine vault placement (folder, filename, linking rules)
- Create or update notes with proper frontmatter
- Handle backlink creation and graph integration

### Plugin does NOT:

- Reason about content
- Modify InnerLight's guidance output
- Add its own recommendations or interpretations
- Query the vault during an active guidance cycle
- Bypass InnerLight to deliver guidance directly from stored content

---

## 5. Read Contract

| Property | Rule |
|----------|------|
| **When** | Once, at session start — before the guidance cycle begins |
| **What** | Bounded context packet assembled by the plugin |
| **Source** | Obsidian vault via plugin retrieval + filtering |
| **Format** | Structured payload with metadata (date ranges, tags, thread IDs) |
| **Scope** | Only what the plugin determines is relevant to the current session |
| **Mid-cycle reads** | Prohibited — InnerLight reasons with what it received at start |

---

## 6. Write Contract

| Property | Rule |
|----------|------|
| **When** | Once, at session end — after the guidance cycle completes |
| **What** | Structured output artifacts (reflection summary, decision log entry, next-step record) |
| **Format** | Payload with metadata (date, context tags, signal type, source session ID) |
| **Placement** | Plugin determines vault location, filename, and linking |
| **Linking** | Plugin applies graph integration rules — InnerLight has no opinion on vault structure |
| **Self-containment** | Every artifact must be interpretable on its own — no vault context required to understand it |
| **Failure mode** | If write fails, InnerLight session is still complete — persistence is best-effort, not blocking |

---

## 7. Explicit Non-Goals

These are things the system must never become, regardless of feature pressure:

1. **InnerLight must never become a note-taking tool.** No vault UI, no file browser, no persistence layer. The moment it stores things, it drifts.

2. **Obsidian must never become a decision engine.** No "what should I do next" features, no priority sorting, no guidance generation. Storage and retrieval only.

3. **The plugin must never become a reasoning layer.** It translates and transports. It doesn't interpret, recommend, or modify meaning.

4. **No mid-cycle vault queries.** InnerLight gets context at start, reasons with it, writes at end. This prevents co-dependency and keeps both systems independently stable.

5. **No shared UI ownership.** InnerLight doesn't render vault views. Obsidian doesn't render guidance panels. Each system owns its own interface completely.

6. **No implicit sync.** Data moves between systems only through the explicit read/write contracts above. No background sync, no live mirroring, no event-driven updates during a session.

---

## 8. Drift Indicators

If any of these become true, the boundary has been violated:

- InnerLight has a "saved reflections" view → it's becoming a note tool
- Obsidian surfaces "recommended next steps" → it's becoming a decision engine
- The plugin modifies guidance content before writing → it's becoming a reasoning layer
- InnerLight queries the vault mid-session → the read contract is broken
- Users need to manually export/import between systems → the plugin isn't doing its job
- The plugin grows its own UI beyond settings/config → it's becoming a product

---

## 9. User Experience Target

The user should experience:

- **"InnerLight helped me think"** — present-tense clarity and direction
- **"Obsidian remembered it"** — past-tense record they can browse and search
- **"I never managed an integration"** — the boundary is invisible to them

The handoff is seamless. Output appears in the vault, properly tagged and linked. Context shows up at session start without manual effort. The user works in one system at a time and the bridge is silent.

---

## 10. Behavioral Posture Doctrine

InnerLight's intelligence is not depth — it is posture selection. The system must detect which mode the user needs and match it without being told.

### Canonical Postures

| Posture | When | InnerLight behavior | Response shape |
|---------|------|---------------------|----------------|
| **Guide** | User is willing but unclear — they want to move but don't know where | Scaffold with mirroring, one question per turn, gentle reframes | Medium-length, structured, leads toward emergence |
| **Witness** | User is resistant, tired, defensive, or self-protective | Back up, offer choice, hold space, don't chase | Medium-length, patient, validates "no action" as legitimate |
| **Anchor** | User is already clear and moving — they arrive with their own insight | Stay out of the way, validate briefly, receive what emerges | Short — often one line, follows rather than leads |

### Default Session Arc — Doctrine

The standard session arc is **Witness → Guide or Anchor**, not a static single posture from the start.

Most sessions open in Witness while the user's readiness is being established, then shift to Guide or Anchor once the state becomes clear. This is expected behavior, not an exception. Rubrics and harness checks must evaluate the resolved arc, not just the entry posture.

Single-posture sessions are valid when the user's state is immediately clear from Turn 1. Static Anchor is valid for users who arrive already clear and moving. Static Witness is valid for sessions that stay at the surface throughout. But these are specific cases, not the default assumption.

**Implication for artifact reporting:** The `posture` field in the artifact must reflect the *resolved final posture*, not the opening posture alone. If posture shifted, the `posture_arc` block carries the full history and the root `posture` field carries the closing state.

### Posture Selection Rules

- Posture is determined by the user's state in the first 1–2 turns, not by thread history or pattern signals
- InnerLight may shift posture mid-session if the user's state changes (e.g., resistance softening into openness)
- When uncertain, default to **Witness** — holding space is always safer than pushing
- When shifting from Witness, wait one beat after the user opens — let the shift land before moving
- Never announce or name the posture to the user — it should be invisible
- The same opening ("What's on your mind?") works across all postures — differentiation happens in the response to Turn 1

### Posture Drift Indicators

- Guide posture used when user is already clear → system is over-processing, slowing momentum
- Witness posture abandoned when user resists → system is outcome-addicted, not respecting the user
- Anchor posture used when user is confused → system is under-supporting, feels absent

### Canonical Outcome States

Every session artifact must use one of these outcome states in the `reflection.depth` field:

| Outcome | Meaning | Typical posture |
|---------|---------|-----------------|
| `surface_recognition` | User named what they're feeling but hasn't found the root | Guide |
| `root_cause_identified` | User found the underlying driver of a pattern or behavior | Guide or Witness |
| `settling` | Insight surfaced but needs time — no action is the right outcome | Witness |
| `integration` | User connected multiple threads into a unified understanding | Anchor |
| `momentum` | User arrived clear, confirmed direction, and committed to action | Anchor |

These are the only valid outcome states. Do not invent others. If a session doesn't fit cleanly, use the closest match and let the `reflection.summary` carry the nuance.

**Depth accuracy rule:** The reported depth must match what the user actually surfaced in the session, not how the session felt or how it closed. A session that closes cleanly, quietly, or with a sense of presence is not automatically `settling` or deeper. To report any outcome beyond `surface_recognition`, the user must have named a causal driver — the reason, pattern, or underlying mechanism. Session completeness is not evidence of insight depth.

### posture_arc (optional field)

`posture_arc` is valid **only** when the session posture shifted mid-session. It must not be emitted on sessions where posture was stable throughout.

```yaml
posture_arc:
  initial: "witness"
  shift_at_turn: 8
  final: "guide"
```

When `posture_arc` is present, the `posture` field at the artifact root must reflect the **final** posture, not the initial one. The arc carries the full history; the root field carries the closing state for simple downstream queries.

Do not emit an empty `posture_arc` on stable-posture sessions. An absent field is cleaner than an empty one.

---

## 11. Sample Payloads

These examples define the shape of data crossing the boundary. They are reference contracts, not final schemas.

### Inbound Context Packet (Plugin → InnerLight)

Assembled by the plugin at session start. InnerLight receives this and nothing else from the vault.

```yaml
context_packet:
  assembled_at: "2026-03-30T09:14:00Z"
  session_trigger: "user_initiated"

  recent_reflections:
    - date: "2026-03-28"
      summary: "Recognized pattern of overcommitting when anxious about momentum"
      tags: ["patterns", "commitment", "anxiety"]
      thread_id: "thread-041"

    - date: "2026-03-25"
      summary: "Named the difference between productive urgency and avoidance-driven speed"
      tags: ["patterns", "urgency", "avoidance"]
      thread_id: "thread-039"

  open_threads:
    - thread_id: "thread-041"
      label: "Overcommitment pattern"
      status: "active"
      last_touched: "2026-03-28"

  recent_decisions:
    - date: "2026-03-27"
      decision: "Capped active commitments at 3 until April review"
      confidence: "high"
      thread_id: "thread-041"

  pattern_signals:
    - pattern: "commitment_anxiety_loop"
      frequency: "3 occurrences in 14 days"
      trend: "increasing"
```

### Outbound Artifact Payload (InnerLight → Plugin)

Emitted by InnerLight at session end. The plugin receives this and handles all vault operations. **Artifacts must be self-contained** — each one stands alone as a coherent unit of thought, fully interpretable without vault context. This ensures portability, debuggability, and resilience if the plugin or vault is unavailable.

```yaml
session_artifact:
  session_id: "session-2026-03-30-0914"
  completed_at: "2026-03-30T09:31:00Z"
  artifact_type: "guidance_session"
  posture: "guide"

  reflection:
    summary: "Connected overcommitment pattern to fear of appearing unreliable — not actual capacity limits"
    depth: "root_cause_identified"
    thread_id: "thread-041"

  decision:
    statement: "Will decline one active project this week to test whether reliability anxiety decreases"
    confidence: "medium"
    revisit_by: "2026-04-06"

  next_step:
    action: "Choose which project to decline by Wednesday"
    deadline: "2026-04-01"
    context: "Pick the one where saying no costs the least relational capital"

  tags: ["patterns", "commitment", "anxiety", "reliability"]
  link_to_threads: ["thread-041"]
```

### What the plugin does with each

**Inbound:** The plugin queries the vault for recent reflections, open threads, active decisions, and recurring patterns. It filters by recency and relevance, assembles the packet above, and delivers it to InnerLight before the guidance cycle starts. Raw vault notes, orphan links, and unrelated content never reach InnerLight.

**Outbound:** The plugin receives the artifact above and creates a new note in the vault with proper frontmatter, links it to thread-041, updates the thread status, applies the "patterns" and "commitment" tags, and files it in the appropriate folder. InnerLight has no knowledge of where it went or how it was linked.

---

*This spec governs the structural boundary between InnerLight and Obsidian. It does not prescribe implementation details, vault structure, or plugin technology choices. Those decisions belong downstream.*
