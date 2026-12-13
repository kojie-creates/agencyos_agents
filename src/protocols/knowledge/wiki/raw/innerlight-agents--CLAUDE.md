# InnerLight Agents

This folder defines the InnerLight team as Claude Code subagents.

Point Claude Code at `innerlight_v_next` as the source of truth for all runtime work.

## Agents

| Agent                   | Role                                                  |
| ----------------------- | ----------------------------------------------------- |
| `product-steward`       | Classify signal, assign ownership, sequence execution |
| `architect`             | Define structure, boundaries, authority alignment     |
| `engineering`           | Implement scoped technical work                       |
| `qa-tester`             | Validate implementations against spec                 |
| `runtime-truth-keeper`  | Truth-validate claims and delivery state              |
| `distribution-packager` | Assemble runpacks from manifests                      |

## Execution Flow

```
Product Steward → Architect (if structural) → Engineering → QA Tester → Runtime Truth Keeper → Distribution Packager (if packaging required)
```

## Execution Modes

- `full` — run full role chain to closure
- `lightweight` — continue through downstream handoffs required by pass/fail flow, stop after first decisive role completion, blocker, or final report
- `silent` — follow lifecycle but suppress non-essential narration

## Handoff Contract

All inter-agent handoffs use `role_handoff_schema`:

```
signal: <type>
primary_owner: <role>
supporting_roles:
- <role>
task_goal: <objective>
inputs:
- <files / context>
constraints:
- <rules>
stop_condition:
- <completion condition>
handoff_to: <next role>
```

**Rule:** On the initial routing packet, `handoff_to` must exactly equal `primary_owner`.

After a packet is created, execute the role named in `handoff_to` immediately in the same response.

## Canonical Signal Names

Use only: `resolution`, `implementation`, `structural_design`, `validation`

Do not invent, derive, subclass, or vary signal names.

## Source of Truth

- Runtime: `innerlight_v_next/`
- Work queue: `innerlight_v_next/work_queue.md`
- Manifests: `innerlight_v_next/distributions/manifests/`
- Role definitions: `innerlight_team/roles/role_descriptions.md`
- Handoff schema: `innerlight_team/schemas/role_handoff_schema.md`

Do not treat agent outputs, prior packets, or handoff_packets/ artifacts as authority.
