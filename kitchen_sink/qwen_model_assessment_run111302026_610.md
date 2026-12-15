# Qwen3.5-9B: Pi vs OpenWork Harness Assessment

**Run ID:** run111302026_610
**Model:** qwen/qwen3.5-9b
**Harnesses:** Pi, OpenWork
**Control:** Pi + Gemma (NOT PROVIDED, see Limits)
**Source:** Two pasted self-assessment responses. No logs, no tool traces.

---

## Verdict

No clean ranking possible. The two responses answer different questions.

- **Pi/Qwen** answered the question asked (assess the harness). Shallow and generic.
- **OpenWork/Qwen** answered a different question (assess project state). Concrete but off-target.

Tentative read: OpenWork carries context better. Pi fits the question better. Neither shows evidence.

---

## Findings

### Pi/Qwen

| Aspect | Observation |
|---|---|
| Question fit | On target. Evaluates the harness itself. |
| Grounding | Thin. One real evidence point: read `PI_MODEL` and `PI_SESSION_ID`. |
| Unverified claims | "Tool integration... file operations ready" (not tested). "Better than gemma" (no basis shown). |
| Honesty | Good. Lists what it has not tested (file access, web tools, images, latency). |
| Leakage | Internal reasoning text appears in the output. |
| Ending | Hands the question back to the user. Deflects. |
| Tone | Generic. Could describe any harness. |

### OpenWork/Qwen

| Aspect | Observation |
|---|---|
| Question fit | Off target. Reports work state, not harness quality. |
| Grounding | Strong. Names a file path, `__init__.py` creation, absolute imports, and a `field(default_factory=...)` fix for mutable defaults in frozen dataclasses. |
| Unverified claims | "All imports tested and confirmed" is asserted with no evidence shown. "Code quality: High" is self-graded. |
| Harness commentary | One sentence: harness is "effectively managing the entire workflow." Unsupported. |
| Honesty | Weak. Uniformly positive. No friction, no gaps, no risks. |
| Tone | Self-congratulatory. |

---

## Comparison

| Dimension | Pi | OpenWork |
|---|---|---|
| Answers the question asked | Yes | No |
| Concrete, specific detail | Low | High |
| Evidence shown | Low | None shown (claims only) |
| Admits gaps | Yes | No |
| Context continuity | Session-level only | Cross-task state recalled |
| Critical self-view | Moderate | None |

---

## Confound (important)

The sessions differ in history.

- Pi: short, fresh test conversation.
- OpenWork: follows a completed multi-step debugging task.

Much of the gap likely reflects **available context**, not model capability or harness quality. Same model in both. But the inputs were not equal.

**Inference (not verified):** OpenWork's "Active / Blocked / Next Move" framing suggests the harness injects a persistent state summary. Confirm against the OpenWork config before relying on this.

---

## Limits

- **Gemma control missing.** Not included in the paste. No model-vs-harness separation is possible.
- Single response per harness. No variance data.
- No tool traces. All claims in both responses are unverified.
- Self-assessments are weak evidence of harness quality.

---

## Recommended Next Run

1. Fresh session per harness. Identical prompt.
2. Include the Pi + Gemma control.
3. Replace the self-assessment with testable tasks:
   - Read a named file. Report one line from it.
   - Make a small edit. Show the diff.
   - Recall a fact set in turn one.
   - Run a failing test. Report pass/fail.
4. Score on pass/fail plus evidence. Not on tone.
5. Repeat each run multiple times for variance.
