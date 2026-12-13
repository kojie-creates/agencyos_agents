## Work Item: WQ-058 — High-Leverage Execution Surfaces (Attraction Model)

**Status:** findings complete — ready for Product / Architecture review
**Owner:** Product / Architecture
**Source:** Architecture discussion following WQ-057 (execution enforcement)

---

### Context

WQ-057 established enforcement at `_route_command()` — the system now gates its own
actions when continuation is invalid. WQ-058 asks a different question:

> Where do users *want* to route execution through InnerLight because doing so produces
> a better outcome than going around it?

Enforcement is the floor. Attraction is the ceiling.

---

## Surface Analysis

### Surface 1 — Signal-Anchored Communication Drafting

**User context:**
The user has just completed a resolve-type session. They know what they need to say —
to a manager, a partner, a collaborator. The clarity is real. They close InnerLight and
write the message elsewhere.

**Current behavior (outside InnerLight):**
User drafts in email, Slack, Notes. The message is written from whatever emotional state
the act of writing triggers — not from the resolved signal. The clarity from the session
degrades immediately on contact with a blank draft.

**Friction / failure points:**
- The resolve disappears when the tool changes. The user who was Sovereign in InnerLight
  becomes a slightly anxious writer in Gmail.
- There is no signal anchor in the draft. The message drifts toward what's safe rather
  than what's true.
- Users frequently re-open InnerLight after drafting to re-read what they resolved — but
  by then the draft is already written.

**How InnerLight improves the outcome:**
- The archetype is live. Drafting as Sovereign produces different language than drafting
  as a generic professional.
- The resolve context is present. The signal that produced the resolve can shape the
  opening, the ask, the close.
- The ORIN-BLADE pairing is active. Orin holds what the user actually wants to say.
  Blade removes what obscures it.
- Memory is available. Prior facts (Tier 4) about this relationship or context can surface.

**Why the user would choose it:**
The first draft written through InnerLight is noticeably different. Not formatted
differently — *voiced* differently. It sounds like the person at their clearest, not
the person at their most managed. That's immediately felt, not explained.

**Alignment with existing architecture:**
- email-drafter skill already exists and can be invoked with signal context
- Tier 4 persistent context carries facts about relationships and patterns
- Archetype is live in every general conversation turn

---

### Surface 2 — Pre-Decision Signal Check

**User context:**
User is about to make a significant choice — a hire, a commitment, a strategic pivot.
They have analysis. They may have a gut feeling. They act.

**Current behavior (outside InnerLight):**
Decision happens in a meeting, a spreadsheet, a conversation. The signal the user is
actually carrying into the decision — their real state — is not part of the input.
They decide from the surface layer.

**Friction / failure points:**
- Users frequently act from fear or urgency signals labeled as insight or certainty.
- Post-decision regret correlates highly with not knowing what signal they were in when
  they decided.
- The decision is made. The signal that drove it is invisible.

**How InnerLight improves the outcome:**
- Running a signal pass before deciding surfaces what's actually driving the choice:
  is this a decision signal (Sovereign) or a boundary signal (Protector) or a care
  signal (Steward)?
- The system doesn't make the decision. It names what the person is carrying into it.
- Users who know they're in a boundary signal when they think they're in a decision
  signal make better decisions — or correctly delay.

**Why the user would choose it:**
"I thought I was being strategic. InnerLight showed me I was protecting. Different
decision." That outcome — getting the signal right before acting — is something users
will return for consistently once they experience it once.

**Alignment with existing architecture:**
- Signal engine already classifies decision vs. boundary vs. care signals
- /advice command surfaces structured guidance
- Continuation validator could detect if a new resolve follows quickly
  (experiment starts → decision logged)

---

### Surface 3 — Commitment Logging and Experiment Continuity

**User context:**
User has resolved to take an action — a conversation, a commitment, a first step.
The session ends. The commitment exists only in the conversation history.

**Current behavior (outside InnerLight):**
Commitment drifts. Two days later the user hasn't acted. They're not sure why.
The signal that produced the resolve is gone. The resistance that prevented action
never got named.

**Friction / failure points:**
- No anchor exists between intent and outcome.
- InnerLight currently has no surface for: "you resolved to do X — did you?"
- Users return with the same signal patterns because unresolved commitments recirculate.

**How InnerLight improves the outcome:**
- A logged commitment becomes part of the experiment record. The continuation validator
  can surface it: "Last time you were in this signal, you committed to X."
- Return visits gain continuity. The system is not starting over — it is resuming.
- Unresolved commitments become signal input: why didn't you act? What does that surface?

**Why the user would choose it:**
The experience of InnerLight *remembering* a commitment — and asking about it — without
judgment, without reminding as pressure — is qualitatively different from any other tool.
It's the system functioning as a genuine thinking partner across time, not a conversation
that ends when the tab closes.

**Alignment with existing architecture:**
- /remember command already provides semantic persistence (Tier 4)
- Experiment record (ExperimentRecord) already tracks turn count and originating signal
- Continuation validation already runs checkpoint at user return
- The gap: commitment logging is not currently surfaced as a distinct action

---

### Surface 4 — Skill Invocation with Signal Context

**User context:**
User wants to use a specific InnerLight skill — email-drafter, work-item-generator,
observation-memo-writer. They invoke it cold.

**Current behavior (outside InnerLight):**
The skill executes in context isolation. The email-drafter doesn't know the user is
Weaver. The work-item-generator doesn't know the user just resolved a boundary signal.
The output is generically competent, not signal-aligned.

**Friction / failure points:**
- Skill output sounds like InnerLight in general, not like the person in their current
  archetype.
- Users sometimes feel the skill output doesn't quite fit — but can't name why. It's
  because the voice is not aligned with their current signal state.
- No continuity between what just happened in conversation and what the skill produces.

**How InnerLight improves the outcome:**
- When skill invocation routes through InnerLight signal context, the skill inherits
  the archetype and the resolve signal.
- The email-drafter writes from Sovereign or Steward depending on what the session
  established, not from a generic professional template.
- Skill output becomes a direct expression of the user's resolved state, not a service
  performed for them.

**Why the user would choose it:**
The output is better. Not marginally — perceptibly. The skill sounds like the user
after a good session, not the user on a random Tuesday.

**Alignment with existing architecture:**
- Signal context block is already built and available in _handle_general_conversation()
- Skills system exists and is active
- The gap: skill invocations don't currently receive signal context passthrough

---

### Surface 5 — Entry Point Before External Execution

**User context:**
User is about to start a work session, a meeting, a difficult conversation, a creative
sprint. They have a to-do list. They don't know what they're carrying into it.

**Current behavior (outside InnerLight):**
They start. Whatever signal they're in — anxiety, clarity, urgency, grief —
gets folded into the work without being named. The work output reflects the signal,
but the user can't see it.

**Friction / failure points:**
- Creative and strategic work is highly signal-dependent. An insight session while
  in a care signal produces different output than while in a creation signal.
- Users frequently over-commit during urgency signals and under-commit during boundary
  signals — neither with awareness.
- The output of a two-hour work session reflects the signal the user was in. That signal
  was never examined.

**How InnerLight improves the outcome:**
- A 2-minute signal pass before starting names what the user is carrying in.
- If the signal is misaligned with the work (e.g., care signal before a strategic session),
  the user can choose: adjust, proceed with awareness, or delay.
- The choice is theirs. InnerLight doesn't block. It shows.

**Why the user would choose it:**
The habit forms quickly: "I used to just start. Now I check. My work is different when
I know what state I'm in."

**Alignment with existing architecture:**
- Signal engine handles this natively — a signal pass is what a general conversation turn is
- No new infrastructure needed — this is a usage pattern, not a new feature

---

## Comparative Scoring

Scored against 5 explicit criteria. Scale: 1–5. Category risk: LOW / MED / HIGH.

| Surface | Pain Intensity | Frequency | Immediacy | Arch Fit | Category Risk |
|---|---|---|---|---|---|
| 1. Comm drafting | 2 | 5 | 3 | 5 | **HIGH** |
| 2. Pre-decision check | 5 | 3 | 2 | 4 | LOW |
| 3. Commitment continuity | 4 | 3 | 1 | 2 | Low |
| 4. Skill context | 1 | 3 | 4 | 3 | **HIGH** |
| 5. Entry before execution | 2 | 4 | 2 | 5 | Medium |

**Category risk note:** Surfaces 1 and 4 both lead with output quality as the attractor.
That puts InnerLight in the same category as every AI assistant that drafts better or
produces cleaner skill output. That is not InnerLight's differentiation.

InnerLight's differentiation is signal clarity before action — not downstream output quality.
Leading with a drafting surface inverts the category.

---

## Selected Initial Surface (Revised)

**Surface 2 — Pre-Decision Signal Check**

**Why this, not Surface 1:**

Surface 1 was selected in the first pass for implementation convenience: email-drafter
exists, signal context is live, the connection is short. Those are real strengths — but
they answer the wrong question. The right question is: what surface creates the most
irreplaceable pull?

Surface 1's failure mode: users start describing InnerLight as "the tool I use to write
better emails." That is a positioning failure. It reduces InnerLight to an output tool.
Every AI assistant produces better drafts. InnerLight's gravity is not output quality.

Surface 2's failure mode: the user makes a decision from a signal they didn't examine.
"I said yes from a boundary signal." "I committed from urgency, not clarity." Users
already have this story. They can name instances. The pain is real, attributable, and
recurring.

**What Surface 2 does that no other tool does:**
It names what the user is carrying into a decision before they make it. Not a pros/cons
list. Not an AI recommendation. The *signal* — the actual emotional and cognitive
state driving the choice. That requires a signal engine. Nothing else has one.

**Why the user would choose it:**
The first time a user realizes "I was in a boundary signal when I thought I was being
strategic" — that's not a productivity insight. That's a self-knowledge event. That
creates gravity that output quality cannot match.

The habit: "Before I decide anything significant, I run the signal." That's a different
relationship with InnerLight than "I use it to draft emails."

**What needs to happen:**
- Clearer entry pattern for pre-decision use — the signal pass is already what a
  general conversation turn is; it just needs framing
- /advice already provides structured guidance after signal resolution
- No new architecture required — this is entry behavior, not infrastructure

**Tradeoff:**
Immediacy is lower than Surface 1. The value is preventive — felt at outcome time,
not instantly in session. This is real. Mitigated by: users who have the "I decided
from the wrong signal" experience once will return. The habit cost of Surface 2 is
higher but the stickiness is deeper.

---

## Surface 1 — Correct Position

**Communication drafting moves to second**, not because it's wrong but because it's
downstream of signal clarity, not the entry point into it. It belongs as an extension
of a pre-decision or post-resolve session — not the lead attractor.

Once a user understands InnerLight via Surface 2 (pre-decision), drafting through it
becomes an obvious extension: "I just got clear, now I want to write from that place."
The sequence is right. The order was inverted.

---

## Surface 3 — Long-Term Wedge

**Commitment logging / experiment continuity** is the highest-compounding surface in
the full product picture. When users return and InnerLight surfaces: "last time you
were in this signal, you committed to X — did that happen?" — that is the feature
that makes InnerLight irreplaceable across time, not just within a session.

It requires architecture work (cross-session experiment persistence). Worth scoping as
a follow-on work item after Surface 2 is established.

---

## Why Users Would Choose It

Not because InnerLight requires them to.
Because the decision they made after checking their signal was different — and better —
than the decision they would have made without it. And they know it.

That's the attraction model: **one signal check that changed a decision is worth a habit**.

---

## Design Principle Reminder

> Execution is not forced. It is chosen.
> InnerLight becomes the preferred path by improving the quality of action.

The quality of action is not output quality. It is decision quality.
That's the distinction the initial selection missed.

---

## Handoff

**To:** Product / Architecture
**For:**
1. Confirm or challenge revised selection (Surface 2 as initial attraction surface)
2. Decide whether to scope a work item for clearer pre-decision entry pattern
3. Consider scoping Surface 3 (commitment continuity) as a follow-on — requires
   cross-session experiment persistence, highest long-term compounding value
