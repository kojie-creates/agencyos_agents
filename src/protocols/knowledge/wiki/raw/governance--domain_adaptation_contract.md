# Domain Adaptation Contract
# Canonical governance for client agent domain adaptation at build time

Status: Canonical
Owner: Architect
Purpose: Define the structural contract for producing domain-adapted agent content
from the `/client` build pipeline instead of generic archetype templates.

Relates to:
  canonical/governance/agent_definition_schema.md   (base agent schema, archetype registry)
  runtime/resolution/profile_resolver.py            (build-time agent generation)
  canonical/schemas/host_capability_contract.md      (host adapter layer)

---

## 1. Problem Statement

Static AGENT_SPECS produce generic agent surfaces (e.g., "The System Architect" with
archetype-level descriptions). The quality bar requires domain-specific agent surfaces
where names, descriptions, instructions, and starters are grounded in the client's
actual profession, domain, and working context.

Generic output: names like "The System Architect", descriptions like "Turns signal into
structures." Domain-adapted output: names like "The Framework Architect", descriptions
referencing the client's specific work and domain.

---

## 2. Archetype Constraint

The 7 archetypes defined in agent_definition_schema.md section 4 are invariant.
Domain adaptation changes surface expression only. It does not:

- Add, remove, or rename archetypes
- Change the archetype-to-signal mapping
- Alter the archetype's universal boundary definition
- Modify the archetype's structural function

Each adapted agent MUST retain its archetype assignment from AGENT_SPECS unchanged.
Each adapted agent MUST retain its filename from AGENT_SPECS unchanged.

---

## 3. Adaptation Input

Domain adaptation consumes the profile payload. The following fields constitute the
adaptation input:

```yaml
display_name:              string   # the client's name
primary_use_case:          string   # what the client is building or doing
target_audience:           string   # who the client serves or reaches
biggest_current_friction:  string   # the primary obstacle in the client's work
desired_outcome:           string   # what the client is working toward
profile_context:           string   # additional situational context
reflection:                string   # the client's self-assessment or narrative
```

All fields are consumed as-is from the resolved profile. Missing or empty fields
use the value `"Not provided."` and constrain adaptation quality but do not block it.

---

## 4. Adapted Agent Spec Schema

For each of the 7 archetypes, domain adaptation produces an adapted agent spec
with the following shape:

```yaml
adapted_name:              string        # domain-specific humanized name
                                         # must reference the client's domain or profession
                                         # must not be the generic archetype label
                                         # example: "The Framework Architect" (not "The System Architect")

adapted_description:       string        # one-line description referencing the client's domain
                                         # must mention the client by name or role
                                         # must describe what the agent does for this specific client
                                         # example: "Lisa's primary design agent for IDA --
                                         #   builds governance frameworks grounded in tikanga
                                         #   and Indigenous legal principles."

adapted_instructions:      string        # multi-paragraph narrative body
                                         # must open with "You are {adapted_name}, {display_name}'s
                                         #   {Archetype} agent for {domain}."
                                         # must contain a "Think like a..." framing specific to
                                         #   the client's profession
                                         # must weave in profile_context, primary_use_case,
                                         #   target_audience, and desired_outcome
                                         # must not repeat the profile payload verbatim as a list

adapted_operating_principles: list[str]  # 4-5 actionable operating principles
                                         # each must be grounded in the client's actual challenges
                                         # must reference friction, domain constraints, or
                                         #   profession-specific norms
                                         # must not be generic archetype advice
                                         # example: "Ground every framework decision in tikanga
                                         #   before adapting to Western governance structures."

adapted_starters:          list[str]     # exactly 4 conversation starters
                                         # each must reference a real scenario from the profile
                                         # must use the client's domain language
                                         # must not be generic archetype prompts
                                         # example: "Help me map the data sovereignty principles
                                         #   into a governance layer IDA partners can adopt."

adapted_boundaries:        string        # contextual boundary statement
                                         # must name what this agent does not do in terms of the
                                         #   client's specific role ecosystem
                                         # must name which other agent in the suite handles it
                                         # example: "You do not design governance frameworks --
                                         #   the Weaver handles structural design."

archetype:                 string        # unchanged from AGENT_SPECS
filename:                  string        # unchanged from AGENT_SPECS
```

### 4.1 Schema Invariants

- `archetype` and `filename` are pass-through fields. Adaptation MUST NOT modify them.
- `adapted_operating_principles` must contain 4-5 entries. Fewer than 4 is invalid.
- `adapted_starters` must contain exactly 4 entries.
- No adapted field may be empty or null.

---

## 5. Adaptation Authority

Domain adaptation is performed by model inference at build time through the host
adapter layer.

### 5.1 Invocation

The `/client` build pipeline (or host adapter) calls model inference with:

1. The profile payload (section 3)
2. The archetype function (from the Archetype Registry)
3. The static AGENT_SPEC for that archetype (as seed)

The model returns one adapted agent spec per archetype. The pipeline calls inference
7 times (once per archetype) or once with a batch prompt returning all 7.

### 5.2 Adaptation Prompt Contract

The adaptation prompt MUST provide:

- The full profile payload
- The archetype's universal boundary definition
- The static AGENT_SPEC fields as a seed/default
- The adapted agent spec schema (section 4) as the required output shape
- Explicit instruction that archetype and filename are immutable

The adaptation prompt MUST NOT:

- Allow the model to invent profile facts not present in the payload
- Allow the model to change the archetype assignment
- Allow the model to produce fewer than 4 operating principles or starters
- Include instructions that contradict agent_definition_schema.md

### 5.3 Adaptation Timing

Adaptation occurs during `_materialize_cached_profile` or its equivalent. The adapted
specs replace the static AGENT_SPECS as input to `_agent_prompt_text`. Adaptation is
a build-time operation, not a runtime operation. Once materialized, the adapted agent
files are static artifacts.

---

## 6. Rendering Contract

`_agent_prompt_text` (or its successor) renders each adapted agent spec into a Claude
Code subagent file conforming to agent_definition_schema.md section 3.3.

Mapping from adapted spec to rendered file:

| Adapted Spec Field            | Rendered Location                          |
|-------------------------------|--------------------------------------------|
| `filename`                    | file name (unchanged)                      |
| `adapted_name`                | `name:` in YAML frontmatter (kebab-cased)  |
| `adapted_description`         | `description:` in YAML frontmatter         |
| `adapted_instructions`        | body text (with operating principles inline)|
| `adapted_operating_principles`| embedded in body as principles list         |
| `adapted_starters`            | `## Conversation Starters` section          |
| `adapted_boundaries`          | embedded in body text                       |

The rendered file MUST conform to the format rules in agent_definition_schema.md
section 3.3.2.

---

## 7. Fallback Contract

If adaptation fails for any individual agent:

1. The pipeline falls back to the static AGENT_SPEC for that agent.
2. `_agent_prompt_text` renders the static spec as it does today.
3. The failure is logged but does not block the build.
4. Other successfully adapted agents are still used.

If adaptation fails for all 7 agents:

1. The pipeline falls back to the full static AGENT_SPECS set.
2. The build proceeds as if adaptation was not attempted.
3. The failure is logged.

Partial adaptation (some adapted, some static) is valid. There is no all-or-nothing
constraint.

---

## 8. Quality Criteria

An adapted agent spec is valid when all of the following hold:

| Criterion                    | Condition                                                    |
|------------------------------|--------------------------------------------------------------|
| Domain-specific name         | `adapted_name` references the client's domain, not the generic archetype label |
| Client-grounded description  | `adapted_description` is one line, mentions the client and their specific work |
| Profession-specific framing  | `adapted_instructions` contains "Think like a..." framing specific to the client's profession |
| Grounded principles          | `adapted_operating_principles` (4-5 items) reference the client's actual challenges, not generic advice |
| Scenario-based starters      | `adapted_starters` (4 items) reference real scenarios from the profile, not generic archetype prompts |
| Contextual boundaries        | `adapted_boundaries` names what this agent does not do in the client's specific context and names the responsible peer agent |
| Archetype preserved          | `archetype` unchanged from AGENT_SPECS                       |
| Filename preserved           | `filename` unchanged from AGENT_SPECS                        |

### 8.1 Quality Validation

Quality criteria are verified by inspection, not by automated schema checks. The
adaptation prompt should be engineered to consistently produce output meeting these
criteria. If a returned spec fails quality criteria but passes schema validation
(section 4.1), it is used. Quality is a prompt engineering concern, not a gate.

---

## 9. Constraints

- Do not modify the archetype registry or signal mapping during adaptation.
- Do not allow adaptation to produce agents with archetypes not in the registry.
- Do not allow adaptation to change filenames from the AGENT_SPECS mapping.
- Do not allow adaptation to invent profile facts not present in the payload.
- Do not treat adaptation as a runtime operation -- it is build-time only.
- Do not block the build if adaptation fails -- fall back to static specs.
- Do not require all 7 agents to adapt successfully -- partial adaptation is valid.
- If violated, agents may present fabricated domain context, break archetype
  integrity, or produce unrenderable files.

---

## 10. Authority

This document is the canonical contract for domain adaptation of client agents.

- Architect owns the adaptation schema and structural constraints.
- Engineering implements the adaptation pipeline in `profile_resolver.py`.
- QA validates that adapted output conforms to agent_definition_schema.md section 3.3.
- Runtime Truth Keeper validates that archetype assignments are preserved.
- Product Steward owns the decision of when adaptation is enabled or disabled.
