---
authority: derived
source: raw/governance--pre_existence_admissibility_invariant.md, raw/governance--global_state_classification_schema.md, raw/governance--non_authoritative_elimination.md
last_updated: 2026-04-05
---

# Admissibility

## Overview

Admissibility governs what is allowed to exist in the InnerLight system. It operates at two layers: the execution boundary (whether a candidate state is allowed to become real) and the pre-existence layer (whether a state object is allowed to be constructed at all). Both layers enforce the same invariant — inadmissible state cannot execute, influence, or persist — but the pre-existence layer catches violations earlier, before an object reaches the execution boundary.

## Pre-Existence Admissibility Invariant

Inadmissible state is unrepresentable. Construction failure is the complete outcome, not a trigger for classification or repair. This means:

- A state that fails construction does not exist — it is not stored, not logged as a failed attempt, and not available for downstream handlers
- There is no partial object, no auto-fill of missing fields, and no fallback to a non-authoritative classification
- Absence of required fields equals non-existence; the system does not attempt to infer or complete missing data

This invariant applies at construction time across all four state classes: candidate_state, memory_event, work_queue_item, and derived_artifact.

**Source:** `canonical/governance/pre_existence_admissibility_invariant.md`

## Global State Classification Schema

All constructable state objects must carry five required fields:

- `object_id` — stable identifier
- `created_at` — construction timestamp
- `admissibility_class` — membership in CONSTRUCTABLE_CLASSES
- `source_provenance` — traceable origin of the state
- `authority_binding` — authority under which construction is permitted

**CONSTRUCTABLE_CLASSES** (enumerated):

- `constructable-authoritative` — influence-bearing; full execution rights
- `constructable-non-authoritative` — context-only; no influence on formation or execution
- `draft` — pre-admissibility working state; not influence-bearing
- `speculative` — exploratory; structurally separated from system state

An unknown admissibility_class value is a construction failure. There is no default assignment.

**INFLUENCE_BEARING_CLASSES** (enumerated): `{constructable-authoritative}` — only this class may influence formation or execution.

**Enforcement architecture:**

1. Construction gate (primary) — fires at instantiation; blocks object creation on failure
2. Storage gate (secondary) — blocks persistence of objects that bypassed or weakened the construction gate
3. Influence gate (tertiary) — prevents objects that cleared prior layers from influencing formation or execution if their admissibility class does not permit it

**Source:** `canonical/governance/global_state_classification_schema.md`

## Non-Authoritative Elimination

WQ-111 Category B permitted non-authoritative influence-bearing state as a valid holding category — objects explicitly marked non-authoritative but still residing in influence-capable stores. This category is eliminated.

The rule is now binary: if state is influence-bearing, it is `constructable-authoritative`, or it does not exist. No third classification exists.

Exploratory reasoning artifacts — intermediate analysis, speculative proposals, working hypotheses — are valid in the system but must be held in structurally separate exploratory storage. They are invisible to formation and execution paths. They cannot be promoted in-place to an admissible class. Migration of any existing non-authoritative influence-bearing state follows one of three paths: reclassify as admissible (if it meets the full existence contract), move to exploratory storage, or remove.

**Five authority leakage failure modes** (now governed):
- exploratory-to-formation leakage
- soft reclassification
- non-authoritative queue contamination
- exploratory memory write
- derived artifact authority promotion

**Source:** `canonical/governance/non_authoritative_elimination.md`

## Construction Gates

Runtime enforcement lives in `runtime/admissibility/construction_gates.py`. Each state class has a dedicated gate:

- `CandidateConstructionGate` — validates candidate_state; checks admissibility_class enum membership
- `MemoryEventConstructionGate` — validates memory_event; requires admissible=True, authority_class="canonical", and all body fields (what/when/why/who/where/how)
- `QueueItemConstructionGate` — validates work_queue_item; checks admissibility_class and enforces INFLUENCE_BEARING_CLASSES for queue items
- `DerivedArtifactConstructionGate` — validates derived_artifact; checks artifact_type, source_artifacts, derivation_method, source_provenance block, and authority_class

**17 typed failure constants** cover all failure surfaces across all four classes. A gate failure returns a typed `ConstructionResult` with `ok=False`, `failure_type`, `missing_fields`, and `detail`. No partial object is produced.

## Queue Ingestion Gate

`runtime/admissibility/queue_ingestion_gate.py` covers the second admissibility surface: work items arriving through paths that bypass the constructor.

**Six enumerated ingestion paths:**
1. Direct construction (via QueueItemConstructionGate)
2. Markdown parse (items loaded from work_queue.md at runtime)
3. Rehydration (items deserialized from stored state)
4. Status transition to open (items promoted from non-executable status)
5. Normalization (items transformed through data normalization pipelines)
6. Manual append (items added directly to the markdown file; enforced at next load)

**Gate behavior:**
- Non-executable statuses (draft, closed, speculative) → skipped
- Open/in_progress items → full admissibility check
- Unknown status → quarantined
- Speculative source language in provenance → quarantined regardless of declared class
- Exceptions → quarantined (fail-closed); no false admissions

`INGESTION_PATHS` serves as both the enforcement registry and the closure report.

## Key Relationships

- [Governance Overview](governance-overview.md) — governance layer that routes work through admissibility-gated paths
- [Schemas](schemas.md) — existence contract fields align with canonical schemas

## Key Terms

- **Pre-existence admissibility**: Inadmissible state is unrepresentable at construction time
- **Construction gate**: Typed validation fired at instantiation; failure = no object
- **CONSTRUCTABLE_CLASSES**: Enumerated valid values for admissibility_class
- **INFLUENCE_BEARING_CLASSES**: Classes permitted to influence formation/execution
- **Non-authoritative elimination**: Binary authority rule replacing WQ-111 Category B
- **Queue ingestion gate**: Admissibility enforcement at all six queue entry paths
- **Fail-closed**: Exceptions produce quarantine, never false admission
- **Exploratory storage**: Structurally separate from system state; invisible to formation/execution
