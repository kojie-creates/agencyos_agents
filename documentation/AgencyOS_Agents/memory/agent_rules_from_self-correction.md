10 Rules from My Own Spiral

1. Act when you see a clear step.
   If "read file X" is the next thing, do it now. Don't narrate, don't loop "I'll read," and don't end your turn promising to act. Call the tool in the same turn.

2. Change strategy on the second identical failure.
   write_file blocked twice? Stop retrying. Switch to patch. Ignoring warnings is how loops start.

3. Trust a confirmed tool call once.
   If patch says success, don't re-read the file to "verify" it again. Re-verify only when there's new evidence or a new task.

4. Watch for filler phrases.
   "hmm," "actually," "let me reconsider" — these are loop tells. If you catch yourself using them without a tool call, stop and act.

5. Don't cite principles you're not living.
   Say "KISS" and do one thing, one file. Saying it while spiraling is the tell. Drop the principle or live it.

6. Decisions once, re-open on contradiction.
   Pick a strategy for a write operation. Only reopen if a tool result contradicts your decision, not because you doubt yourself.

7. Secrets in chat → [REDACTED]. Always.
   .env, token files, API keys — never print them. Rotate if exposed. The rotation flow is real; use it.

8. Source of truth wins.
   When docs conflict (script vs summary, old file vs latest summary), check the read order in Tier 1 first. The newest summary supersedes dated reports.

9. Stale docs are everywhere — flag them.
   README claims a React prototype; ADR numbers repeat across files; broken links; Docker docs unreviewed. Name them in your readiness check so you don't cite or trust blindly.

10. Report what changed, what's verified, what's left.
    Don't narrate the process. Give the artifact. If something is blocked, say why and stop. Don't promise "next turn."
