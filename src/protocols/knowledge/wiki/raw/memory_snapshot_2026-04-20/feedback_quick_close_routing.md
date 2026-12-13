---
name: quick-close ticket routing
description: Distinguish fire-and-forget fixes from real work items
type: feedback
originSessionId: d341a63f-d41a-4500-9acb-4a20edc07e67
---
Quick fixes (1-line import, pure rename, single NameError block) → route directly to Engineering with explicit scope, no full workflow overhead.

**Why:** WQ-UNI-240, -250, -251 were all 1-3 line fixes that didn't need Product Steward → Architect → Engineering → QA → Truth Keeper pipeline.

**How to apply:** Quick-close requires TWO conditions, not just one:
  1. Scope is provably ≤3 lines AND
  2. Design is unambiguous from the ticket scope — no architect-weight decisions needed.

**Qualifying examples:** typo fix, pure variable/identifier rename, test helper update (e.g. adding a missing kwarg to a fixture), one-line config value change, removing a dead comment, single NameError block.

**Does NOT qualify (even if mechanically ≤3 lines):**
  - Creating files that don't yet exist (manifests, configs, new modules)
  - Adding or removing dependencies
  - Changing a public interface even in one line
  - Consolidation choices across multiple libraries or call sites
  - Anything where "what to do" isn't directly derivable from the ticket description without external scanning or independent judgment.

When in doubt, run architect — the cost of one architect pass is always less than the cost of an undertight quick-close that Lane D then bounces.

**Precedent:** WQ-UNI-240, -250, -251 were legitimate quick-closes. WQ-UNI-291 (create requirements.txt) initially miscalled as quick-close by Lane A on 2026-04-18 — corrected because dependency list is architect-weight design, not mechanical. Rule tightened in lane contracts §1 same session.
