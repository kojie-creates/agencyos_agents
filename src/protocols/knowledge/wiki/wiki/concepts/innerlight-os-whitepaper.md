---
authority: derived
source: raw/pdf--InnerLight_OS_Final_Full_With_Boundary_v2.md, raw/InnerLight_OS_Whitepaper_v4.md
last_updated: 2026-04-05
---

# InnerLight OS Whitepaper

InnerLight OS is a **verification-constrained execution runtime** designed to enforce structural constraints on what is allowed to become real within AI systems. It solves the critical problem that modern AI systems generate outputs without requiring verification against reality — allowing invalid states to influence future behavior.

## Core Invariant

The foundational constraint is absolute:

> **Only states that are admissible at time t are allowed to become real.**

This is not a guideline or best practice. It is a constraint on existence within the system. A state that fails admissibility is not merely rejected — it is prevented from executing, influencing, and persisting. System failure occurs when this invariant is violated.

## System Definition

InnerLight OS treats outputs not as answers but as **claims**. A claim has no authority to act until it passes through an **execution boundary** that determines admissibility. Only after this evaluation may it become real.

**Agents produce work. The runtime decides whether that work is allowed to exist.**

## Key Concepts

### Execution Boundary

The execution boundary is the single point where the system decides whether a candidate state is allowed to become real. It evaluates:

- Whether the state was produced through a valid causal chain
- Whether it conflicts with the current canonical state
- Whether the authority that produced it is valid at this moment
- Whether required artifacts are present and verified

If any check fails, the candidate disappears entirely — no partial acceptance.

**Critical property:** Enforcement is implemented as the only path. No agent, role, or system component can bypass the boundary. All state mutation occurs within it. If an alternative route exists outside the boundary, the system is not enforcing its invariant.

### Admissibility

Admissibility is the determination of whether a state is allowed to exist and execute within the system. It is evaluated at the **moment of commitment**, not at the moment of proposal. A state may have been valid when proposed but become invalid if conditions change (authority revocation, canonical state evolution).

The system resolves this by evaluating all candidates against reality at time t — **time consistency**.

### Non-Participation

A rejected state is not stored as a failed attempt. It is treated as if it never existed:

- Does not enter memory
- Does not bias routing
- Does not influence scoring
- Does not alter future admissibility decisions

This property prevents systems from accumulating hidden errors over time.

### Mutation

The system is only allowed to change at one point: **after admissibility has been confirmed**.

- Before confirmation: all states are hypothetical
- After confirmation: states are real and canonical
- Mutation is atomic — either the entire state transition occurs, or none of it does
- No partial mutation or intermediate states can leak into the system

All state mutation occurs exclusively within the execution boundary.

### Enforcement

Enforcement is not implemented as a check that runs — it is implemented as the only path. The key properties:

- No alternative route from candidate state to execution exists
- All state mutation occurs within the boundary
- All execution is triggered from within the boundary
- If any path exists outside it, the system is no longer enforcing its invariant

### Time Consistency

Admissibility must be evaluated at the moment of commitment because:

- Authority may be revoked between proposal and commitment
- The canonical state may evolve
- Conditions may change

The system resolves this by evaluating all candidates against reality at time t.

## System Boundary

InnerLight OS defines its authority boundary precisely:

**Inside the system:** Reality is governed by admissibility
- Full control over what states are allowed to exist
- Full control over what transitions are permitted
- Full control over what influence is carried forward
- Complete enforcement of the admissibility constraint

**Outside the system:** Reality is governed by how committed outputs are used
- The system has no control after commitment
- Entities outside the system do not participate in admissibility
- The system does not claim to govern external consequences

This distinction is critical. Once a state has been admitted and becomes canonical, it may be used, observed, or acted upon outside the system. InnerLight OS guarantees only that the state was valid at the moment it became real — not that external interpretations or applications are correct.

## State Flow and Transitions

### Flow of Execution

1. **Signal:** Input enters the system treated as signal — an observation of intent, not a declaration of truth
2. **Candidate State:** The system constructs a proposed version of reality (may contain assumptions, incomplete reasoning, invalid conclusions)
3. **Dual Reality:** Two realities exist simultaneously:
   - Canonical state — what is known to be true
   - Candidate state — what is proposed as true
4. **Execution Boundary:** The candidate is evaluated for admissibility
5. **Committed State:** If admissible, the candidate becomes canonical; if rejected, it disappears

### Allowed State Transitions

- signal → candidate
- candidate → verification_pending
- verification_pending → committed (if admissible)
- verification_pending → rejected (if inadmissible)
- committed → canonical

### Forbidden Transitions

- signal → canonical
- candidate → canonical
- rejected → canonical
- rejected → candidate

Rejected states create zero residue in the system.

## Verification Schema

Verification requires simultaneous passage of all checks:

- Authority validity (role is authorized at time t)
- Artifact presence (all required artifacts exist)
- Criteria satisfaction (state meets all validation rules)
- Canonical consistency (no conflicts with current state)
- Mutation legality (transition is valid according to state model)
- Freshness at time t (admissibility evaluated at commitment time)

All checks must pass simultaneously. If any fails, the entire candidate is rejected.

## Failure Conditions

The system is considered broken if any of the following occur:

- A state mutates outside the boundary
- Execution occurs without admissibility evaluation
- Rejected states influence future outcomes
- Authority is assumed rather than enforced
- The boundary is bypassable

## Cross-References

- **[Schemas](concepts/schemas.md)** — Detailed schema definitions for verification, mutation, and state transitions
- **[Governance Overview](concepts/governance-overview.md)** — Work queue routing, signal classification, and role chain execution
- **[Router — Command Router](concepts/router.md)** — Host-side routing layer implementing execution boundary enforcement

The execution boundary and admissibility model are the operational core of InnerLight's governance and routing systems.

## Memory Model

- Only committed states persist in canonical memory
- Rejected states never enter any memory tier
- Rejected states produce no mutation, no dispatch, and no persistence
- The system remains fully auditable through immutable execution traces

## Observability and Testing

- System must reject 100% of inadmissible states across all four state classes and all six queue ingestion paths
- 336 tests pass as of 2026-04-05
- Each turn produces an immutable trace including state, checks, result, and timestamps
- The system must remain fully auditable

## Governance Extension [Added 2026-04-05]

As of 2026-04-05, the admissibility invariant has been extended upstream to cover all influence-bearing state in the system.

**Extended Invariant:** No state that can influence execution may do so unless it is admissible or explicitly marked non-authoritative.

This extension does not modify the execution boundary. It adds a prior enforcement layer: everything that feeds into the boundary — memory events, knowledge layer entries, work queue items, derived artifacts, and candidate formation inputs — is now governed by the same admissibility principle.

Five state classes are classified as influence-bearing, each governed by dedicated contracts:

- `admissibility_invariant_extended.md` — Foundational invariant, 5 state classes, 7 failure modes
- `candidate_formation_admissibility.md` — Formation inputs: provenance, freshness, authority classification
- `persistence_layer_governance.md` — Memory tiers, knowledge layer, derived artifact authority
- `queue_admissibility_contract.md` — 5 admission checks gate work queue open state
- `source_resolution_contract.md` — Claims traceable to canonical artifacts; no derived substitution

Work queue closure as of 2026-04-05: WQ-084 through WQ-128 all closed; 0 open tickets.

## Pre-Existence Admissibility [Added 2026-04-05]

A more fundamental guarantee beyond the governance extension: inadmissible state cannot be represented anywhere in the system. Construction failure is the complete outcome, not a trigger for downstream classification or repair.

Enforcement at construction time across all four state classes: candidate_state, memory_event, work_queue_item, and derived_artifact. Each class carries a typed construction gate that returns a typed ConstructionResult with `ok=False`, a failure_type drawn from 17 typed failure constants, missing field information, and a detail string. No partial object is produced.

> *Inadmissible state is unrepresentable. Construction failure is the complete outcome.*

See [Admissibility](admissibility.md) for full detail on construction gates and the queue ingestion gate.

## Global State Classification Schema [Added 2026-04-05]

A unified existence contract requires five fields on every constructable object: object_id, created_at, admissibility_class, source_provenance, and authority_binding. Admissibility classes are enumerated (constructable-authoritative, constructable-non-authoritative, draft, speculative) and membership is checked at construction time. An unknown class is a construction failure.

Enforcement in three layers: construction gate (primary, fires at instantiation), storage gate (secondary, blocks persistence of bypassed objects), influence gate (tertiary, prevents unauthorized influence by class).

## Non-Authoritative Elimination [Added 2026-04-05]

The system no longer permits non-authoritative influence-bearing state. The rule is binary: if state is influence-bearing, it is constructable-authoritative, or it does not exist. Exploratory reasoning artifacts are structurally separated from system state and are invisible to formation and execution paths.

## System Boundary [Updated 2026-04-05]

The prior system boundary guarantee (Section 12) remains unchanged externally. What has changed is the depth of the internal guarantee. In the prior version, enforcement was concentrated at the execution boundary; inadmissible state could exist upstream in intermediate stores. The pre-existence extension eliminates this. Inadmissible state cannot be constructed at any layer, cannot be held in a non-authoritative classification, and cannot enter the queue through any backdoor path.

Downstream consumers of admitted state can trust not only that outputs cleared the execution boundary, but that the entire upstream chain that produced them was subject to the same admissibility constraint.

## Conflict [2026-04-05]

**Source conflict:** This page was originally sourced from `raw/pdf--InnerLight_OS_Final_Full_With_Boundary_v2.md`. A new source `raw/InnerLight_OS_Whitepaper_v4.md` has been ingested. The v4 source is additive — it extends the v2 with Sections 12–15 (governance extension, pre-existence admissibility, global state classification schema, non-authoritative elimination, queue ingestion gate, updated system boundary, and updated observability stats). No v2 content is contradicted by v4; v4 supersedes v2 in operational status and test counts. This page now reflects both sources. Human review recommended to confirm the v4 source is the canonical version going forward.
