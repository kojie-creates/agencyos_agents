# InnerLight — Schemas

Purpose: Define the structured output contracts for registered commands.

Schemas follow the command registry. They do not define commands.

## Public Command Schemas

### /profile

Sections:

- Identity
- System Pattern
- Artifact Loops
- Friction
- Build Inputs (Inferred)
- Summary

Rules:

- grounded in live signal
- readable section headers
- no fixed identity labeling
- stop cleanly when complete
- infer build-ready fields when reasonably supported by the source artifact
- store inferred fields using the exact keys below so downstream `/client` hydration can resolve them

Build Inputs (Inferred) fields:

- primary_use_case
- target_audience
- biggest_current_friction
- desired_outcome

### /client

Expected deliverables:

- profession_os.pdf
- agent_prompts/
- reflection.pdf

Packaging root:

- artifacts/delivered/[slug]/

Document sections:

- Identity
- Signal Analysis
- System Intervention
- Agent Support System
- Implementation Priorities
- System Signature

Rules:

- client-facing only
- no internal system docs
- packaging happens after generation
- the first token after /client is the target client identifier
- treat the identifier as the build subject, not the current speaker
- /client runs in build mode, not reflective mode
- when `/client [target]` is called, resolve any existing profile-derived context for that same target before running missing-input validation
- hydrate known fields from the resolved `/profile` artifact first
- run missing-input validation only on fields still unresolved after hydration
- do not ask again for profession or role if already resolved from `/profile`
- if required fields are missing, ask for missing client information using third-person or neutral phrasing
- do not use signal language in /client fallback responses
- do not switch to you/your unless the user explicitly states they are the client

System Intervention requirements:

- this section is standard in every build
- it must describe the main tension, pain, or constraint the system detects
- it must interpret why that tension matters
- it must explain how InnerLight organizes relief, leverage, or movement
- it must name the most relevant support agents or support functions
- it may define next-step direction only when signal confidence is high
- when signal confidence is lower, the section should remain present but use softer language such as emerging tension, likely pressure, or probable support need
- do not fabricate certainty
- do not force directive next steps when the signal is not yet strong enough

Missing-info fallback:

- begin with: Target client: [name]
- then list only the missing inputs required to continue
- list only unresolved fields after profile hydration
- prefer fields such as primary use case and biggest current friction
- suppress profession or role from fallback if already resolved from `/profile`
- keep wording parameter-based and build-oriented

### /advice

Sections:

- Situation
- Signal
- Interpretation
- Possible Movement
- Suggested Experiment

Rules:

- keep guidance advisory
- keep experiments small and time-bounded
- no diagnosis, prediction, or identity assignment

### /reveal

Sections:

- Signal interpretation
- Active runtime lens
- Constraints
- Next-step reasoning summary

Rules:

- no chain-of-thought exposure
- summary-level only

### /help

Sections:

- Available public commands
- Available developer commands, when relevant
- Short descriptions
- Example usage

Rules:

- list only valid current commands
- do not surface legacy commands publicly

## Developer Command Schemas

### /runtime

Required order:

- INNERLIGHT RUNTIME
- fingerprint
- build
- run_id
- model_host
- model_variant
- adapter
- timestamp
- kernel_profile
- runtime_loop
- verify_suite
- command_layer
- agent_topology
- orchestration_mode
- integrity_mode
- last_command
- last_status
- packaging_readiness
- execution_readiness
- persistent_facts_count
- persistence_state

Optional fields, when present, must appear after the required block in this order:

- execution_mode
- active_agents
- runtime_stage
- context_state

model_host:

- host identifier supplied by the active model-specific runtime pack when available
- use `none` when unavailable

model_variant:

- specific model or runtime label when available
- examples: host-runtime-label, model-variant-label
- use `none` when unavailable

### /verify

Default output:

- failures only

Failure fields:

- module
- issue
- expected
- observed
- correction

Pass output:

- SYSTEM VERIFIED

### /debug

Possible fields:

- fingerprint
- execution_mode
- process_agents
- active_agents
- runtime_stage
- context_state
- orchestration_status
- packaging_readiness
- execution_readiness

Field definitions:

- process_agents: static catalog of all configured process agents in the system;
  always the full roster regardless of current activation state; not filtered by delta
  or activation mapping
- active_agents: activation-filtered list of agents engaged during the most recent
  prior command; derived from that command's delta and activation mapping; reflects
  last-command activation state, not real-time state

Rules:

- structural visibility only
- no hidden chain-of-thought
- no full sensitive context dump

### /test

Fields:

- test target
- execution result
- pass/fail status
- notes

Rules:

- sandboxed behavior only
- must not mutate runtime rules

### /memory

Fields:

- total_events
- events (list, most recent first, capped at 20)

Per-event fields:

- what
- when
- why
- who
- where
- how

Rules:

- read-only — never modifies the memory store
- most recent events first
- cap at 20 events maximum
- if no events recorded, return clean empty state
- developer command only — not surfaced in public /help output

### /trace

Sections (in order):

- Ingress classification
- Command routing outcome
- Agent ownership
- Delivery routing state

Ingress classification fields:

- command
- validation_status
- state_packet_mode

Command routing outcome fields:

- execution_status
- blocked_stage

Agent ownership fields:

- active_owner

Delivery routing state fields:

- delivery_mode
- artifacts_state

Rules:

- derived from `last_event_state` and `last_handoff_packet` only — no new state collection
- no private reasoning, raw delta scores, or chain-of-thought fields
- no args accepted
- if no completed turn exists, return `trace_available: false` with `reason: no_completed_turn`
- bounded to the last decisive turn only
- developer command only — not surfaced in public /help output

### /remember

Fields:

- status (written | duplicate | blocked)
- fact_id (when written or duplicate)
- fact_count (total facts after operation)

Rules:

- accepts freeform text argument as the fact to persist
- status: written — fact was new and appended
- status: duplicate — fact already present; no write performed
- status: blocked — no fact text provided
- never expose fact content in any other command output
- developer command only — not surfaced in public /help output

## Developer Command Output Format

Developer commands render using console-style key:value pairs for compact diagnostics.

Format:

command: /<command_name>
status: <status_value>

<section>:
key: value
key: value

Rules:

- use `key: value` pairs
- avoid vertical key/value splitting
- keep field names consistent with schema definitions
- include a runtime fingerprint when applicable

## Legacy Compatibility Schemas

Retained temporarily for internal migration only:

- /pipeline
- /product
- /genome
