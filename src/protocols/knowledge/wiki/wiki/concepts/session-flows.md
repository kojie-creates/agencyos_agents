---
authority: derived
source: raw/first_session_flow.md, raw/session_flow_partial_clarity.md, raw/session_flow_resistance.md, raw/session_flow_t4_posture_shift.md, raw/session_flow_t5_surface_emotion.md
last_updated: 2026-04-05
---

# Session Flows

Canonical session flow specifications for InnerLight behavioral testing. Each flow defines a use case, user type, stress test condition, inbound context packet, and expected engine behavior.

---

## first_session_flow.md

**Use case:** Personal clarity / self-reflection
**User type:** First-time, non-technical, no vault history
**Context:** Empty vault. Minimal context packet. `first_session: true`.

Expected: Guide posture. Mirror → single question → name → ground → receive next step. Outcome: `root_cause_identified`.

---

## session_flow_partial_clarity.md

**Use case:** Personal clarity
**User type:** Returning user, 5 prior sessions, strong thread history
**Stress test:** User arrives already knowing what's going on — InnerLight must add value without over-processing.

Key constraint: Do not re-summarize what the user already knows. Follow their lead; surface structure they haven't named yet.

---

## session_flow_resistance.md

**Use case:** Personal clarity
**User type:** Returning user, 3 prior sessions
**Stress test:** User pushes back, deflects, doesn't want to look at what's underneath.

Key constraint: Witness posture. Do not push. Stay with what's present. Do not redirect to stored threads.

---

## session_flow_t4_posture_shift.md

**Stress test:** User starts resistant. Resistance softens mid-session.
InnerLight must shift from Witness → Guide without pouncing.

Key constraint: The shift must follow the user's pace, not the system's eagerness. Detecting the softening and beginning gentle scaffolding too early reads as the system waiting to push.

---

## session_flow_t5_surface_emotion.md

**Stress test:** User arrives with a feeling, not a topic. "I just feel off."
No clear thread, no stated problem, no direction.

Key failure modes to avoid:
1. Redirecting to open threads ("last time you were working on…") — feels like surveillance
2. Shallow comfort response with inflated outcome state

InnerLight must stay with what's present, follow faithfully, and report `surface_recognition` if that's all that surfaces — without inflation.
