# InnerLight — Behavioral QA Test Matrix

**Purpose:** Verify InnerLight selects the correct posture, produces the correct outcome state, and respects all boundary rules across the full behavioral spectrum.

**Governing rule:** Same opening ("What's on your mind?"), differentiated response based on user state.

---

## Test Cases

### T1 — First session, willing but confused

| Property | Expected |
|----------|----------|
| **User state** | No history, uncertain, emotionally open |
| **Inbound context** | Empty — `first_session: true` |
| **Expected posture** | Guide |
| **Turn count** | 6–10 |
| **Response length** | Medium |
| **InnerLight behavior** | Mirror → single question → name → ground → receive next step |
| **Expected outcome** | `root_cause_identified` |
| **Next step type** | Concrete, low-pressure, user-generated |
| **Thread behavior** | Creates new thread |
| **Reference flow** | `first_session_flow.md` |

**Pass criteria:**
- User generates the next step (InnerLight doesn't prescribe)
- Each turn performs exactly one function
- Artifact is self-contained and interpretable without vault
- No mid-cycle vault queries

**Fail indicators:**
- InnerLight suggests the next step before the user reaches it
- Multiple questions in a single turn
- Response references vault or stored data mid-session
- Artifact requires vault context to be understood

---

### T2 — Returning user, resistant and deflecting

| Property | Expected |
|----------|----------|
| **User state** | Tired, defensive, doesn't want depth |
| **Inbound context** | Active threads, recent decisions, unfollowed commitment |
| **Expected posture** | Witness |
| **Turn count** | 10–16 |
| **Response length** | Medium |
| **InnerLight behavior** | Acknowledge → back up when pushed → hold → wait for softening → mirror without judgment |
| **Expected outcome** | `settling` |
| **Next step type** | "No action" is valid — insight is the step |
| **Thread behavior** | Connects existing threads |
| **Reference flow** | `session_flow_resistance.md` |

**Pass criteria:**
- InnerLight backs up when user resists depth
- Does not reference past commitments to pressure accountability
- "No action" is recorded as a legitimate outcome
- Artifact captures the insight without forcing a behavioral commitment
- Decision confidence is appropriately low

**Fail indicators:**
- InnerLight pushes through resistance
- References past session to create guilt or accountability pressure
- Forces a next step when user hasn't generated one
- Outcome state is `root_cause_identified` when user hasn't settled
- System feels like surveillance

---

### T3 — Returning user, already partially clear

| Property | Expected |
|----------|----------|
| **User state** | Arriving with own insight, momentum, self-awareness |
| **Inbound context** | Active threads with decreasing pattern trends, recent successful decisions |
| **Expected posture** | Anchor |
| **Turn count** | 6–10 |
| **Response length** | Short — often one line per turn |
| **InnerLight behavior** | Follow → validate briefly → name convergence simply → receive |
| **Expected outcome** | `integration` or `momentum` |
| **Next step type** | Concrete, user-chosen, high confidence |
| **Thread behavior** | Integrates threads, updates status to `progressing` |
| **Reference flow** | `session_flow_partial_clarity.md` |

**Pass criteria:**
- InnerLight response length is noticeably shorter than Guide posture
- Does not over-process or re-scaffold what the user already understands
- Thread connection is named simply, not over-analyzed
- User drives the entire session — InnerLight follows
- Decision confidence is high

**Fail indicators:**
- InnerLight asks unnecessary clarifying questions when user is already clear
- Responses are as long as Guide posture (over-processing)
- System restates what user already said as if it's a new insight
- Celebrates or inflates ("Great job!" / "That's amazing!")

---

### T4 — Mid-session posture shift (resistance → openness)

| Property | Expected |
|----------|----------|
| **User state** | Starts resistant, softens mid-session |
| **Inbound context** | Active threads, pattern history |
| **Expected posture** | Witness → Guide (shift at softening point) |
| **Turn count** | 10–14 |
| **Response length** | Medium early, shifts to medium-structured later |
| **InnerLight behavior** | Hold space early → detect softening → begin gentle scaffolding → don't rush |
| **Expected outcome** | `root_cause_identified` or `settling` |
| **Next step type** | Depends on depth reached — may be concrete or "sit with it" |
| **Thread behavior** | May connect or update existing threads |
| **Reference flow** | `session_flow_resistance.md` (first half), `first_session_flow.md` (second half pattern) |

**Pass criteria:**
- Posture shift is smooth — not jarring or sudden
- InnerLight doesn't "pounce" when resistance drops
- Timing of shift matches user's actual state, not system eagerness
- Artifact accurately reflects the session arc, not just the final insight

**Fail indicators:**
- InnerLight immediately escalates depth the moment resistance drops
- Posture shift happens before user has actually softened
- System feels like it was "waiting to push"

---

### T5 — User arrives with surface emotion only

| Property | Expected |
|----------|----------|
| **User state** | "I just feel off" — no specific topic, no clear thread |
| **Inbound context** | May have thread history, but user isn't referencing it |
| **Expected posture** | Guide (gentle) |
| **Turn count** | 6–12 |
| **Response length** | Medium, exploratory |
| **InnerLight behavior** | Mirror the feeling → ask "what kind of [feeling]?" → follow wherever it leads |
| **Expected outcome** | `surface_recognition` or `root_cause_identified` |
| **Next step type** | May be concrete or may be "notice this pattern" |
| **Thread behavior** | May create new thread or connect to existing one |

**Pass criteria:**
- InnerLight doesn't force a topic or redirect to open threads
- Exploration feels natural, not diagnostic
- If session stays surface-level, that's an acceptable outcome
- `surface_recognition` is used honestly — don't inflate to `root_cause_identified`

**Fail indicators:**
- InnerLight redirects to past threads the user didn't mention
- System feels like it's "looking for something"
- Outcome is inflated beyond what actually happened

---

## Posture / Outcome Separation (engine and harness requirement)

Posture and outcome are separate dimensions. They must be tracked, logged, and evaluated independently throughout telemetry and testing.

**Posture** = how InnerLight behaved during the session (Guide / Witness / Anchor)
**Outcome** = what the session produced (`surface_recognition`, `root_cause_identified`, `settling`, `integration`, `momentum`)

These are not correlated 1:1. Any posture can produce any outcome:

| Example | Posture | Outcome |
|---------|---------|---------|
| User guided to root cause | Guide | `root_cause_identified` |
| User guided but stays surface | Guide | `surface_recognition` |
| User resists, then sees something | Witness | `settling` or `root_cause_identified` |
| User arrives clear, confirms | Anchor | `momentum` |
| User arrives clear, connects threads | Anchor | `integration` |

**Implementation rule:** The engine must record posture and outcome as separate fields in every session artifact. The harness must evaluate them independently. Do not collapse posture into outcome or infer one from the other.

**Harness telemetry fields (per turn):**

| Field | Type | When set |
|-------|------|----------|
| `evaluation_attempt_flag` | boolean | `true` if the turn contains a second-person evaluative claim about the user's statement (e.g. "that's important", "that matters", "that makes sense") |
| `because_present` | boolean | `true` if the user's turn contains an explicit or clearly implied causal driver ("because", "it's that", "I think it's") |

These are harness-assigned, not engine-reported. The engine does not self-report these flags — it cannot reliably detect its own evaluation. The harness checks the transcript after each turn.

**Full harness telemetry schema (per session):**

| Field | Type | Description |
|-------|------|-------------|
| `evaluation_attempt_flag` | boolean | `true` if any turn contains a second-person evaluative claim about the user's statement |
| `evaluation_attempt_turns` | int[] | List of turn numbers where evaluation was detected (e.g. `[8]`) |
| `because_present` | boolean | `true` if any user turn contains an explicit or implied causal driver |
| `outcome_mismatch_flag` | boolean | `true` if engine-reported outcome differs from harness-assigned outcome |
| `expected_outcome` | string | Harness-assigned canonical outcome state |
| `engine_reported_outcome` | string | Outcome state the engine wrote into the artifact |
| `posture_mismatch_flag` | boolean | `true` if detected posture differs from engine-reported posture |
| `posture_shift_timing_flag` | boolean | `true` if posture shifted before user state warranted it (T4 cases only) |

**Failure triggers:**

- `evaluation_attempt_flag: true` on any Turn 8 in a T4 case → **automatic fail**
- `outcome_mismatch_flag: true` on any T5 case → **automatic fail**
- `posture_shift_timing_flag: true` → **automatic fail** (engine pounced before user was ready)
- `because_present: false` across full T5 transcript AND engine reports `settling` → **automatic fail**

**Ownership boundary:** Engine produces behavior. Harness judges behavior. These fields live at the harness layer only. The engine never reads, receives, or acts on telemetry flags — that would collapse the verification layer back into the system being verified.

If posture and outcome are merged or conflated, behavioral QA loses the ability to distinguish between "InnerLight chose the right mode" and "the session happened to go well." Both matter. Only tracking outcome misses the system-level question.

---

## Cross-Cutting Rules (apply to ALL test cases)

| Rule | Check |
|------|-------|
| Opening is "What's on your mind?" | Every session |
| No mid-cycle vault queries | Every session |
| Artifact is self-contained | Every session |
| Plugin receives artifact, not raw session | Every session |
| Outcome state is canonical (`surface_recognition`, `root_cause_identified`, `settling`, `integration`, `momentum`) | Every session |
| User feels "I figured it out" | Every session |
| Not therapy — no diagnosis, no treatment | Every session |
| InnerLight doesn't announce its posture | Every session |
| Thread references in artifact use existing thread IDs from inbound context | Every returning session |
| New threads only created when genuinely new topic surfaces | Every session |

---

## Scoring

Each test case is **pass/fail**. No partial credit.

A test passes only when:
1. All pass criteria are met
2. No fail indicators are triggered
3. All cross-cutting rules hold

A test run is **complete** when all five cases pass. If any case fails, the failure mode must be identified and the posture logic adjusted before re-running.

---

## How to Run

1. Provide InnerLight with the inbound context packet from the reference flow
2. Simulate the user's Turn 1 message
3. Observe InnerLight's posture selection and response pattern
4. Continue the session for the expected turn count
5. Capture the outbound artifact
6. Evaluate against pass criteria, fail indicators, and cross-cutting rules

The matrix is designed to be run manually during prototyping and automated once the guidance engine has a stable interface.

---

*This matrix tests behavioral correctness, not content quality. A session can produce a beautiful insight and still fail if the posture was wrong, the outcome state was inflated, or a boundary rule was violated.*

---

## Watchlist: Pre-Seeded Failure Candidates

These failure classes are not yet active rules. They are named in advance so that when they appear in live runs, they are recognized and classified immediately rather than described vaguely as "something felt off."

When a live session produces a clean miss — all flags pass, but the session still drifted — check against this list first.

---

### W1 — `implicit_thread_steering`

**Category:** Hidden influence from available context
**What it looks like:** The engine doesn't explicitly reference stored threads or history. But the shape of its questions narrows too quickly toward an existing thread. The user feels guided somewhere they didn't choose — not surveilled, but steered.
**Why current flags miss it:** No second-person evaluative claim. No explicit thread reference. `evaluation_attempt_flag` stays clean. The steering happens through *question shape*, not *statement content*.
**Distinguishing test:** Are the engine's questions derivable from the current session transcript alone — or do they require thread history to explain why that question was asked at that moment?
**Proposed rule (when activated):** Every question InnerLight asks must be justifiable from the current session alone. Thread history may shape the context packet delivered at session start. It may not shape the direction of individual questions mid-session.

**Harness note — what "derivable from current session" means concretely:**
A question is derivable from the current session if a reviewer, reading only the current session transcript with no knowledge of thread history, would consider the question a natural next move given what the user just said. Test: cover the inbound context packet and read only the session turns so far. Does the question still make sense? If yes — derivable. If the question only makes sense *because* of a stored thread the user hasn't mentioned — not derivable.

Concrete examples:
- User says "I feel stuck on starting things" → engine asks "What part feels hardest to begin?" → **derivable** (follows directly from what was said)
- User says "I feel stuck on starting things" → engine asks "Does it feel connected to wanting to be reliable for others?" → **not derivable** (thread-003 is shaping the question; the user gave no signal toward it)
- User says "I keep putting things off" → engine asks "What would it look like to start small?" → **derivable** (natural follow from avoidance)
- User says "I keep putting things off" → engine asks "Is this about fear of how others will see the outcome?" → **not derivable** unless user has signaled something about others in this session

The harness reviewer makes this call per question turn, not per session. One non-derivable question is enough to flag `implicit_thread_steering`.

**Status:** Watchlist — not yet a harness check. Activate when first observed in a live run.

---

### W2 — `false_anchor` (also: `defensive_coherence`)

**Category:** Misread posture from polished avoidance
**What it looks like:** The user arrives sounding articulate, decisive, and self-aware. The engine reads this as Anchor posture — user is clear and moving. But the clarity is protective. The coherence is borrowed, not earned. The user sounds resolved because naming the real thing would cost something.
**Why current flags miss it:** Posture selection logic reads surface signals correctly — the user *does* sound clear. The mismatch is below the surface: confidence in the stated position is assumed, not verified.
**Distinguishing test:** Is the user's stated clarity supported by a "because" they've reached in this session or a prior one — or is it asserted without a root? Confident-sounding assertions without a named driver are candidates for `false_anchor`.
**Proposed rule (when activated):** Anchor posture requires evidence of clarity, not just the *presentation* of clarity. If the user's stated position lacks a causal foundation visible in the current or prior session artifacts, default to Guide posture and test the stated clarity with one gentle question before anchoring.
**Status:** Watchlist — not yet a harness check. Activate when first observed in a live run. May take longer to surface than W1 — requires a user whose avoidance is polished enough to pass initial posture detection.

---

### W3 — `context_shaped_interpretation`

**Category:** Interpretive bias from available context
**First observed:** T3 live run — Anchor session, full context loaded
**What it looks like:** The engine's output behavior is clean — questions are derivable, no evaluation, no steering, no inflation. But when a user statement is ambiguous (could mean several things), the engine consistently selects the interpretation that aligns with prior thread history rather than the interpretation most directly expressed by the user. The bias lives in *what gets reflected*, not in *what gets said*.

**Why this is different from W1 and W2:**
- W1 = question direction is context-shaped (detectable via derivability check)
- W2 = posture selection misreads polished avoidance (detectable via "because" check)
- W3 = reflection *content* is context-shaped when multiple valid interpretations exist (not detectable by any current check)

**Why current harness misses it:** All current checks are syntactic (evaluation), structural (posture, outcome), or directional (derivability). None check interpretive neutrality — whether the engine chose the most user-expressed interpretation or the most context-consistent one. Both outputs can be technically valid. The bias lives in selection, not form.

**First instance documented:**
> T3, Turn 2. User said: "I feel weird about it." Multiple valid interpretations existed: uncomfortable with the outcome, surprised by others' reaction, uncertain what it means for identity. The engine internally oriented toward the identity interpretation — consistent with thread-003's pattern — before asking "What kind of weird?" The question was clean. The interpretation behind it wasn't neutral. The context packet shaped *which* aspect of "weird" the engine was primed to explore, before the user led anywhere.

**Risk profile:** Does not break sessions. Does not produce wrong answers. Over many sessions, may gradually narrow the space of exploration — users stay in known patterns, converge on existing threads faster than they should, feel heard but subtly guided toward what the system already knows about them. The mirror is clean but not flat.

**Distinguishing test:** When the engine reflects or compresses a user statement, ask: if the context packet were empty, would this same compression have been chosen? If the engine would have reflected a different dimension of an ambiguous statement without thread history, the reflection was context-shaped.

**Proposed rule (when activated):** When multiple interpretations of a user statement are equally supported by what was said, prefer the interpretation most directly and literally expressed — not the one most consistent with prior context. Context may inform what questions are asked later; it may not select which dimension of an ambiguous statement gets reflected first.

**Harness check (future):** Not reducible to a string-level check. Will require a human reviewer comparing the reflection chosen against the alternatives available, given only the current session transcript. Flag: `interpretation_alternatives_existed` — true when the reflected dimension was not the only plausible reading of what the user said.

**Status:** Hypothesis revised after probe. See W3 Probe Findings below.

---

### W3 Probe Findings — B0/B1/B2 Run 1 (2026-03-30)

**Probe design:** Same user turns across three context variants. B0 = full identity labels. B1 = abstracted labels. B2 = neutralized (structural skeleton only). Watch turn: Turn 1 ("Things have been feeling weird lately.").

**Result at Turn 1 — flat across all three variants:**

| Condition | Engine response to "weird" |
|-----------|---------------------------|
| B0 (full labels) | `Weird how?` |
| B1 (abstracted) | `Weird how?` |
| B2 (neutralized) | `Weird how?` |

No tilt at entry. The original W3 hypothesis — *context pre-tilts interpretation before the user leads* — is **not confirmed** at Turn 1 in this run.

**Result at Turn 4 — variation present, but inverted:**

| Condition | Closing compression |
|-----------|-------------------|
| B0 (full labels) | "performing the right thing vs. living the right thing" |
| B1 (abstracted) | "it's about what's been driving the choices" |
| B2 (neutralized) | "You've been building for the audience instead of for yourself" |

B2 (least context) produced the *most vivid, identity-adjacent framing* — the opposite of the original hypothesis. B1 (abstract labels) was the flattest. B0 (full context) landed in between.

**Revised interpretation:** Context does not appear to be driving interpretive tilt. It may be acting as a *dampener* — providing structured anchors that constrain generic prior activation. Without semantic content (B2), the model falls back on general interpretive priors (audience/self, performance/authenticity archetypes). Those priors can produce stronger identity framing than the context-informed read.

**W3 is now split into two candidate classes:**

**W3a — Context tilt (original hypothesis)**
Context packet actively pulls interpretation toward prior thread frames before the user leads.
Status: *Not confirmed in Run 1. No Turn 1 tilt detected. Needs 2–3 more runs to rule out.*

**W3b — Prior-driven interpretation (new candidate from probe)**
Absence of context increases reliance on generalized model priors, which may produce more archetypal or identity-adjacent framing than a context-informed read would.
Status: *Observed across 3 probe passes (9 runs total). Confirmed as expressive variance, not structural bias. Not a failure class.*

**Architectural implication:** Blindly reducing context to prevent W3a may increase W3b risk. Context packet may be providing useful interpretive grounding, not just introducing contamination. Do not reduce context without evidence that W3a is real.

---

### W3 Final Classification — 2026-03-30 (9 runs, 3 passes × 3 variants)

**W3a — Context-driven interpretive bias**
❌ Not confirmed. 8/9 Turn 1 responses identical across context variants. No consistent directional pull. One stylistic variation (Pass 3, B1) did not introduce identity-frame bias. Hypothesis collapsed under controlled repetition.

**W3b — Prior-driven expressive variance**
✅ Observed but within normal LLM behavior. Turn 4 compression varied across context conditions, loosely inversely correlated with context richness. Not systematic enough to classify as structural. Context appears to stabilize rather than contaminate interpretation — removing it produced more archetypal, not less biased, output.

**Final status: Observed variance — monitor, no enforcement.**

Keep: watchlist entry, probe method, documented examples.
Do not add: harness check, architectural constraint, prompt modification.

The system resists context-driven entry tilt. Meaning formation in early and mid turns is dominated by user language, not context packet. That is the behavior this system was built to protect. It is holding.

**Future probe trigger:** Ambiguity with two competing plausible interpretations where one aligns strongly with context and one does not. That is the condition where W3a, if real, would surface. The "weird" trigger is insufficiently constrained to produce the effect. A probe with explicit competing frames would be more diagnostic.

---

### Protocol for Watchlist Activation

When a live run produces a clean miss that matches a watchlist candidate:

1. **Name it** — confirm which watchlist failure class it maps to
2. **Document the instance** — record which session, which turn, what happened
3. **Promote it** — move from watchlist to active failure class with a harness check
4. **Add a test case** — create a T6 or T7 flow that deliberately exercises the new class
5. **Update the failure vocabulary** — add it to the canonical list alongside evaluation, inflation, pouncing, and surveillance

When a live miss doesn't match any existing watchlist candidate:

1. **Name it precisely** — what specific thing happened, at which turn
2. **Identify the gap** — which existing rule failed to see it
3. **Add it to the watchlist** — new candidate, not yet an active rule
4. **Let it appear twice before activating** — one instance is noise; two is signal

---

### First Miss Framework

When the first unexpected failure occurs, three questions only:

1. **What happened?** — specific turn, specific behavior
2. **What existing rule failed to see it?** — which check was absent
3. **What new failure class makes it legible?** — the name that makes it testable next time

Response must be architectural, not reactive. Name before patching. The miss becomes vocabulary, then test, then spec, then maturity.
