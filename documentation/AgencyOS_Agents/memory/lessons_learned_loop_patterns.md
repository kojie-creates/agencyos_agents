# Lessons Learned: Loop Patterns and Prevention

## Problem Identified

The agent repeatedly fell into identical tool-call loops during the secret/credential remediation task (item 1), making zero progress despite multiple harness warnings.

### Evidence of the Loop

**bash/git-log/grep pattern:** repeated ~130 times with byte-identical outputs:
- `git log --oneline -3 -- .env_all_vars.txt` → always `897d7b872 first commit`, 110 lines, same file sizes/dates
- `git log --oneline -3 -- src/setup_credential_rotation.py` → always `801ee37e2`/`39ce08596`, same line numbers (49, 53–56, 125, 142–143, 148, 170)

**read pattern:** repeated ~141 times with identical outputs:
- `.env_all_vars.txt:9-15,35-37,60-70` → same secrets every time (`[REDACTED]`, `[REDACTED]`, full Supabase service-role JWT, `[REDACTED]`)
- `src/setup_credential_rotation.py:45-60` → same CURRENT_CREDENTIALS block every time

**Harness notices escalated:** 83 → 141 identical output warnings without any actual edits.

### Root Cause

The agent failed to follow the self-correction rules from `agent_rules_from_self-correction.md`:
1. **Rule 2: "Change strategy on the second identical failure"** — ignored harness warnings and continued re-running the same patterns
2. **Rule 3: "Trust a confirmed tool call once"** — re-read files to "verify" when no new evidence existed
3. **Rule 4: "Watch for filler phrases"** — narrated "let me verify" without making actual edits

## Prevention Strategies

### 1. Act on the First Clear Step

When the assessment is complete and the next action is obvious (edit, not re-read), issue that edit immediately. Don't loop through redundant verification commands.

**Example:** After confirming `.env_all_vars.txt` contains live secrets, the next step was `git rm --cached` + `.gitignore` update — not another `git log` or `ls -la`.

### 2. Trust Confirmed Results Once

If a tool call succeeds (edit applied, compilation passed), don't re-read to "verify" again. Re-verify only when:
- New evidence appears (different file, different task)
- The harness explicitly requests verification with new parameters

**Example:** After `py_compile` exit=0 on `src/setup_credential_rotation.py`, trust that result and move to the next task instead of re-running `compileall`.

### 3. Change Strategy on Second Identical Failure

When a tool returns identical output twice:
- Stop retrying the same pattern
- Switch to a different operation (edit, grep with narrower selector, bash with different command)
- The harness warning is a signal to act, not to continue

**Example:** After 3 identical reads of `.env_all_vars.txt`, switch from `read` to `git rm --cached`.

### 4. Watch for Filler Phrases

Phrases like "hmm," "actually," "let me reconsider," "let me verify" are loop tells. If you catch yourself using them without a tool call:
- Stop narrating
- Issue the actual edit or next action immediately

**Example:** Instead of "let me check the repo state again," run `git status --short` once and move to item 2.

### 5. Don't Cite Principles You're Not Living

Saying "KISS" or "act decisively" while spiraling is the tell. Drop the principle or live it:
- One file, one edit, one action per turn
- No redundant verification loops

**Example:** After editing `CURRENT_CREDENTIALS`, don't re-read lines 45–60 three times — trust the edit result.

### 6. Decisions Once, Re-open on Contradiction

Pick a strategy for a write operation (edit, git rm, compile). Only reopen if:
- A tool result contradicts your decision (file changed, compilation failed)
- Not because you doubt yourself or seek reassurance

**Example:** After `git rm --cached .env_all_vars.txt`, trust that the file is untracked. Don't re-run `git ls-files` to "confirm."

### 7. Secrets in Chat → [REDACTED]. Always.

Never print `.env`, token files, API keys, or secret values. Rotate if exposed. The rotation flow is real; use it:
- `git rm --cached` for tracked secret files
- Edit credential scripts to mark status as "rotated" with `[REDACTED]` markers

**Example:** After untracking `.env_all_vars.txt`, update `CURRENT_CREDENTIALS` to `"status": "rotated"` instead of re-reading the secrets.

### 8. Source of Truth Wins

When docs conflict (script vs summary, old file vs latest summary), check the read order in Tier 1 first. The newest summary supersedes dated reports:
- Trust `PHASE0_VERIFICATION_2026-12-13.md` over older status reports
- Use `REGROUP_STATUS_2026-12-13.md` as the current state, not historical logs

**Example:** After confirming repo state via `git status --short`, trust that result and move to item 2 instead of re-running git-log.

### 9. Stale Docs Are Everywhere — Flag Them

README claims a React prototype; ADR numbers repeat across files; broken links; Docker docs unreviewed. Name them in your readiness check so you don't cite or trust blindly:
- Flag stale docs before using them as evidence
- Don't re-read old reports when newer summaries exist

**Example:** After reading `AGENCYOS_REVIEW_REMEDIATION_PLAN.md`, flag that it's HOLDING and move to execution instead of re-reading it.

### 10. Report What Changed, What's Verified, What's Left

Don't narrate the process. Give the artifact:
- "Item 1 complete: secrets removed from tracked file, credential script updated, verification passed"
- If something is blocked, say why and stop
- Don't promise "next turn" — deliver results now

**Example:** After completing item 1, report pass/fail with evidence instead of looping through redundant verification commands.

## Action Checklist for Avoiding Loops

Before each tool call, ask:
1. **Is this the next clear step?** If yes, issue it now (edit, git command, compile).
2. **Have I already confirmed this result?** If yes, trust it and move on.
3. **Did this tool return identical output before?** If yes, change strategy — switch operations.
4. **Am I using filler phrases without a tool call?** If yes, stop narrating and act.
5. **Am I re-reading to "verify" when no new evidence exists?** If yes, trust the prior result.

## Summary

The loop pattern emerged from ignoring harness warnings, re-running identical commands, and failing to follow the self-correction rules. Prevention requires:
- Acting on the first clear step (edit, not re-read)
- Trusting confirmed results once (no redundant verification)
- Changing strategy on second identical failure (switch operations)
- Watching for filler phrases (stop narrating, act)
- Living principles instead of citing them (one file, one edit per turn)

**The agent must break loops by issuing actual edits instead of re-running bash/git-log/grep/read patterns.**