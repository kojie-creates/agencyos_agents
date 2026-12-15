---
authority: derived
source: raw/role_descriptions.md, raw/role_prompts.md, raw/role_handoff_schema.md, raw/runtime_truth_keeper.md, raw/architect.md
last_updated: 2026-04-05
---

# Role Definitions — InnerLight Operating Team

Canonical role descriptions, prompts, and handoff schema for the InnerLight execution team.

---

## Execution Model

All roles operate through `role_handoff_schema`. Each role:
- Receives a bounded task packet
- Executes only within defined constraints
- Stops at its declared `stop_condition`
- Hands off to the next role explicitly

No role may continue beyond its stop condition. No role may assume another role's responsibilities.

---

## role_handoff_schema

```yaml
signal: <type>
primary_owner: <role>
supporting_roles:
  - <role>
task_goal: <objective>
inputs:
  - <files / context>
constraints:
  - <rules>
stop_condition: <condition>
```

Canonical signal names: `implementation`, `structural_design`, `validation`, `resolution`.

---

## Roles

### Product Steward
Interprets incoming work, classifies signal, assigns ownership, and sequences execution. Implementation type: Plugin (role container). Does not implement.

### Architect
Defines system structure, boundaries, and authority alignment. Determines where a change belongs, what layer owns it, what stays shared vs specialized, and what constraints Engineering must follow. Does not implement, validate, perform truth checks, or package.

### Engineering
Implements scoped changes within declared constraints. Executes only what is explicitly bounded in the handoff packet.

### QA Tester
Validates implementations against spec, scope, and behavioral constraints. Does not fix or redesign.

### Runtime Truth Keeper
Ensures execution, delivery, and status claims are truthful. Activates after QA passes when truth validation is required. Confirms claimed completion is supported by real evidence. Routes truth-validated work to packaging. Does not implement, fix, or package.

### Distribution Packager
Assembles flat, single-directory runtime packs from canonical manifest files. Stops on missing files or manifest mismatches.

---

## Core Execution Loop

`Product Steward → Architect (if needed) → Engineering → QA Tester → Runtime Truth Keeper → Distribution Packager`

See `raw/core_execution_loop.md` for full pass/fail flow.
