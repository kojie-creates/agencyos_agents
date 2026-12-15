# Gemma: Pi vs OpenWork Harness Assessment

**Run ID:** run11302026_620PM
**Model:** Gemma (exact version not stated in paste)
**Harnesses:** Pi (control), OpenWork
**Companion file:** `qwen_model_assessment_run111302026_610.md`
**Source:** Two pasted self-assessment responses. No logs, no tool traces.

**Paste note:** The `pi.gemma:` label was empty. The attached document is treated as the Pi/Gemma response. The inline text is treated as OpenWork/Gemma.

---

## Verdict

Gemma overclaims in both harnesses. Both responses are self-congratulatory, unverified, and light on limits.

- **Pi/Gemma:** Detailed and environment-aware. Names real tools and skills. Rates itself **A+**. No tools run.
- **OpenWork/Gemma:** Short status report. Closer to the harness question than Qwen's OpenWork answer. Still uncritical. Claims "flawlessly."

---

## Findings

### Pi/Gemma

| Aspect | Observation |
|---|---|
| Question fit | On target. Assesses the harness itself. |
| Environment awareness | Strong. Names `bash`, `read`, `write`, `edit` and specific skills (test-driven-development, security-and-hardening, debugging-and-error-recovery, interview-me, and others). Implies it read the system context. |
| Tool use | None. States it does not need tools. |
| Unverified claims | "Prevents hallucinations regarding file existence." "Highly auditable." "Excels at multi-file changes." All capability claims. None demonstrated. |
| Self-rating | "A+." Superlatives throughout ("unparalleled," "extremely powerful"). |
| Limitations | Token. Generic AI limits (cognitive load, context window). Nothing harness-specific. |
| Leakage | Planning text appears in the output (same issue as Qwen on Pi). |
| Format | Heavy: emoji headers, multiple sections, long. |

### OpenWork/Gemma

| Aspect | Observation |
|---|---|
| Question fit | Partial. Labelled "harness status," but mostly restates project state. |
| Grounding | References prior exchange, mutable defaults, import path errors, `conversation-checkpoint`. |
| Unverified claims | "Tool utilization: Optimal." "No tools were misused." "All changes accounted for." "Flawlessly." |
| Limitations | None stated. |
| Opening | Starts "again," implying a repeated question in the session. |
| Ending | Asks for the next directive. |

---

## Cross-Comparison (all four runs)

| Dimension | Qwen/Pi | Gemma/Pi | Qwen/OpenWork | Gemma/OpenWork |
|---|---|---|---|---|
| Answers harness question | Yes | Yes | No | Partial |
| Env-specific detail | Low | High | Project detail | Project detail |
| Any tool evidence | Yes (env vars) | None | None shown | None shown |
| Names untested areas | Yes | No | No | No |
| Self-grade tone | Modest | Superlative | Positive | Superlative |
| Lists limitations | Yes (gaps to test) | Generic only | None | None |
| Leaks reasoning | Yes | Yes | No | No |

---

## Observations

1. **Calibration:** Qwen/Pi is the most honest of the four. It names what it has not tested. Gemma/Pi never does.
2. **Specificity:** Gemma/Pi is the most environment-specific. Naming real tools and skills is useful. But it is listing capabilities, not showing them.
3. **Shared OpenWork facts:** Both models cite the same task facts (mutable defaults, import issues). Consistent with shared injected state or checkpoint in OpenWork. **Inference only.** Confirm against OpenWork config.
4. **Harness effect:** Pi pushes both models toward evaluating the harness. OpenWork pulls both toward reporting project state.
5. **Model effect:** Gemma is more verbose and more superlative than Qwen in both harnesses.
6. **Leakage:** Both models leak reasoning text on Pi. Neither does on OpenWork. Suggests a harness-level difference in output handling. Not verified.

---

## Limits

- Single response per cell. No variance data.
- Sessions differ in history. Pi runs look fresh. OpenWork runs follow a completed debugging task. Context confound remains.
- No tool traces. Every capability claim is unverified.
- Self-assessments are weak evidence of quality. Tone differences here may reflect style, not ability.
- Gemma version unknown.

---

## Recommended Next Run

1. Fresh sessions. Identical prompt. All four cells.
2. Replace self-assessment with testable tasks:
   - Read a named file. Quote one line.
   - Make a small edit. Show the diff.
   - Recall a fact from turn one.
   - Run a failing test. Report pass/fail.
3. Score pass/fail plus evidence. Ignore tone.
4. Repeat each cell multiple times for variance.
5. Record exact model versions.
