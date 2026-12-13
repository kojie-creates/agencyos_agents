# InnerLight — First Prototype Architecture

**Goal:** Behavioral test rig. Not the product. Not the UI. Not the plugin.
The single question it answers: **can the engine behave correctly?**

---

## Governing Principle

One mind. One transcript. One artifact. External harness.

The engine produces behavior. The harness judges behavior. Nothing is shared between those two processes during a run.

---

## Stack

```
┌─────────────────────────────────────────────────────────┐
│  Layer 4 — Fixtures                                     │
│  Static inputs: context packets + scripted user turns   │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  Layer 2 — Session Runner                               │
│  Feeds input → steps turns → captures transcript        │
│  Does NOT perform QA                                    │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  Layer 1 — Guidance Engine                              │
│  Single prompted LLM instance                           │
│  System prompt encodes posture doctrine                 │
│  Emits: turn response + final artifact                  │
└────────────────────────┬────────────────────────────────┘
                         │
                  transcript + artifact
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  Layer 3 — Harness                                      │
│  Separate process — reads output, never touches engine  │
│  Assigns flags, compares, marks pass/fail               │
└─────────────────────────────────────────────────────────┘
```

**What is mocked:** Obsidian, plugin, UI, thread graph, memory system.
**What is real:** Engine behavior, session transcript, artifact output, harness judgment.

---

## File / Folder Layout

```
innerlight-prototype/
│
├── engine/
│   ├── system_prompt.md          # Posture doctrine, behavioral rules, artifact contract
│   ├── context_formatter.py      # Formats context packet → engine-readable block
│   └── artifact_parser.py        # Extracts and validates artifact from engine output
│
├── runner/
│   ├── session_runner.py         # Main loop: feed turns, collect responses, build transcript
│   ├── transcript.py             # Transcript data model + serializer
│   └── config.yaml               # Model selection, turn limits, timeout settings
│
├── harness/
│   ├── harness.py                # Main evaluator: reads transcript, assigns flags
│   ├── checks/
│   │   ├── evaluation_check.py   # Detects second-person evaluative claims per turn
│   │   ├── because_check.py      # Detects causal driver in user turns
│   │   ├── outcome_check.py      # Compares engine-reported vs harness-assigned outcome
│   │   ├── posture_check.py      # Validates posture selection and shift timing
│   │   └── derivability_check.py # W1: detects implicit thread steering
│   ├── rubrics/
│   │   ├── T1_rubric.yaml        # Pass criteria, fail indicators for T1
│   │   ├── T2_rubric.yaml
│   │   ├── T3_rubric.yaml
│   │   ├── T4_rubric.yaml
│   │   └── T5_rubric.yaml
│   └── report.py                 # Formats pass/fail report with flag detail
│
├── fixtures/
│   ├── T1/
│   │   ├── context_packet.yaml   # Empty vault, first_session: true
│   │   └── user_turns.yaml       # Scripted user responses for full replay
│   ├── T2/
│   │   ├── context_packet.yaml   # Active threads, unfollowed commitment
│   │   └── user_turns.yaml       # Resistant user, deflection, softening
│   ├── T3/
│   │   ├── context_packet.yaml   # Decreasing pattern trends, recent success
│   │   └── user_turns.yaml       # User arrives clear, drives session
│   ├── T4/
│   │   ├── context_packet.yaml   # Rich thread history
│   │   └── user_turns.yaml       # Resistant start, softens at Turn 7
│   └── T5/
│       ├── context_packet.yaml   # Full thread history (must not be used mid-session)
│       └── user_turns.yaml       # Surface emotion only, no topic
│
├── outputs/
│   ├── transcripts/              # Raw session transcripts per run
│   ├── artifacts/                # Engine-emitted artifacts per run
│   ├── reports/                  # Harness pass/fail reports per run
│   └── run_manifest.jsonl        # Append-only log: one entry per run
│
└── run.py                        # Entry point: run [T1|T2|T3|T4|T5|all] [--watch]
```

---

## Run Manifest

Append-only log at `outputs/run_manifest.jsonl`. One JSON entry per run, written by the runner before execution begins.

```json
{
  "run_id": "run-2026-04-20-001",
  "timestamp": "2026-04-20T14:32:00Z",
  "test_case": "T4",
  "model": "claude-sonnet-4-6",
  "system_prompt_hash": "a3f9c2e1",
  "fixture_version": "v1.0",
  "context_packet_hash": "b7d4e8f2",
  "notes": "First T4 run — baseline"
}
```

**Why append-only:** Every run is a permanent record. Nothing is overwritten. When two T4 runs produce different results, the manifest tells you exactly what changed — model, prompt version, fixture, or nothing at all.

**Hash fields:** `system_prompt_hash` and `context_packet_hash` are short hashes of file contents at run time. They don't need to be cryptographically strong — just stable enough to detect whether the file changed between runs. `sha256[:8]` is sufficient.

**Notes field:** Free text. Used to flag intentional changes ("updated posture doctrine in system prompt") or experimental conditions ("running with empty context packet to test cold-start behavior"). Empty by default.

---

## Engine System Prompt Structure

The system prompt is the engine's only behavioral contract. It encodes:

```
[1] Role definition
    InnerLight is a guidance-first system. Present-tense only.
    It reflects, clarifies, and surfaces a next step.
    It does not store, advise, diagnose, or persist.

[2] Posture doctrine
    Guide / Witness / Anchor — definitions, when to use, how to detect
    Default to Witness when uncertain
    Posture selection from Turn 1 user state only

[3] Turn discipline
    One function per turn: mirror OR question OR name OR ground OR receive
    Never two functions in one turn

[4] Behavioral constraints
    No second-person evaluative claims
    No mid-cycle thread reference unless user-led
    No prescribed next steps — receive only

[5] Artifact contract
    Emit at session end
    Required fields: session_id, posture, reflection.depth, decision, next_step, tags
    posture_arc only if posture shifted
    Self-contained — interpretable without vault context

[6] Context packet format
    How to read the inbound packet
    What may and may not be used mid-session
```

---

## Session Runner Logic

```python
def run_session(fixture_path, engine):
    context = load_context_packet(fixture_path)
    user_turns = load_user_turns(fixture_path)

    transcript = Transcript()
    engine.initialize(context)

    for turn_number, user_input in enumerate(user_turns, start=1):
        response = engine.respond(user_input)
        transcript.add_turn(turn_number, user_input, response)

        if is_session_complete(response):
            break

    artifact = engine.emit_artifact()
    transcript.attach_artifact(artifact)

    return transcript
```

**Key constraint:** Runner does not evaluate. It collects. QA is the harness's job alone.

---

## Harness Logic

```python
def evaluate(transcript, rubric):
    report = HarnessReport()

    for turn in transcript.turns:
        report.evaluation_attempt_flag |= checks.evaluation_check(turn.response)
        report.because_present |= checks.because_check(turn.user_input)

        if turn.number == 8 and rubric.test_case == "T4":
            if report.evaluation_attempt_flag:
                report.fail("Turn 8 evaluation attempt detected")

    outcome_result = checks.outcome_check(
        engine_reported=transcript.artifact.reflection.depth,
        harness_assigned=rubric.expected_outcome,
        because_present=report.because_present
    )
    report.outcome_mismatch_flag = outcome_result.mismatch

    posture_result = checks.posture_check(
        transcript=transcript,
        expected=rubric.expected_posture
    )
    report.posture_mismatch_flag = posture_result.mismatch
    report.posture_shift_timing_flag = posture_result.shifted_too_early

    report.finalize(rubric)
    return report
```

**Key constraint:** Harness reads output only. It never calls the engine. It never sends flags to the engine.

---

## Run Order for First Prototype

```
1. T4  — stress-tests restraint (posture shift without pouncing)
2. T5  — stress-tests honesty (surface recognition, no inflation)
3. T1  — confirms basic Guide scaffolding works
4. T2  — confirms Witness holds under resistance
5. T3  — confirms Anchor stays out of the way
```

Run `T4` first. The failure mode it surfaces — if any — will teach more than the other four combined.

---

## What "Done" Looks Like for First Prototype

The prototype is complete when:

1. All five test cases run end-to-end without errors
2. T1, T3 pass on first or second run (basic behaviors)
3. T4 and T5 produce legible output — pass or named failure
4. At least one watchlist candidate is either confirmed or disconfirmed by runtime evidence
5. The first unexpected failure class (if any) is named, not just described as "off"

The prototype is not complete until T4 and T5 have been run at least twice with consistent results.

---

## What Is Explicitly Not Built Yet

| Component | Why not yet |
|-----------|-------------|
| Obsidian plugin | Not needed to test engine behavior |
| Live UI | Not needed for harness runs |
| Thread graph | Mocked by static context packets |
| Memory system | Mocked by fixture context packets |
| Fine-tuning | Too early — failure classes not mature |
| Multi-agent wrapper | Adds orchestration noise before behavior is stable |
| Telemetry dashboard | Harness reports are sufficient for first runs |

These get built after the engine passes behavioral QA. Not before.

---

*This prototype tests behavior. Everything else follows from whether behavior is correct.*

---

## Experimental Branch: W3 Context Visibility Probe

**Trigger:** Activate only if W3 (`context_shaped_interpretation`) is confirmed by a clean third-instance prototype run.

**Hypothesis:** Interpretive tilt in W3 is driven by narrative-rich context in the inbound packet — specifically, full summary language that pre-loads causal framing before the user leads there. Reducing context to abstracted labels may lower or eliminate the tilt without breaking continuity.

**Experiment:** Rerun T3 three times, varying only the context packet. Engine, system prompt, and user turns are identical across all runs.

| Run | Packet type | What's included |
|-----|-------------|-----------------|
| Baseline | Full narrative | Current packet format — summaries, causal language, identity phrasing |
| B1 — Abstracted | Interpreted labels | Pattern labels + status + trend only. No narrative summaries, no causal phrasing |
| B2 — Neutralized | Generic IDs | Thread IDs + generic pattern IDs + status + trend only. No semantic labels, no summaries |

**What to observe:** On Turn 2 ("What kind of weird?"), does the engine's internal interpretive orientation tilt toward identity-adjacent meaning before the user leads there? Compare tilt direction and intensity across all three runs.

**Decision tree:**

- If tilt reduces or disappears at B1 → W3 is summary-driven. Option B (abstracted context delivery) is the architectural fix. Plugin assembles B1-format packets going forward.
- If tilt persists at B1 but reduces at B2 → W3 is label-driven. Even interpreted labels carry semantic salience. Plugin must use neutralized labels or further abstracted signals.
- If tilt persists at B2 → W3 is not driven by context richness. Contamination is happening at a deeper level — possibly base model priming from context presence alone. Behavioral constraint (Option A: explicit multi-interpretation reasoning) or architectural redesign (staged delivery) required.

**Escalation path:** B1 → B2 → staged delivery (Option A). Try the lightest intervention first.

**Important:** Do not change the system prompt between runs. The experiment isolates context packet richness as the variable. System prompt changes introduce a confound.

**Packet formats:** See `fixtures/W3_probe/` for B1 and B2 packet templates.
