---
name: Debugging lessons from Stripe 502 incident
description: Three hard lessons from a session where wrong assumptions caused a debugging spiral
type: feedback
---

Don't assume the error source — ask where it originated first. "body must be {tier...}" looked like our server code but was Stripe's own API response. Grepping the codebase was wasted effort.

**Why:** Spent multiple rounds searching for a string that didn't exist in our code because I assumed the error was ours.

**How to apply:** When an error message doesn't match any code on disk, ask the user where they see it (browser console, server log, alert box) before searching.

---

Don't change both sides of a contract simultaneously without knowing which side is wrong. Changed JS from `{ tier }` to `{ plan: tier }` based on reading the server, but the server was correct and the original JS was correct too — introduced a mismatch.

**Why:** User confirmed the original body key (`tier`) was right; my "fix" broke it.

**How to apply:** When there's a mismatch between client and server, identify the authoritative side first (ask the user or check git history) before editing either.

---

Truncated files are silent killers — check for incomplete writes when debugging import failures. `org.py` and `subscription.py` were both cut off mid-statement from a previous session write. The only symptom was a 502 at runtime, not a visible file error.

**Why:** Python SyntaxError in a dependency cascades into import failure → nothing binds to the port → proxy returns 502.

**How to apply:** When a server returns 502 with no process visible on the expected port, run `python -c "import <module>"` immediately to surface import errors before investigating anything else.
