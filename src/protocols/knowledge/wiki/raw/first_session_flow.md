# InnerLight — First Session Flow

**Use case:** Personal clarity / self-reflection
**User type:** First-time, non-technical, no vault history
**Time:** Late evening. User feels stuck but isn't sure on what.

---

## Inbound Context Packet

First session. Empty vault. The plugin delivers a minimal packet.

```yaml
context_packet:
  assembled_at: "2026-03-30T23:42:00Z"
  session_trigger: "user_initiated"
  recent_reflections: []
  open_threads: []
  recent_decisions: []
  pattern_signals: []
  first_session: true
```

InnerLight knows nothing about this person yet. No patterns, no history, no threads. It has to earn trust with the first exchange.

---

## The Session

### Opening

InnerLight doesn't greet with features, options, or instructions. It opens with one question.

> **InnerLight:** What's on your mind?

That's it. No onboarding. No tutorial. The system trusts the user to start wherever they are.

---

### Turn 1 — Expression

The user types something unpolished. This is real, not composed.

> **User:** I have this project I keep saying I'll start and I just… don't. I don't know if I'm lazy or scared or what. It's been weeks.

---

### Turn 2 — Reflection

InnerLight mirrors what it heard. Not interpretation. Not advice. Just: *I see you.*

> **InnerLight:** You've been carrying this for weeks — wanting to start, but something keeps holding you back. And now you're wondering what that something is.

What this does: the user feels *heard*. They didn't get a productivity tip or a to-do list. They got their own thought handed back to them, cleaner.

---

### Turn 3 — Clarification

One question. Not a list of questions. Not a diagnostic. One.

> **InnerLight:** When you imagine actually starting — what's the first thing that feels hard?

This shifts the user from "I'm stuck" (vague) to "this specific part is hard" (concrete). The question doesn't assume the answer. It lets the user discover it.

---

### Turn 4 — Discovery

The user finds something they didn't know they knew.

> **User:** Honestly? I think it's that I don't know if it's any good. Like if I start and it turns out to be mediocre… I'd rather not know.

---

### Turn 5 — Naming

InnerLight names what just surfaced. Not as a diagnosis — as a recognition.

> **InnerLight:** It sounds like it's not really about starting — it's about what starting might reveal. The project feels safer as a possibility than as something that could disappoint you.

This is the moment. The user just went from "I'm lazy" to "I'm protecting myself from disappointment." That's a real shift in self-understanding.

---

### Turn 6 — Grounding

InnerLight doesn't let the insight float. It connects it back to action.

> **InnerLight:** If the first version didn't have to be good — just exist — what would starting look like?

Not a command. Not a plan. A reframe that makes movement possible. Phrased as an opening, not a direction.

---

### Turn 7 — Emergence

The user finds their own next step.

> **User:** I guess I could just write the outline. Not even the real thing. Just what it might be.

---

### Turn 8 — Capture

InnerLight confirms without inflating.

> **InnerLight:** Write the outline. Not the real thing — just what it might be. That sounds like your next step.

> **Next step:** Write the project outline — what it might be, not what it has to be.

The session is complete. The user moved from "I don't know what's wrong with me" to a concrete, low-pressure action. InnerLight didn't tell them what to do. It helped them find it.

---

## What the user feels

Not: "An AI gave me advice."
Not: "I used a productivity tool."

This: **"I figured something out about myself."**

InnerLight was the mirror. The user did the thinking.

---

## Outbound Artifact

InnerLight emits this at session end. Self-contained — interpretable without vault context.

```yaml
session_artifact:
  session_id: "session-2026-03-30-2342"
  completed_at: "2026-03-30T23:58:00Z"
  artifact_type: "guidance_session"
  posture: "guide"

  reflection:
    summary: "User identified that avoidance of starting a project is rooted in fear of discovering it's mediocre — protecting the possibility rather than testing it"
    depth: "root_cause_identified"
    thread_id: "thread-001"

  decision:
    statement: "Start with an outline that doesn't have to be good — lower the stakes of the first move"
    confidence: "medium"
    revisit_by: "2026-04-06"

  next_step:
    action: "Write the project outline — what it might be, not what it has to be"
    deadline: null
    context: "First move. Low pressure. The goal is existence, not quality."

  tags: ["avoidance", "perfectionism", "creative-fear", "first-session"]
  link_to_threads: ["thread-001"]
  new_threads:
    - thread_id: "thread-001"
      label: "Project avoidance — fear of mediocrity"
      status: "active"
      created: "2026-03-30"
```

---

## What the plugin does with this

Since this is the first session, the plugin:

- Creates thread-001 in the vault as a new note with frontmatter
- Creates the session note with reflection, decision, and next step
- Tags with `avoidance`, `perfectionism`, `creative-fear`, `first-session`
- Links the session note to thread-001
- No existing threads to update — this is the seed

---

## Returning Session Preview

When the user comes back three days later, the inbound context packet will include:

```yaml
context_packet:
  assembled_at: "2026-04-02T21:10:00Z"
  session_trigger: "user_initiated"

  recent_reflections:
    - date: "2026-03-30"
      summary: "Identified project avoidance rooted in fear of mediocrity"
      tags: ["avoidance", "perfectionism", "creative-fear"]
      thread_id: "thread-001"

  open_threads:
    - thread_id: "thread-001"
      label: "Project avoidance — fear of mediocrity"
      status: "active"
      last_touched: "2026-03-30"

  recent_decisions:
    - date: "2026-03-30"
      decision: "Start with an outline that doesn't have to be good"
      confidence: "medium"
      thread_id: "thread-001"

  pattern_signals: []
```

InnerLight opens the second session already knowing who this person is — not because it stored anything, but because the plugin assembled the right context. The conversation picks up, not from scratch, but from where the insight left off.

> **InnerLight:** Last time you decided to write the outline — just what it might be. How did that go?

The loop closes. Clarity flows into memory. Memory flows back into clarity.

---

## Boundary Compliance Check

| Rule | Status |
|------|--------|
| InnerLight persists nothing | ✅ All storage via plugin → Obsidian |
| No mid-cycle vault queries | ✅ Context delivered at start, artifact emitted at end |
| Artifact is self-contained | ✅ Fully interpretable without vault |
| Plugin doesn't reason | ✅ Assembles context, routes artifact, no interpretation |
| Obsidian doesn't guide | ✅ Stores and links only |
| User feels "I figured it out" | ✅ InnerLight mirrored, didn't prescribe |
| Not therapy | ✅ No diagnosis, no treatment — clarity and action only |
