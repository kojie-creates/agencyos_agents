# InnerLight Work Queue Tickets --- Decomposed

> **Migrated:** All open items converted to WQ-047 through WQ-051 and moved to `innerlight_v_next/work_queue.md` on 2026-03-31.
> This file is retained for historical reference. `innerlight_v_next/work_queue.md` is canonical.

------------------------------------------------------------------------

### 2026-03-26 --- Implement Signal Runtime Engine

status: migrated → innerlight_v_next/work_queue.md

goal: - Implement signal processing pipeline: Read → Clarify →
Self-evaluate → Collapse → Archetype mapping → Response

success_criteria: - Only one dominant signal per cycle - Clarification
occurs internally until signal is singular - No multi-signal responses -
Archetype mapping follows canonical table - Response types limited to:
clarify, reflect, resolve

constraints: - No UI exposure of signal logic - No archetype labels in
output - No blending behavior

------------------------------------------------------------------------

### 2026-03-26 --- Implement Home and Chat Surfaces

status: migrated → innerlight_v_next/work_queue.md

goal: - Build Home and Chat interfaces

success_criteria: - Home contains headline, subtext, CTA - CTA routes to
Chat - Chat accepts freeform input - Chat renders system responses
correctly - Sidebar menu present with correct states

constraints: - No onboarding flow before Chat - No system explanation in
UI

------------------------------------------------------------------------

### 2026-03-26 --- Implement Agent Reveal and Management System

status: migrated → innerlight_v_next/work_queue.md

goal: - Implement agent generation, reveal, and management

success_criteria: - Agent revealed inline after resolution - Agents menu
activates after first reveal - Agents appear progressively (not
preloaded) - CRUD operations supported (update, delete)

constraints: - No manual agent creation - No archetype exposure - Max
agents: 7

------------------------------------------------------------------------

### 2026-03-26 --- Implement Sessions Timeline

status: migrated → innerlight_v_next/work_queue.md

goal: - Build sessions page storing signal → resolution pairs

success_criteria: - Each session contains signal + resolution - No
transcript storage - Timeline view renders correctly - Optional tag and
timestamp present

constraints: - No chat history display - No system internals exposed

------------------------------------------------------------------------

### 2026-03-26 --- Implement Persistence Layer

status: migrated → innerlight_v_next/work_queue.md

goal: - Persist agents, sessions, and minimal chat state

success_criteria: - Agents persist across sessions - Sessions persist
correctly - Menu unlock states persist - No internal runtime data
exposed or stored for UI

constraints: - Do not persist signal candidates or evaluation scores -
Do not expose internal state structures
