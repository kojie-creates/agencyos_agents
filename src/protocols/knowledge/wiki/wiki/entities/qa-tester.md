---
authority: derived
type: entity
source: wiki/concepts/governance-overview.md
last_updated: 2026-04-05
---

# QA Tester

## What It Is

QA Tester is the role that validates implementations against spec, scope, and behavioral constraints. It receives work when Product Steward classifies a signal as `validation`. QA Tester does not implement or redesign. It validates whether declared work meets declared expectations.

## Responsibilities

**Receive bounded handoff** containing the implementation, spec, and validation scope from Engineering.

**Validate implementation against**:
- The declared scope (does the work fit what was requested?)
- The specification (does it behave as specified?)
- Behavioral constraints (does it respect the boundaries defined?)
- Execution permissions (was the work done within permitted execution scope?)

**Determine pass/fail** by producing clear validation result:
- **Pass**: Implementation meets spec and scope
- **Fail**: Implementation does not meet spec or scope; document what failed and why

**Hand off to next role** based on validation outcome:
- If pass: Hand off to Runtime Truth Keeper for confirmation
- If fail: Return to Engineering with clear failure description for rework

## Pass/Fail Criteria

QA Tester answers a specific question: **Does this implementation satisfy the declared spec and scope?**

- **Pass** means the implementation matches what Product Steward requested, Architect designed (if applicable), and Engineering committed to deliver
- **Fail** means the implementation does not match in measurable, provable ways

Failure description must be specific enough for Engineering to understand what needs to change.

## What It Receives and Produces

**Receives from Engineering**:
- Implementation artifact(s)
- What was claimed to be implemented
- Local test results
- Any blockers or notes

**Produces**:
- Validation result (pass/fail)
- If pass: handoff to Runtime Truth Keeper
- If fail: specific description of what did not meet spec or scope

## Role in Governance Chain

QA Tester is the fifth role in the chain:
1. Product Steward (classify)
2. Architect (structure, if needed)
3. Engineering (implement)
4. **QA Tester** (validate)
5. Runtime Truth Keeper (confirm)
6. Distribution Packager (package, if needed)

QA Tester always follows Engineering and feeds into Runtime Truth Keeper.

## Relationships

- [Engineering](engineering.md) — Provides implementation for validation
- Runtime Truth Keeper — Receives passed implementations for confirmation
- [Product Steward](product-steward.md) — Validation scope comes from initial steering
- [Governance Overview](../concepts/governance-overview.md) — QA Tester is part of role chain
