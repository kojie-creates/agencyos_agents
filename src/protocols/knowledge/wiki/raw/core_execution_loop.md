# Core Execution Loop

Product steward → Architect (if needed) → Engineering → qa-tester → runtime-truth-keeper → distribution-packager

## Rules

- Each role operates only within its defined boundaries
- Each role must stop at its stop condition
- Handoffs follow role_handoff_schema
- No role may assume another role’s responsibilities
- execution_mode controls lifecycle depth:
  - full → complete full role chain to closure
  - lightweight → stop after first decisive role completion or blocker
  - silent → same lifecycle as selected mode, but with minimal narration

## Pass/Fail Flow

### Intake Path

Product steward:

- NEW ITEM → Product steward owns ticket
- ROUTE (implementation) → Engineering
- ROUTE (structural / authority) → Architect
- ROUTE (validation) → qa-tester (only if explicitly requested)
- ROUTE (unclear / mis-scoped) → Product steward retains ownership

### Structural Path

Architect:

- SUCCESS (direct constraint) → Engineering
- SUCCESS (feasible verdict, exactly one bounded recommendation) → Product steward generates one new work_queue item; no direct Engineering handoff in this run
- BLOCKED → Product steward
- FAIL → Product steward

#### Feasible Structural Design Escalation Rule

Eligibility (all must be true):
- signal: `structural_design`
- verdict: `feasible`
- Architect output contains exactly one bounded recommendation

Behavior:
- Product Steward generates exactly one new `work_queue.md` item from the bounded recommendation
- No direct Architect → Engineering handoff occurs

Restrictions:
- Does not apply if verdict is not `feasible`
- Does not apply if Architect output contains more than one recommendation or is uncertain/multi-option

Phase discipline: `structural_design (Architect)` → `stewardship (Product Steward)` → `future execution (Engineering, next queue run)`

### Implementation Path

Engineering:

- SUCCESS → qa-tester
- BLOCKED → Product steward or Architect
- FAIL → Product steward

### Validation Path

qa-tester:

- SUCCESS → runtime-truth-keeper
- FAIL → Engineering
- BLOCKED → Product steward

### Truth Path

runtime-truth-keeper:

- SUCCESS (packaging required) → distribution-packager
- SUCCESS (no packaging required) → final report
- FAIL → owning role
- BLOCKED → Product steward

### Packaging Path

distribution-packager:

- SUCCESS → runtime-truth-keeper
- BLOCKED → owning role
- FAIL → owning role

### Closure

final report:

- SUCCESS → Product steward closes work queue item

#### Generalized Steward Closure Rule

Product Steward must close the active `work_queue.md` item whenever a run reaches terminal completion and queue closure is required.

Eligible terminal conditions (any one is sufficient):

1. **Already-satisfied resolution** — Product Steward has determined that the requested end state is already present in current source-of-truth files and no execution chain is needed
2. **Structural_design / authority_alignment completion** — Architect has produced the authoritative structural output and it has been accepted as source-of-truth
3. **Post-truth implementation completion** — the full implementation chain (Engineering → qa-tester → runtime-truth-keeper) has completed and runtime-truth-keeper has returned `truth_cleared_final_report`

Behavior (applies to all eligible terminal conditions):
- Product Steward updates the active `work_queue.md` item status to `done`
- Product Steward records `closed_at` and `closed_by` in the queue entry

Restrictions:
- No new execution chain begins during closure
- Closure is the sole Product Steward action at this step — no derived work items are generated
- For post-truth implementation: no RTK packaging or distribution step is implied or triggered when no packaging is required for the item

Ownership boundaries preserved:
- Engineering: builds
- qa-tester: validates
- runtime-truth-keeper: confirms reality
- Product Steward: updates project truth (queue)

On packet completion:

1. If completion_status != complete:
   → STOP

2. If verdict == truth_cleared_final_report:
   → run:
   You are Product Steward. Close the completed work item.
   → STOP

3. If handoff_to == final report:
   → STOP

4. If handoff_to is a role:

   If execution_mode == lightweight:
   → run next role once
   → if that role returns a downstream `handoff_to` required by the pass/fail flow, continue until the first role with no required downstream handoff, blocker, or `final report`
   → otherwise STOP after completion or blocker

   If execution_mode == full:
   → run next role and continue loop

   If execution_mode == silent:
   → run next role with minimal output

   → run:
   You are <handoff_to>. Execute the staged <packet_type> packet.
