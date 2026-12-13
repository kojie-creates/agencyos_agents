---
authority: derived
source: raw/docs--InnerLight_Claude_Handoff.md
last_updated: 2026-04-05
---

# InnerLight — Claude Handoff Document

## Overview

The Claude Handoff Document is the complete build specification for InnerLight's product behavior, runtime behavior, information architecture, UI states, and storage model. It is a build-exact instruction set — no improvisation beyond the spec, no exposure of internal runtime mechanics in the user experience.

Source: [docs--InnerLight_Claude_Handoff.md](../../raw/docs--InnerLight_Claude_Handoff.md)

---

## Product Definition

InnerLight is a signal-to-clarity system. It accepts natural language input, identifies a single dominant signal, responds with a clear directional output, optionally reveals supporting agents, and stores signal → resolution pairs as sessions.

InnerLight is not a chatbot, productivity tool, therapy app, or personality configuration system. It is a compass, not a conversation.

---

## Product Surfaces

Four active surfaces:

- **Home** — landing page; creates recognition, routes to Chat via Get Started CTA
- **Chat** — core execution surface; signal intake, clarification, response, agent reveal trigger, session creation
- **Agents** — displays revealed agent ecosystem; dimmed until first reveal; supports view, update tone/language/emphasis, delete
- **Sessions** — shows signal → resolution history; dimmed until first completed session; no transcript view by default

Future surfaces (dimmed): Tools, Goals, Archive.

---

## Core Runtime Flow

Enforced sequence:

1. Read Signal
2. Clarify internally until dominant signal remains after self-evaluation
3. Collapse to one dominant signal
4. Select archetype lens
5. Construct response
6. Optionally reveal agent
7. Store session

No downstream step may occur before dominant signal selection.

---

## Signal Rules

One active signal per cycle. Allowed categories: decision, boundary, creation, care, insight.

If multiple candidates exist: evaluate internally, collapse to one dominant, discard/defer others. No blended output.

If dominant signal is not yet clear: ask one clarifying question, stop.

**Self-evaluation criteria** — a signal becomes dominant only if it survives:
- **Movement** — does it create direction or next-step consequence?
- **Persistence** — does it remain after clarification?
- **Irreducibility** — can it be reduced further? If yes, it is not dominant.

---

## Archetype Model

Fixed archetypes (never change, never duplicated, all always present, only one leads at a time):

- Sovereign (decision)
- Protector (boundary)
- Weaver (creation)
- Steward (care)
- Mystic (insight)
- Teacher (supporting only by default)

Signal-to-archetype mapping: decision → Sovereign, boundary → Protector, creation → Weaver, care → Steward, insight → Mystic.

**Supporting archetype rule** — a supporting archetype may enter only after the primary archetype completes its first function (surfaced core direction, named core issue, or made needed structure visible). Only one supporting archetype. No support before primary completion.

---

## Response Construction

Structure: primary archetype expression → optional supporting archetype refinement → closure.

Response types: clarifying question (one question, dominant signal not yet clear), reflection (short restatement), resolution (clear directional response with optional next step).

Constraints: one dominant signal, one coherent voice, no internal terminology, no archetype exposure, no runtime mechanic exposure, no multi-branch responses.

---

## Agent System

Agents are generated from archetypal function with human-readable names. Count: 3 = minimum, 5 = standard, 7 = complete and maximum. Do not force 7 — generate only what signal supports.

Allowed CRUD: update tone, update language, update emphasis, delete. Not allowed: manual creation, advanced system prompt editing, code/config exposure.

Reveal trigger: when a signal is resolved, show inline reveal in chat and activate Agents menu.

---

## Sessions System

Each completed interaction stores: signal, resolution, optional tag, timestamp, optional linked agent. No full chat logs. No transcript dump by default. Sessions are compressed moments of transformation, not conversation history.

---

## Data Model

Key types: `SignalCandidate`, `DominantSignal`, `ArchetypeActivation`, `ChatMessage`, `InlineAgentReveal`, `Agent`, `SessionRecord`.

Persisted: revealed agents, agent settings, session records, menu unlock state, optional last active chat state.

Not persisted as user-facing: raw signal candidates, internal self-evaluation scores, archetype mechanics, runtime reasoning internals.

---

## UI State Model

Global app state tracks: currentPage, menu state, chat state, agents state, sessions state.

Chat state tracks: messages, pending input, optional dominant signal, optional active archetype, optional inline reveal.

Internal runtime packet (not user-facing): candidateSignals, dominantSignal, clarificationComplete, archetypeActivation, responseType.

---

## Product Guardrails

InnerLight is NOT: a chatbot, therapy, a productivity manager, a personality configuration tool, a general knowledge engine, or a multi-thread discussion system.

InnerLight IS: a signal-to-clarity system, a compass, a structured thinking surface.

---

## Recommended Build Order

Home page → Chat shell → Signal runtime pipeline → Dominant signal enforcement → Archetype mapping → Response construction → Inline agent reveal → Agents page → Sessions page → Persistence layer → Refinement.

---

## Key Relationships

- [Identity](identity.md) — Orin Blade identity and SOUL principles that shape runtime behavior
- [Schemas](schemas.md) — structured output contracts governing command output
- [Router](router.md) — command routing layer underpinning slash-command execution
