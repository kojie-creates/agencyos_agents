# InnerLight — Claude Handoff Document

## Build instruction

Build this exactly as specified.

This document defines:

- product behavior
- runtime behavior
- information architecture
- UI states
- storage model
- implementation constraints

Do not improvise beyond the spec.
Do not expose internal system mechanics in the user experience.
If anything is ambiguous, stop and ask before building.

---

## 1. Product definition

InnerLight is a signal-to-clarity system.

It:

- accepts natural language input
- identifies a single dominant signal
- responds with a clear, directional output
- optionally reveals supporting agents
- stores signal → resolution pairs as sessions

InnerLight is not a chatbot, productivity tool, therapy app, or personality configuration system.
It is a compass, not a conversation.

---

## 2. Product surfaces

### Home

Purpose:

- landing page
- recognition and orientation
- route user into Chat

Required elements:

- headline
- supporting text
- primary CTA: Get Started

Action:

- Get Started routes to Chat

Do not use an onboarding wizard before Chat.

### Chat

Purpose:

- core execution surface
- signal intake
- clarification
- response generation
- inline agent reveal trigger
- session creation trigger

Behavior:

- accepts freeform user input
- processes one dominant signal at a time
- reveals agents only after resolution
- stores signal → resolution after completion

### Agents

Purpose:

- display the user’s revealed/generated ecosystem
- allow lightweight refinement

Initial state:

- dimmed / disabled until first agent reveal

Supported actions:

- view
- update tone / language / emphasis
- delete

No manual creation.

### Sessions

Purpose:

- show signal → resolution history
- support pattern awareness over time

Initial state:

- can remain dimmed until first completed session, or visible-empty

Each session contains:

- signal
- resolution
- optional tag
- timestamp
- optional linked agent

No transcript view by default.

### Future menu items (dimmed)

- Tools
- Goals
- Archive

---

## 3. Core runtime flow

The runtime must enforce this exact sequence:

1. Read Signal
2. Clarify signal internally until the dominant signal remains after self-evaluation
3. Collapse to one dominant signal
4. Select archetype lens
5. Construct response
6. Optionally reveal agent
7. Store session

No downstream step may occur before dominant signal selection.

---

## 4. Signal rules

Only one signal may be active per cycle.

Allowed signal categories:

- decision
- boundary
- creation
- care
- insight

If multiple candidate signals exist:

- evaluate internally
- collapse to one dominant signal
- discard or defer all others

No blended output is allowed.

If the dominant signal is not yet clear:

- ask one clarifying question
- stop

---

## 5. Self-evaluation criteria

A signal becomes dominant only if it survives internal evaluation against all three tests.

### Movement

Does this signal create direction or next-step consequence?

### Persistence

Does it remain after clarification?

### Irreducibility

Can it be reduced further?
If yes, it is not dominant.

Completion condition:
Clarification ends when one signal remains after self-evaluation.

---

## 6. Archetype model

Fixed archetypes:

- Sovereign
- Protector
- Weaver
- Steward
- Mystic
- Teacher

Rules:

- these archetypes never change
- they are never duplicated
- all are always present
- only one may lead at a time
- Teacher is supporting only by default

### Signal to archetype mapping

- decision → Sovereign
- boundary → Protector
- creation → Weaver
- care → Steward
- insight → Mystic

Teacher may enter later as supporting archetype.

---

## 7. Supporting archetype rule

A supporting archetype may enter only after the primary archetype completes its first function.

Primary archetype completes its first function when it has:

- surfaced the core direction
- named the core issue
- or made the needed structure visible

Supporting archetype enters only if something necessary is still missing.

Examples:

- Sovereign → Teacher
- Sovereign → Protector
- Mystic → Teacher
- Weaver → Steward
- Protector → Sovereign

Constraints:

- only one supporting archetype
- no dual support
- no support before primary completion
- support cannot replace the primary mid-cycle

---

## 8. Response construction rule

The response must reflect the active archetype(s) without exposing the system.

Response structure:

1. Primary archetype expression
2. Optional supporting archetype refinement
3. Closure

Responses must:

- reflect one dominant signal
- preserve one coherent voice
- avoid internal terminology
- avoid exposing archetypes
- avoid exposing runtime mechanics

Response types are limited to:

- clarifying question
- reflection
- resolution

No multi-branch responses.

### Clarifying question

- one question only
- used only if dominant signal is not yet clear

### Reflection

- short restatement of the signal

### Resolution

- clear directional response
- optional one next step

---

## 9. Chat behavior

On each user message, the system may only do one of the following:

### Clarify

Ask one question.

### Reflect

Restate the signal.

### Resolve

Provide a directional response.

Hard constraints:

- no multi-question dumps
- no “here are 3 options” responses
- no branching responses
- no system explanations in the middle of user interaction

The user should feel understood, not instructed about the system.

---

## 10. Agent system

### Agent reveal trigger

When a signal is resolved:

- show an inline reveal in chat
- activate the Agents menu if previously dimmed

Example reveal line:
“This response is coming from your Decision Agent.”

### Agent rules

Agents are generated from archetypal function.
They should use human-readable names.

Allowed CRUD:

- update tone
- update language
- update emphasis
- delete

Not allowed:

- manual creation
- advanced system prompt editing
- code/config exposure

### Agent count

- 3 = minimum
- 5 = standard
- 7 = complete
- 7 is the maximum

Do not force 7.
Generate only what the signal supports.

---

## 11. Sessions system

Each completed interaction stores:

- signal
- resolution
- optional tag
- timestamp
- optional linked agent

Rules:

- no full chat logs
- no transcript dump by default
- keep entries short and readable

Sessions are compressed moments of transformation, not conversation history.

---

## 12. Menu rules

### Active menu items now

- Home
- Chat
- Agents
- Sessions

### Future / dimmed items

- Tools
- Goals
- Archive

### Interaction rules

- dimmed items are not clickable
- no hover interaction for dimmed items
- active page must be visually highlighted

### Icon mapping

- Home → house
- Chat → comments or comment
- Sessions → history
- Tools → wrench
- Goals → bullseye
- Archive → box-archive

Use the same icon mapping consistently across themes.

---

## 13. UX / visual constraints

The system must not feel like:

- a generic chatbot
- a productivity dashboard
- a coaching app
- a journaling transcript app

The system should feel like:

- a calm thinking surface
- a single coherent environment
- structured, not assembled

Preserve locked design rules:

- sidebar anchored
- light/dark aligned
- no gradient drift in light headers
- layout stable
- iconography consistent
- active menu = Chat in chat context

---

## 14. Data model

### Signal categories

Use this enum shape:

- decision
- boundary
- creation
- care
- insight

### Suggested internal types

SignalCandidate

- id
- category
- sourceText
- confidence
- movementScore
- persistenceScore
- irreducibilityScore

DominantSignal

- category
- sourceText
- confidence
- reason

ArchetypeActivation

- primary
- optional supporting

ChatMessage

- id
- role (user or system)
- content
- createdAt

InlineAgentReveal

- agentId
- agentName
- shortDescription

Agent

- id
- name
- archetype
- shortDescription
- optional fullFunction
- optional tone
- optional language
- optional emphasis
- status (revealed, active, idle)
- revealedAt

SessionRecord

- id
- signal
- resolution
- optional tag
- optional linkedAgentId
- createdAt

---

## 15. UI state model

### Global app state

Track:

- currentPage (home, chat, agents, sessions)
- menu state for each item
- chat state
- agents state
- sessions state

### Chat state

Track:

- messages
- pending input
- optional dominant signal
- optional active archetype
- optional inline reveal

### Agents state

Track:

- enabled flag
- array of revealed/generated agents

### Sessions state

Track:

- enabled flag
- array of session entries

---

## 16. Internal runtime packet

Keep an internal runtime state packet for enforcement only.
It is not user-facing.

Suggested fields:

- candidateSignals
- dominantSignal
- clarificationComplete
- archetypeActivation
- responseType (clarify, reflect, resolve)

Do not expose this packet in the UI.

---

## 17. Persistence

Persist these entities:

- revealed agents
- agent settings
- session records
- menu unlock state
- optional last active chat state

Do not persist as user-facing objects:

- raw signal candidates
- internal self-evaluation scores
- archetype mechanics
- runtime reasoning internals

Suggested collections / tables:

- users
- sessions
- agents
- chat_threads (optional)
- runtime_state (internal only)

---

## 18. Home page behavior

Purpose:

- create recognition
- route into Chat

Required elements:

- headline
- supporting text
- Get Started CTA

Action:

- Get Started routes to Chat

Do not add an onboarding wizard before Chat.

The home page should create recognition, not explanation.

---

## 19. Chat page behavior

Core behavior:

- sidebar remains visible
- main content is the chat surface
- user types naturally
- system processes through the runtime engine

On each user message:

1. parse input
2. run signal clarification cycle
3. determine dominant signal
4. select archetype
5. generate response
6. if appropriate, trigger inline agent reveal
7. if interaction resolves, create session record

No forced redirect after agent reveal.

---

## 20. Agents page behavior

### Entry rules

Agents page is dimmed / inaccessible until first reveal.

Once enabled:

- user may enter page
- page shows only revealed agents

### Progressive reveal

Agents appear only after they are used or generated through chat / ecosystem flow.
Do not show unrevealed agents.

### Agent card structure

Each card shows:

- name
- short description
- status

Expanded state may show:

- full function
- tone
- language
- emphasis
- delete action

### Empty / generation state

If user has no ecosystem or requests expansion:

- use the same chat surface
- ask questions
- reflect
- confirm
- build

No separate configuration wizard.

---

## 21. Sessions page behavior

Purpose:

- show a timeline of signal → resolution moments

Display rules:
Each entry shows:

- signal
- resolution
- optional tag
- timestamp

No full transcript by default.

Interaction:
Clicking an entry expands lightweight detail only.
Still no transcript dump.

Meaning:
Sessions are not chat history.
Sessions are compressed moments of transformation.

---

## 22. Product guardrails

InnerLight is NOT:

- a chatbot
- therapy
- a productivity manager
- a personality configuration tool
- a general knowledge engine
- a multi-thread discussion system

InnerLight IS:

- a signal-to-clarity system
- a compass
- a structured thinking surface

The system must resolve to clarity before acting.

---

## 23. Build guardrails for Claude

Do:

- implement deterministically
- preserve the one-signal rule
- ask if the spec is ambiguous
- keep the user-facing experience simple
- hide system machinery

Do not:

- improvise extra features
- expose internal runtime concepts
- add transcript history views
- add parallel signal processing
- create settings for internal OS files
- auto-expand scope

---

## 24. Recommended build order

1. Home page
2. Chat page shell
3. Signal runtime pipeline
4. Dominant signal enforcement
5. Archetype mapping
6. Response construction
7. Inline agent reveal
8. Agents page
9. Sessions page
10. Persistence layer
11. Refinement / polish

---

## 25. Final build standard

The finished system should make the user feel:

- understood
- clarified
- supported
- less scattered
- more able to move

without ever needing to understand the runtime underneath.

---

## 26. Final handoff note

Build this exactly as specified.

Do not improvise beyond the spec.
Do not expose internal system mechanics in the user experience.
If anything is ambiguous, stop and ask before building.
