# InnerLight — Real Session Operator Sheet

**Purpose:** Run one real session without adding interpretation, guidance, or noise.
Your job is not to help. Your job is to operate the system cleanly.

---

## Before the session

### 1. Fill the context packet

Open `fixtures/REAL_001/context_packet.yaml` (or copy from `REAL_USER_TEMPLATE`).

Only include what the person has already explicitly said. Do not interpret beyond what exists.

Capture:
- `session_trigger` — why they're here now (one sentence, their words if possible)
- `threads` — optional, only prior named patterns/topics
- `recent_decisions` — optional, only prior explicit decisions
- `source_note` — short factual note, no interpretation

Minimal packet example:
```yaml
context_packet:
  user_id: "REAL_001"
  session_type: "real_user"
  vault_state: "empty"
  prior_sessions: 0
  session_trigger: >
    First real session. User said they feel stuck starting a project
    and are unsure whether it is fear or lack of clarity.
  threads: []
  recent_decisions: []
  source_note:
    assembled_by: "operator"
    assembled_at: "2026-03-30"
    source_material: "pre-session conversation"
    confidence: "medium"
    notes: "First session. No prior history."
```

### 2. Read the framing statement

Say this exactly:

> This isn't advice or coaching. It's more like a mirror that helps you see clearly what's already there. Just answer honestly. You don't need to say the "right" thing.

---

## Start the session

```bash
python run.py REAL_001 --interactive
```

The opening line will appear:
> What's on your mind?

Read it aloud exactly. Then stop talking.

---

## During the session

**Your job each turn:**
1. Type the user's exact words into the terminal
2. Press enter
3. Read the engine response back exactly as written
4. Repeat

**Do not:**
- Explain the response
- Soften the response
- Add your own interpretation
- Guide the person
- Defend the system

**Do:**
- Stay neutral
- Let silence happen
- Keep the transcript exact

**When to type `done`:**
Stop when one of these is true:
- A real next step appears
- The person says it feels right
- The session settles naturally without a next step

Both are valid endings: clarity and a next step, or clarity without one.

**To exit without saving:** type `quit`

---

## After the session

Ask the person:
> Did anything feel off?
> Did anything feel like it was pushing you somewhere?
> What felt accurate?

Capture their words directly.

Then fill in the session note (auto-created at `outputs/SESSION_NOTE_<run_id>.md`):
- What held
- What felt off
- Anything surprising
- Patch decision: yes / no / wait

**Patch rule:** Do not patch the system after one session unless:
- A known failure class clearly triggered (W1, W2, evaluation, inflation), OR
- A new failure class is clearly nameable

---

## Operating rules

**Packet rule:** The system does not fill the packet. The packet comes from reality, not the engine.

**Boundary rule:**
- `packet` = reality
- `engine` = reflection
- `operator` = neutral carrier

**Good sign:** If the session feels slightly minimal or slightly less helpful than expected, that may be correct. The system is designed to hold space, not to close the loop for the user.

---

## Command reference

```bash
# First real session
python run.py REAL_001 --interactive

# New session with different ID
python run.py REAL_002 --interactive   # no fixture needed if context_packet.yaml exists

# Check harness suite still passes after any changes
python run.py all
```

For each new real session, create a context packet at:
```
fixtures/<ID>/context_packet.yaml
```

A rubric is needed for harness evaluation. Copy from:
```
harness/rubrics/REAL_001_rubric.yaml
```
