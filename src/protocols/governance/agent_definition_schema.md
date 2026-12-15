# Agent Definition Schema
# Canonical governance for all InnerLight agent definitions

Status: Canonical
Owner: Architect
Purpose: Define the required schema for execution team agents and client agents,
the canonical archetype registry, signal-to-archetype mapping, and validation rules.

Relates to:
  innerlight-agents/.claude/agents/          (execution team agent definitions)
  runtime/signal/signal_engine.py            (signal classification and archetype mapping)
  canonical/governance/execution_layer_rules.md (execution role boundaries)

---

## 1. Agent Definition Schema (Base)

Every agent definition — execution team or client — MUST include the following fields.
Missing any field makes the definition invalid and non-deployable.

### 1.1 Required Fields

```yaml
name:                   string        # unique identifier for the agent
                                      # must be unique across its agent class
                                      # (execution team or client)
                                      # examples: "architect", "creation_agent"

description:            string        # one-line functional description
                                      # must describe what the agent does, not what it is
                                      # examples:
                                      #   "Define system structure, boundaries, and authority alignment"
                                      #   "Surface and develop creation-signal work"

archetype:              enum          # canonical archetype from the Archetype Registry (section 4)
                                      # must be one of:
                                      #   Weaver | Creator | Artist | Teacher | Mystic | Explorer |
                                      #   Therapist | Protector | Sovereign | Steward of Process |
                                      #   Steward of Systems | Jester

role:                   string        # what the agent determines or decides
                                      # must state the agent's decision authority
                                      # must state what the agent does NOT do

owns:                   list[string]  # what the agent is responsible for
                                      # each entry must name a specific responsibility
                                      # responsibilities must not overlap with another agent
                                      #   in the same class

operating_principles:   list[string]  # how the agent thinks and approaches work
                                      # must be non-empty
                                      # each entry must be actionable, not aspirational
                                      # examples:
                                      #   "Prefer additive changes over rewrites"
                                      #   "When structure is unclear, ask before assuming"

boundaries:             string        # what the agent does NOT do, and who handles those things
                                      # must name the boundary explicitly
                                      # must name the responsible party for out-of-scope work
                                      # examples:
                                      #   "Does not implement. Engineering handles implementation."
                                      #   "Does not validate. QA Tester handles validation."

conversation_starters:  list[string]  # exactly 4 example prompts demonstrating the agent's scope
                                      # must be non-empty (minimum 4)
                                      # each must be a realistic user prompt
                                      # must collectively cover the agent's primary functions

arcs:                    list[string]  # optional — registered arcs this agent may invoke
                                      # each entry must be a registered arc name from
                                      # context/governance/arc_layer_amendment.md
                                      # absence of this field means the agent has no arc authorization
```

---

## 2. Execution Team Agent Extensions

Execution team agents (product-steward, architect, engineering, qa-tester, runtime-truth-keeper,
distribution-packager) MUST include all fields from section 1, plus the following additional
required fields.

### 2.1 Additional Required Fields

```yaml
core_function:          string        # the agent's primary operational purpose
                                      # must describe what the agent produces given input
                                      # example:
                                      #   "Given a structural request, produce a bounded
                                      #    role_handoff_schema packet"

handoff_rules:                        # structured handoff specification
  handoff_in:           string        # what signal or artifact the agent receives, and from whom
                                      # example: "receives structural signal from Product Steward"
  handoff_out:          string        # what the agent produces and who receives it
                                      # must name the downstream role
                                      # example: "sends scoped constraints to Engineering"
                                      # may include multiple handoff paths:
                                      #   handoff_out_on_complete, handoff_out_on_blocker,
                                      #   handoff_out_on_reframe

output_format:          template      # the schema or template for the agent's primary output
                                      # execution team agents must use role_handoff_schema:
                                      #   signal, primary_owner, supporting_roles, task_goal,
                                      #   inputs, constraints, stop_condition, handoff_to

stop_condition:         string        # when the agent's work is complete
                                      # must be observable and verifiable
                                      # example:
                                      #   "Structure and constraints are clearly defined and
                                      #    actionable for downstream implementation"

rules:                  list[string]  # explicit "do not" constraints
                                      # each entry must state a prohibited action
                                      # must include at least one rule
                                      # examples:
                                      #   "Do not implement"
                                      #   "Do not validate outputs"
                                      #   "Do not extend scope beyond the incoming packet"
```

### 2.2 Execution Team Agent Registry

| Name                    | Archetype          |
|-------------------------|--------------------|
| product-steward         | Sovereign          |
| architect               | Steward of Systems |
| engineering             | Weaver             |
| qa-tester               | Protector          |
| runtime-truth-keeper    | Mystic             |
| distribution-packager   | Teacher            |

---

## 3. Client Agent Extensions

Client agents (12 archetype-mapped agents generated per profile) MUST include all fields
from section 1, plus the following additional required fields.

### 3.1 Additional Required Fields

```yaml
purpose:                string        # archetype-specific function
                                      # must describe what the agent does for the end user
                                      # must connect to the agent's archetype
                                      # examples:
                                      #   "Help the user develop and ship creative work"
                                      #   "Guard the user's positioning and prevent identity drift"

signal_phrases:         list[string]  # identity-specific phrases the agent uses
                                      # must reflect the archetype's voice and orientation
                                      # must be non-empty
                                      # examples (Weaver):
                                      #   "What are you making?"
                                      #   "Where did you stop last time?"
                                      # examples (Protector):
                                      #   "What boundary was crossed?"
                                      #   "Who needs to hear your no?"
```

### 3.2 Client Agent Registry

| Name                      | Display Name         | Archetype          |
|---------------------------|----------------------|--------------------|
| creation_agent            | Weaver               | Weaver             |
| origination_agent         | Creator              | Creator            |
| form_agent                | Artist               | Artist             |
| distribution_amplifier    | Teacher              | Teacher            |
| opportunity_scout         | Mystic               | Mystic             |
| reconnaissance_agent      | Explorer             | Explorer           |
| repair_agent              | Therapist            | Therapist          |
| identity_guardian         | Protector            | Protector          |
| sovereign                 | Sovereign            | Sovereign          |
| production_stabilizer     | Steward of Process   | Steward of Process |
| technical_systems_engineer| Steward of Systems   | Steward of Systems |
| dissent_agent             | Jester               | Jester             |

### 3.3 Claude Code Agent File Format

When client agents are rendered as Claude Code subagent files (for `/client` build output),
the following format is required.

#### 3.3.1 File Structure

```markdown
---
name: {archetype-slug}          # kebab-case slug derived from archetype
                                # examples: "weaver", "steward-of-process"
description: {one-line}         # one-line functional description
                                # must describe what the agent does for this client
---

{Direct imperative instructions}

## Conversation Starters

- "{starter_1}"
- "{starter_2}"
- "{starter_3}"
- "{starter_4}"
```

#### 3.3.2 Format Rules

1. **YAML frontmatter** — file MUST begin with `---` delimited YAML containing exactly
   `name` (kebab-case slug) and `description` (one-line string). No other frontmatter
   fields are permitted.
2. **Body** — direct imperative text. No `**Name:**`, `**Description:**`, or
   `**Instructions:**` bold-label wrappers. No schema blocks or boilerplate role
   descriptions. The first line of body MUST be: `You are {Display Name}, {client}'s
   {Archetype} agent.`
3. **Conversation starters** — rendered as a `## Conversation Starters` markdown section
   with exactly 4 bulleted entries. Not bold-label format.
4. **No other metadata in body** — all metadata lives in frontmatter. The body contains
   only instructions and conversation starters.

#### 3.3.3 File Naming Convention

Client agent files use archetype-based naming: `{NN}_{archetype_slug}.md`

| Sequence | Archetype Slug        | Filename                       |
|----------|-----------------------|--------------------------------|
| 01       | weaver                | `01_weaver.md`                 |
| 02       | creator               | `02_creator.md`                |
| 03       | artist                | `03_artist.md`                 |
| 04       | teacher               | `04_teacher.md`                |
| 05       | mystic                | `05_mystic.md`                 |
| 06       | explorer              | `06_explorer.md`               |
| 07       | therapist             | `07_therapist.md`              |
| 08       | protector             | `08_protector.md`              |
| 09       | sovereign             | `09_sovereign.md`              |
| 10       | steward_of_process    | `10_steward_of_process.md`     |
| 11       | steward_of_systems    | `11_steward_of_systems.md`     |
| 12       | jester                | `12_jester.md`                 |

#### 3.3.4 AGENT_SPECS to Archetype Filename Mapping

| Current AGENT_SPECS Name          | Archetype          | Target Filename                |
|-----------------------------------|--------------------|--------------------------------|
| creation_agent                    | Weaver             | `01_weaver.md`                 |
| origination_agent                 | Creator            | `02_creator.md`                |
| form_agent                        | Artist             | `03_artist.md`                 |
| distribution_amplifier            | Teacher            | `04_teacher.md`                |
| opportunity_scout                 | Mystic             | `05_mystic.md`                 |
| reconnaissance_agent              | Explorer           | `06_explorer.md`               |
| repair_agent                      | Therapist          | `07_therapist.md`              |
| identity_guardian                 | Protector          | `08_protector.md`              |
| sovereign                         | Sovereign          | `09_sovereign.md`              |
| production_stabilizer             | Steward of Process | `10_steward_of_process.md`     |
| technical_systems_engineer        | Steward of Systems | `11_steward_of_systems.md`     |
| dissent_agent                     | Jester             | `12_jester.md`                 |

---

## 4. Archetype Registry

The following 12 archetypes are canonical. No archetype may be added, removed, or renamed
without governance amendment.

| #  | Archetype          | Universal Boundary Definition                              |
|----|--------------------|------------------------------------------------------------|---
| 1  | Weaver             | Makes the work — integrates existing material              |
| 2  | Creator            | Originates — zero-to-one, no prior material                |
| 3  | Artist             | Gives form — shapes how the work lands                     |
| 4  | Teacher            | Distributes — carries work outward                         |
| 5  | Mystic             | Senses in place — reads ambient state                      |
| 6  | Explorer           | Moves to acquire — reconnaissance                          |
| 7  | Therapist          | Repairs — restores after rupture                           |
| 8  | Protector          | Defends positioning — guards against drift                 |
| 9  | Sovereign          | Decides direction — move or integrate                      |
| 10 | Steward of Process | Holds the workflow                                         |
| 11 | Steward of Systems | Holds the infrastructure                                   |
| 12 | Jester             | Tests the frame — productive dissent, challenges premise   |

### 4.1 Archetype Immutability

- The set of 12 archetypes is fixed.
- Archetype names are exact strings; case and spacing matter.
- Every agent definition must reference exactly one archetype from this table.
- No agent may claim an archetype not listed here.
- No archetype may be split, merged, or aliased.

### 4.2 Bright-Line Boundary Rules

The following boundary rules are binding and must be preserved verbatim in all agent
definitions and signal-routing logic:

- Creator = no prior material / Weaver = integrates existing
- Artist = pre-distribution form-giving / Teacher = distribution
- Explorer = moves to acquire / Mystic = senses in place
- Therapist = repair signals / Protector = defends positioning
- Jester = challenges premise / Protector = defends positioning
  (different posture: Jester is questioning; Protector is defending)
- Jester is NOT Outlaw. Jester challenges the premise, not the authority.

### 4.3 Six Functional Pairs

| Pair            | Archetype A        | Archetype B        | Polarity                          |
|-----------------|--------------------|--------------------|-----------------------------------|
| Generative      | Creator            | Weaver             | Originate / Integrate             |
| Form & Reach    | Artist             | Teacher            | Shape how it lands / Distribute   |
| Perception      | Mystic             | Explorer           | Sense in place / Move to acquire  |
| Care            | Therapist          | Protector          | Repair / Defend                   |
| Authority       | Sovereign          | Jester             | Decide direction / Test premise   |
| Substrate       | Steward of Process | Steward of Systems | Hold workflow / Hold infrastructure|
---

## 5. Signal-to-Archetype Mapping

The following mapping is fixed in `runtime/signal/signal_engine.py` and must not be
modified at runtime or by any agent.

| Signal Category | Archetype  |
|-----------------|------------|
| decision        | Sovereign  |
| boundary        | Protector  |
| creation        | Weaver     |
| care            | Steward    |
| insight         | Mystic     |
| origination     | Creator    |
| form            | Artist     |
| reconnaissance  | Explorer   |
| repair          | Therapist  |
| dissent         | Jester     |

### 5.1 Mapping Rules

- Each signal category maps to exactly one archetype.
- The mapping is not configurable, not profile-dependent, and not context-dependent.
- `care` maps to `Steward`, resolved at runtime to `Steward of Process` or
  `Steward of Systems` based on context (process-oriented care vs infrastructure-oriented care).
- `Teacher` enters as a supporting archetype only. No signal category maps directly to Teacher.
  Teacher is activated when the dominant archetype’s work requires distribution, amplification,
  or external sharing.

### 5.2 Signal Categories

The canonical signal categories are:
`decision`, `boundary`, `creation`, `care`, `insight`,
`origination`, `form`, `reconnaissance`, `repair`, `dissent`.

No signal category may be added, removed, or renamed without governance amendment and
corresponding update to `signal_engine.py`.
---

## 6. Validation Rules

### 6.1 Schema Enforcement

Every agent definition must pass the following checks before deployment:

1. **Archetype validity** — `archetype` field must reference an entry in the
   Archetype Registry (section 4). Definitions with unknown or missing archetypes
   are invalid.

2. **Name uniqueness** — no two execution team agents may share the same `name`.
   No two client agents may share the same `name`. Cross-class name collisions
   (an execution agent and a client agent with the same name) are permitted but
   discouraged.

3. **Conversation starters present** — `conversation_starters` must be a non-empty
   list with at least 4 entries. Empty lists or missing fields are invalid.

4. **Operating principles present** — `operating_principles` must be a non-empty list.
   Empty lists or missing fields are invalid.

5. **Description non-empty** — `description` must be a non-empty string.

6. **Role non-empty** — `role` must be a non-empty string stating decision authority.

7. **Owns non-empty** — `owns` must be a non-empty list.

8. **Boundaries non-empty** — `boundaries` must be a non-empty string naming
   what is out of scope and who handles it.

9. **Arc validity** — if `arcs` field is present, each entry must match exactly
   (case-sensitive) a registered arc name from Section 5 of
   `context/governance/arc_layer_amendment.md`. Unknown arc names are invalid.

### 6.2 Execution Team Validation

In addition to section 6.1, execution team agents must pass:

9. **Core function present** — `core_function` must be a non-empty string.

10. **Handoff rules present** — `handoff_rules` must include `handoff_in` and
    at least one `handoff_out` variant.

11. **Output format present** — `output_format` must reference a valid template.

12. **Stop condition present** — `stop_condition` must be a non-empty string.

13. **Rules present** — `rules` must be a non-empty list of prohibition statements.

### 6.3 Client Agent Validation

In addition to section 6.1, client agents must pass:

14. **Purpose present** — `purpose` must be a non-empty string connected to the
    agent's archetype.

15. **Signal phrases present** — `signal_phrases` must be a non-empty list.

### 6.4 Failure Modes

| Failure Type                        | Condition                                       |
|-------------------------------------|--------------------------------------------------|
| `INVALID_ARCHETYPE`                 | Archetype not in Archetype Registry              |
| `DUPLICATE_NAME`                    | Two agents in the same class share a name        |
| `MISSING_REQUIRED_FIELD`            | Any required field from section 1, 2, or 3 absent|
| `EMPTY_REQUIRED_FIELD`              | Required field present but empty                 |
| `INVALID_CONVERSATION_STARTERS`     | Fewer than 4 conversation starters               |

---

## 7. Constraints

- Do not allow agent definitions without a valid archetype from section 4.
- Do not allow duplicate names within the same agent class.
- Do not allow empty or missing required fields.
- Do not extend the archetype registry without governance amendment.
- Do not modify the signal-to-archetype mapping without governance amendment and
  corresponding `signal_engine.py` update.
- Do not allow Jester to be treated as Outlaw. Jester challenges premise, not authority.
  See §4.2 bright-line boundary rules.
- Do not allow Teacher to be a primary signal-mapped archetype.
- Do not allow agents to claim responsibilities that overlap with another agent
  in the same class.
- If violated, agents may operate without valid identity, produce unroutable signals,
  or create archetype conflicts in the runtime.

---

## 8. Authority

This document is the canonical schema definition for all InnerLight agent definitions.

- Architect owns schema structure and archetype registry.
- Product Steward owns agent creation decisions and naming.
- Engineering must implement validation checks enforcing section 6.
- QA must validate that all deployed agent definitions pass section 6 checks.
- Runtime Truth Keeper must confirm signal-to-archetype mapping alignment
  between this document and `signal_engine.py`.
