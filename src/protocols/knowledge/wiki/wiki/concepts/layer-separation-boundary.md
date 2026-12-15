---
authority: derived
source: raw/governance--layer_separation_boundary.md
last_updated: 2026-04-06
---

# Layer Separation Boundary: Persistence Execution Layer vs Role Pipeline Layer

## Overview

The persistence execution layer and the role pipeline layer are structurally separate. WQ-117's candidate_state independence invariant applies to the persistence layer only — not to the role pipeline layer. The role pipeline does not require candidate_state objects as typed artifacts.

**Source:** `raw/governance--layer_separation_boundary.md`

## What Each Layer Governs

### Persistence Execution Layer

Governed by: `candidate_state_schema.md` (WQ-117), `candidate_formation_admissibility.md` (WQ-112), `admissibility_invariant_extended.md` (WQ-111), `commit_bound_contract_v0_2.md`

Governs state that persists across turns, sessions, or system boundaries — candidate state crossing into canonical memory, work queue, or projection layers. The falsifiability requirement applies here because persistence is where state becomes durable and influential.

**Artifacts:** `candidate_state`, `work_queue_item`, `memory_event`, `derived_artifact`

### Role Pipeline Layer

Governed by: `execution_layer_rules.md`, `validation_layer_rules.md`, `role_handoff_schema.md`, `governance_router.md`

Governs bounded, turn-scoped implementation work flowing through Engineering → QA → RTK. Evaluation is alignment-based: does output match the spec, scope, and constraints in the handoff packet?

**Artifacts:** files, spec documents, implementation outputs — evaluated against the incoming `role_handoff_schema` packet.

The falsifiability requirement does not apply to the role pipeline in the WQ-117 sense. There is no cross-turn persistent state that could be corrupted by a missing provenance chain.

## Why the Two Layers Are Separate

The role pipeline operates on bounded, turn-scoped work fully defined by a handoff packet. The persistence layer operates on durable state that survives turns and accumulates influence. Conflating the two would require Engineering to construct full `candidate_state` objects with provenance chains for every implementation task — even a one-line comment fix. That is not the intent of WQ-117.

## Where the Falsifiability Requirement Does Apply

- Work queue item formation (WQ-119, WQ-120)
- Memory event construction (admissibility gates)
- Candidate state crossing into projection, embedding, or retrieval layers

In those contexts, the system must prove: "this candidate was independently constructable and could have been rejected." The construction gates in `runtime/admissibility/construction_gates.py` enforce this.

## Constraints on Downstream Work

- Do not require Engineering to construct `candidate_state` objects for role pipeline tasks
- Do not add provenance chains or freshness markers to role handoff packets
- Do not modify `execution_layer_rules.md` or `validation_layer_rules.md` based on this finding
- WQ-117 and WQ-112 remain scoped to the persistence layer — no changes required
