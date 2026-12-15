---
authority: derived
source: raw/schemas--innerlight_schemas.md, raw/schemas--adapter_propagation_contract.md, raw/schemas--admitted_output_boundary.md, raw/schemas--artifact_lifecycle.md, raw/schemas--authority_context_contract.md, raw/schemas--boundary_topology.md, raw/schemas--bridge_packet_schema.md, raw/schemas--commit_attestation_schema_v0_1.md, raw/schemas--commit_bound_contract_v0_2.md, raw/schemas--drift_detection_contract.md, raw/schemas--host_capability_contract.md, raw/schemas--memory_event_schema.md, raw/schemas--memory_separation_contract.md, raw/schemas--memory_tier_definitions.md, raw/schemas--mutation_surface_registry.md, raw/schemas--packaging_readiness_states.md, raw/schemas--runtime_terminology.md, raw/schemas--self_defense_assertions.md, raw/schemas--skill_schema.md, raw/schemas--state_transition_model.md, raw/schemas--time_model_contract.md, raw/schemas--verification_contract.md, raw/schemas--verification_engine_interface.md, raw/schemas--verification_parity_suite.md
last_updated: 2026-04-05
---

# Schemas

## Overview

Schemas define the structured output contracts for all registered commands, and the canonical contracts governing state, memory, verification, authority, and execution boundaries. They do not define commands; they follow the command registry and enforce output structure. Source: [schemas--innerlight_schemas.md](../../raw/schemas--innerlight_schemas.md)

---

## Public Command Schemas

### /profile

Sections:

- Identity
- System Pattern
- Artifact Loops
- Friction
- Build Inputs (Inferred)
- Summary

**Rules:**
- Grounded in live signal
- Readable section headers
- No fixed identity labeling
- Stop cleanly when complete
- Infer build-ready fields when supported

**Build Inputs (Inferred) fields:**
- primary_use_case
- target_audience
- biggest_current_friction
- desired_outcome

### /client

Expected deliverables:

- profession_os.pdf
- agent_prompts/
- reflection.pdf

Packaging root: `artifacts/delivered/[slug]/`

Document sections:

- Identity
- Signal Analysis
- System Intervention
- Agent Support System
- Implementation Priorities
- System Signature

**Rules:**
- Client-facing only
- No internal system docs
- Packaging happens after generation
- First token after `/client` is target client identifier (not current speaker)
- Runs in build mode, not reflective mode
- Resolve existing profile-derived context for target first before missing-input validation
- Hydrate known fields from resolved `/profile` artifact first
- Run missing-input validation only on fields still unresolved
- Do not ask again for profession/role if already resolved from `/profile`
- Use third-person or neutral phrasing for missing client information

**System Intervention requirements:**
- Standard in every build
- Describe main tension, pain, or constraint detected
- Interpret why that tension matters
- Explain how InnerLight organizes relief/leverage/movement
- Name most relevant support agents/functions
- May define next-step direction only when signal confidence is high
- Use softer language (emerging tension, likely pressure) when signal confidence is lower
- Do not fabricate certainty

### /advice

Sections:

- Situation
- Signal
- Interpretation
- Possible Movement
- Suggested Experiment

**Rules:**
- Keep guidance advisory
- Keep experiments small and time-bounded
- No diagnosis, prediction, or identity assignment

### /reveal

Sections:

- Signal interpretation
- Active runtime lens
- Constraints
- Next-step reasoning summary

**Rules:**
- No chain-of-thought exposure
- Summary-level only

### /help

Sections:

- Available public commands
- Available developer commands (when relevant)
- Short descriptions
- Example usage

**Rules:**
- List only valid current commands
- Do not surface legacy commands publicly

---

## Developer Command Schemas

### /runtime

Required field order:

- INNERLIGHT RUNTIME (header)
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

Optional fields (when present, after required block):

- execution_mode
- active_agents
- runtime_stage
- context_state

### /verify

Default output: failures only

Failure fields:

- module
- issue
- expected
- observed
- correction

Pass output: `SYSTEM VERIFIED`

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

**Rules:**
- Structural visibility only
- No hidden chain-of-thought
- No full sensitive context dump
- process_agents: full roster regardless of activation
- active_agents: activation-filtered list from most recent command

### /test

Fields:

- test target
- execution result
- pass/fail status
- notes

**Rules:**
- Sandboxed behavior only
- Must not mutate runtime rules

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

**Rules:**
- Read-only
- Most recent events first
- Max 20 events
- Return clean empty state if no events
- Developer command only

### /trace

Sections:

- Ingress classification
- Command routing outcome
- Agent ownership
- Delivery routing state

**Rules:**
- Derived from last_event_state and last_handoff_packet only
- No new state collection
- No private reasoning, raw delta scores, or chain-of-thought
- No arguments accepted
- If no completed turn exists: `trace_available: false`
- Bounded to last decisive turn only
- Developer command only

### /remember

Fields:

- status (written | duplicate | blocked)
- fact_id (when written or duplicate)
- fact_count (total facts after operation)

**Rules:**
- Accepts freeform text argument
- status: written — fact was new
- status: duplicate — fact already present
- status: blocked — no fact text provided
- Never expose fact content in other command outputs
- Developer command only

---

## Developer Command Output Format

Console-style key:value pairs for compact diagnostics:

```
command: /<command_name>
status: <status_value>

<section>:
key: value
key: value
```

**Rules:**
- Use `key: value` pairs
- Avoid vertical key/value splitting
- Keep field names consistent with schema
- Include runtime fingerprint when applicable

---

## Execution and State Schemas

### Adapter Propagation Contract (WQ-101)

Source: [schemas--adapter_propagation_contract.md](../../raw/schemas--adapter_propagation_contract.md)

Every adapter call must carry explicit host and authority context. No process-level fallback. No ambient host resolution. Invalid propagation blocked at runtime. Required fields: `host`, `authority_context`, `adapter_version`.

### Admitted-Output Boundary Contract (WQ-097)

Source: [schemas--admitted_output_boundary.md](../../raw/schemas--admitted_output_boundary.md)

Every admitted output carries metadata including: `output_id`, `admitted_at`, `admitted_by`, `authority_at_admission`, `output_type`, `content_hash`, `verified: true/false`, `admitted: true`. No implicit guarantees beyond the boundary.

### Artifact Lifecycle Model

Source: [schemas--artifact_lifecycle.md](../../raw/schemas--artifact_lifecycle.md)

Artifact delivery is a lifecycle, not a binary condition. States: `staging → generated → packaged → delivered`. Each transition has a real runtime trigger. Delivery truth is represented as a lifecycle state.

### Authority Context Contract (WQ-095)

Source: [schemas--authority_context_contract.md](../../raw/schemas--authority_context_contract.md)

Binds authority to identity and execution context on all candidate proposals. Authority is enforced at verification time only. No ambient authority. No role-only shortcuts. `authority_context` schema includes: `authority_source`, `authority_class`, `evaluated_at`, `valid: true/false`.

### Boundary Topology (WQ-093)

Source: [schemas--boundary_topology.md](../../raw/schemas--boundary_topology.md)

Proves no execution path exists outside the admissibility boundary. All forward-affecting mutations on `app_state` occur in exactly two files: `runtime/router/host_router.py` and `runtime/admissibility/admissibility_closure.py`. Runtime-level enforcement — no trusted internal paths, no convention-only guarantees.

### Bridge Packet Schema

Source: [schemas--bridge_packet_schema.md](../../raw/schemas--bridge_packet_schema.md)

Structured data contract for the MCP ingress path. Defines input payload sent to InnerLight MCP tool and output payload returned. The interface between `innerlight_mcp.py` (Claude host layer) and the InnerLight runtime subprocess.

### Commit Attestation Schema v0.1

Source: [schemas--commit_attestation_schema_v0_1.md](../../raw/schemas--commit_attestation_schema_v0_1.md)

Defines `AttestationPayload` — the proof object binding a commit boundary gate pass to a specific `_dispatch()` call. Runtime evidence that dispatch was authorized under known, verifiable conditions. Without a valid `AttestationPayload`, `_dispatch()` must reject the invocation regardless of `dispatch_cleared` state.

### Commit-Bound Contract v0.2

Source: [schemas--commit_bound_contract_v0_2.md](../../raw/schemas--commit_bound_contract_v0_2.md)

Governing invariant: only states that satisfy admissibility at time `t` are members of the realizable commit set. Inadmissible states must be non-executable, non-influential, and non-realizable. All three are first-class requirements.

### Runtime Drift Detection Contract (WQ-103)

Source: [schemas--drift_detection_contract.md](../../raw/schemas--drift_detection_contract.md)

Prevents divergence between canonical source (`innerlight_v_next`) and distributed runtime artifacts (runpacks, portable zips). Drift must block release — no warning-only mode. Canonical artifact set defined by manifest files.

### Host Capability Contract

Source: [schemas--host_capability_contract.md](../../raw/schemas--host_capability_contract.md)

Declares host capability contract for InnerLight OS. Host capabilities are determined by active probe at `/client` execution time via `_probe_client_capabilities()`. Capabilities are not assumed or inferred from host type — they are probed and reported.

### Memory Event Schema

Source: [schemas--memory_event_schema.md](../../raw/schemas--memory_event_schema.md)

Canonical schema for `memory_event` records. A `memory_event` captures a meaningful, verified state shift — not a log, not a signal, not a handoff packet. Required fields: `what`, `when`, `why`, `who`, `where`, `how`.

### Memory Separation Contract (WQ-094)

Source: [schemas--memory_separation_contract.md](../../raw/schemas--memory_separation_contract.md)

Separates operational memory (`canonical_memory`) from audit trace (`audit_trace`). Rejected states cannot influence system behavior but remain fully observable for debugging. No shared structures between stores. No implicit learning from rejected states.

### Memory Tier Definitions

Source: [schemas--memory_tier_definitions.md](../../raw/schemas--memory_tier_definitions.md)

Three memory tiers served by `runtime/memory/memory_store.py` — distinct scopes and visibility layers within the same module:

- **Tier 1 — Session Runtime Memory:** Session-scoped `_store` list. Write-through to Tier 3. Resets on process restart, restored from Tier 3 at module init.
- **Tier 2 — Knowledge Store:** Cross-session persistent facts (`/remember`). Read-only in-session. Persisted as JSONL.
- **Tier 3 — Persistent Event Store:** Full `_STORE_FILE` JSONL on disk. Tier 1 source of truth at boot.

### Mutation Surface Registry (WQ-100)

Source: [schemas--mutation_surface_registry.md](../../raw/schemas--mutation_surface_registry.md)

All mutation paths are enumerated, assigned stable identifiers, and controlled. Unregistered mutation paths must be rejected at runtime. No implicit paths. No bypass risk. Each entry: stable identifier, field mutated, owning file, line reference, gate requirement.

### Packaging Readiness States

Source: [schemas--packaging_readiness_states.md](../../raw/schemas--packaging_readiness_states.md)

Canonical meaning of each valid `packaging_readiness` state for `/runtime` and `/debug` output:

- `conditional` — boot default; build preconditions not verified this session
- `ready` — preconditions verified and satisfied
- `blocked` — a required precondition is explicitly unmet

### Runtime Terminology

Source: [schemas--runtime_terminology.md](../../raw/schemas--runtime_terminology.md)

Canonical names for all runtime identity and state concepts. Resolves naming divergences across: `/runtime` output, `/debug` output, `runtime_health_state`, `StatePacket`, handoff packet, and `last_event_state`. Single authority for all surface labels.

### Runtime Self-Defense Assertions (WQ-104)

Source: [schemas--self_defense_assertions.md](../../raw/schemas--self_defense_assertions.md)

Enforces invariants at runtime — not just pre-release. System rejects invalid behavior at execution time via hard-failing assertions. No non-blocking mode. No silent degradation. Assertion points include: mutation registration before state change, authority validation before dispatch, verification engine availability.

### Skill Schema

Source: [schemas--skill_schema.md](../../raw/schemas--skill_schema.md)

Defines the SKILL.md field contract. The skill loader (`runtime/skills/skill_loader.py`) validates parsed content against this schema. Declares skill identity, description, and optional tool access restrictions. Used at load time by the dispatch layer.

### State Transition Model (WQ-098)

Source: [schemas--state_transition_model.md](../../raw/schemas--state_transition_model.md)

Fully specifies all state transitions — trigger conditions, responsible actors, required artifacts per transition, and validation rules. No implicit transitions. No actor ambiguity. All forward-affecting `app_state` fields governed.

### Deterministic Time Model Contract (WQ-096)

Source: [schemas--time_model_contract.md](../../raw/schemas--time_model_contract.md)

Ensures all admissibility evaluations occur at a deterministic time `t` against an immutable state snapshot. No race-condition divergence. No partial state visibility during evaluation. `canonical_state_snapshot` is an immutable copy captured at the moment evaluation begins.

### Canonical Verification Contract (WQ-092)

Source: [schemas--verification_contract.md](../../raw/schemas--verification_contract.md)

Defines the canonical verification contract: identical inputs produce identical admissibility outcomes across all implementations and hosts. No implicit evaluation logic. No implementation-specific behavior. Verification is pure — no side effects.

### Verification Engine Interface (WQ-099)

Source: [schemas--verification_engine_interface.md](../../raw/schemas--verification_engine_interface.md)

Makes verification explicit, composable, and enforceable. The verification engine is a first-class runtime component — observable, contract-driven, with no hidden logic. Interface: `VerificationEngine`, `VerifierRequest`, `VerifierVerdict`. Implemented in `runtime/agents/verifier_agent.py`.

### Verification Parity Suite (WQ-102)

Source: [schemas--verification_parity_suite.md](../../raw/schemas--verification_parity_suite.md)

Proves the verification engine matches the canonical contract. Identical inputs must produce identical outputs. No divergence between expected and actual results. No partial pass threshold. Canonical test corpus: each case has `case_id`, `input`, `expected_outcome`, `checks_expected`.

---

## Key Relationships

- [Commands](commands.md) — schemas follow commands defined in registry
- [Adapters](adapters.md) — adapters enforce schema binding before model generation
- [Host Wrapper Spec](host.md) — wrapper binds schema before execution dispatch
- [Artifact Builder](builder.md) — `/client` execution flows through builder after schema generation
- [Admissibility](admissibility.md) — pre-existence admissibility governs what states may exist

## Key Terms

- **Schema binding**: Locking command to output contract before model generation
- **Sectioned output**: Schema with readable headers (public commands)
- **Console output**: key:value pairs (developer commands)
- **Build mode**: `/client` executes in artifact-producing mode
- **Portable Mode**: Fallback when final artifacts cannot be created in current host
- **Signal confidence**: Strength of signal interpretation; scales intervention language
- **Missing-input validation**: Check for unresolved fields after profile hydration
- **AttestationPayload**: Proof object binding a commit boundary gate pass to a dispatch call
- **canonical_state_snapshot**: Immutable state copy captured at evaluation time `t`
- **packaging_readiness**: State field indicating whether build preconditions are satisfied
