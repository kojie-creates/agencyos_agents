# Loop Prevention Standard Operating Procedure

## Purpose
Prevent redundant tool-call loops and ensure forward progress on tasks.

---

## 1. One-Pass Verification Rule

**Principle:** Trust a confirmed tool call once — do not re-run to "verify."

**Implementation:**
- After completing a task, run verification **once** with final results
- Record the output in working context (e.g., "parse_check_src: 3259 files / 0 errors")
- **Do not re-run** unless you have new evidence or a tool contradiction
- Example: `compileall src/ -q` exit=0 means syntax is clean — trust it permanently

---

## 2. Loop Detection Threshold

**Principle:** Harness warnings are signals to stop and act.

**Implementation:**
- When harness notices escalate (identical output >10 times): **stop immediately**
- Do not issue another identical call
- Switch operations: edit a file, create new content, run different command
- If stuck without new work, ask user for direction instead of looping

---

## 3. Action Checklist Per Task

Before each tool call, verify:
1. **What changed?** — Is there new information or state?
2. **Why am I running this again?** — Can I answer without re-running?
3. **What's the next step?** — Move forward, don't re-verify

**Example:**
- After creating `lessons_learned_loop_patterns.md`, do not re-read it
- After `parse_check_src.py` passes, do not re-run it to confirm syntax

---

## 4. Evidence-Based Decision Making

**Principle:** Source of truth wins — newest summary supersedes dated reports.

**Implementation:**
- Trust confirmed tool results once (exit=0 means success)
- Only re-run when: new code added, test failed, or different file needs verification
- Never re-run same command hoping for different output
- Use `git status --short` once to confirm repo state, then move to next task

---

## 5. Secret Handling Protocol

**Principle:** Secrets in chat → `[REDACTED]`, rotate if exposed.

**Implementation:**
- Secrets surfaced in chat must be redacted immediately (`[REDACTED - rotated]`)
- Exposed secrets → rotate via `setup_credential_rotation.py`
- `.env` files → never commit; untrack with `git rm --cached` if already tracked
- Use `[REDACTED - written to .env, not shown]` markers in logs

---

## 6. Task Completion Protocol

**Principle:** Report what changed/verified/left — don't narrate process or promise "next turn."

**Implementation:**
- After task completion: state final results (e.g., "parse_check_src exit=0")
- Mark todos done immediately with `task` arg
- Move to next approved item without re-verifying completed work
- Never repeat successful setup — kernel-loss notice means reload setup only

---

## 7. Fail-Closed vs Fail-Open Distinction

**Principle:** ADR-015 requires fail-closed behavior for critical validation errors.

**Implementation:**
- Dynamic rule execution errors → append to `report.violations` (fail-closed)
- Internal validator errors → raise `ComplianceValidationError` (fail-closed)
- Never append errors to `report.warnings` (fail-open) unless explicitly approved
- State transition MUST FAIL when violations detected

---

## 8. Edit Tool Protocol

**Principle:** NEVER python-via-bash for code edits; MUST use `edit` tool.

**Implementation:**
- Use `edit` tool for all code changes (literal whitespace matching required)
- Absolute Windows paths needed for `edit`/`read`
- `read` end >= start; `/tmp/` fails via Python `pathlib`
- Bash/python for inspection only, never for edits

---

## 9. Background Job Protocol

**Principle:** Backgrounded tool calls arrive as follow-ups; never poll.

**Implementation:**
- Background jobs (git-status, parse_check_src) complete asynchronously
- Wait for completion notice before acting on results
- Never poll with `pgrep`, `kill -0`, or `sleep; check`
- Use `wait` only when blocked with nothing else to do

---

## 10. Secret Rotation Verification

**Principle:** Verify credential rotation markers once, then trust result.

**Implementation:**
- After editing `setup_credential_rotation.py`, grep for `"rotated"` markers once
- Confirm lines 49-56 show `[REDACTED - rotated]` and `"status": "rotated"`
- Trust confirmed grep output — do not re-run to verify
- `.env` writes use `[REDACTED - written to .env, not shown]` at lines 93/98/101

---

## Summary

This SOP prevents loop patterns by:
1. Verifying once, then trusting results
2. Stopping when harness warnings escalate
3. Using action checklist before each call
4. Making evidence-based decisions
5. Handling secrets properly
6. Reporting final results without re-verifying
7. Following fail-closed ADR-015 requirements
8. Using edit tool for code changes
9. Waiting for background jobs without polling
10. Verifying credential rotation once

**Apply to every task:** One verification pass, then move forward. Watch for loop signals: harness notices escalating → stop and switch operations.