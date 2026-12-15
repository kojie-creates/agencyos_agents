# Arc Layer Amendment — Composed Archetype Sequences as Canonical Governance Primitive

**Governance weight:** binding on all Creative OS topology decisions
**wq_id:** WQ-UNI-348
**Status:** Canonical
**Owner:** Architect
**Amends:** `context/governance/agent_definition_schema.md`; Creative OS Master Canonical Spec (indexed via `knowledge/wiki/raw/memory_snapshot_2026-04-20/project_creative_os_topology.md`)
**Relates to:** `context/governance/witness_pattern.md`, `context/governance/archetype_registry_amendment_12.md`

---

## Preamble

This document formally introduces **Arc** as a new canonical layer in the Creative OS topology. Arc occupies the compositional gap between Signal (what activates) and Loop (the invariant temporal geometry). It is a governance primitive, not an implementation convenience.

**What Arc is:** A named, registered sequence of archetype firings that serves a coherent work intent. An Arc is to archetype composition what a sentence is to word choice — structure that makes archetype-level outputs purposeful rather than merely reactive.

**What Arc is not:** A script, a workflow, a prompt template, or a role. It does not prescribe model behavior — it names the governance shape that repeated archetype compositions take when they serve a recognizable intent.

---

## 1. Design Question — Registered vs. Discovered Arcs

**Decision: V1 ships registered arcs only. Discovered arcs are a Phase 2 extension.**

### Rationale

Registered arcs are explicitly named in governance with canonical sequence definitions. They are the vocabulary of governance-level composition — stable, reviewable, and enforceable.

Discovered arcs (arcs that emerge from observed repetition in signal flow) are valuable but introduce a bootstrapping problem: the system would need to name and stabilize discovered arcs before they can serve as governance primitives. In V1, that stabilization step is manual and architect-reviewed.

### V1 rule

Only arcs listed in Section 5 of this document are canonical. No arc may be used in agent definitions, handoff constraints, or governance contracts unless it appears in Section 5.

### Phase 2 extension (out of scope for this ticket)

Discovered arc detection: signal engine logs archetype firing sequences; architect reviews recurring sequences quarterly; approved discoveries are promoted to registered arcs via amendment.

---

## 2. Design Question — Creative OS Topology Amendment Location

**Decision: Arc is a new canonical layer inserted between Signal and Loop. Numbered as new §X (proposed §8a) in the Master Canonical Spec index, sitting between Signal (§8) and Loop (§9).**

### Current topology (reference)

```
Signal → [archetype activation] → Loop (invariant temporal geometry)
```

### Amended topology

```
Signal → Arc (composed archetype sequences) → Archetype Activation → Loop
```

### Location rationale

Signal activates. Arc composes. Loop geometries the temporal shape. This ordering is deliberate:

- Signal is the entry point (what activates the system)
- Arc is the first composition layer after activation (what coherent sequence of archetype firings serves this intent)
- Archetype activation is the atomic unit (individual archetype fires)
- Loop is the invariant temporal container (how the geometry of the interaction recurs)

This ordering mirrors how governance intent works: you identify the governance goal (Arc), then activate archetypes to serve it, then observe the recurring temporal pattern (Loop).

### Amendment to Master Canonical Spec

A new section §8a is added to the Master Canonical Spec index, reading:

> **§8a — Arc: Composed Archetype Sequences**
> Arc names coherent sequences of archetype firings that serve a specific governance intent. Defined in `context/governance/arc_layer_amendment.md`. No arc may be referenced in governance or agent definitions without canonical registration in that document.

---

## 3. Design Question — agent_definition_schema Relationship

**Decision: Add an optional `arcs` field to execution team and client agent definitions, listing the registered arcs the agent is authorized to execute. This is an additive, non-breaking change.**

### Schema change

In `context/governance/agent_definition_schema.md`, section 1 (Required Fields), add:

```yaml
arcs:                    list[string]  # optional — registered arcs this agent may invoke
                                      # each entry must be a registered arc name from
                                      # context/governance/arc_layer_amendment.md
                                      # absence of this field means the agent has no arc authorization
```

### Validation rule

- `arcs` values must match exactly (case-sensitive) entries in Section 5 of this document.
- An arc listed in an agent definition means the agent is authorized to participate in that arc's sequence. It does not mean the agent owns the arc.
- Arc authorization does not grant archetype permissions beyond what the agent's primary archetype already provides.

### Example

```yaml
name: qa-tester
archetype: Protector
arcs:
  - certification      # QA participates in the certification arc
  - drift-response     # QA participates in drift-response arc
```

---

## 4. Design Question — Canonical V1 Registered-Arc Set

**Decision: Four registered arcs in V1.**

### Arc 1: Certification

**Intent:** Confirm a claim, artifact, or state against an external standard and produce an attestation record.

**Composed archetype sequence:**

```
Sovereign (reads signal, determines need for certification)
  → Steward of Systems (validates process completeness)
    → Protector (checks boundary integrity)
      → Weaver (produces attestation artifact)
        → Steward of Process (records to governance log)
          → [Arbiter — see §7]
```

**Witness tetrad mapping:**

- Deed: production of attestation artifact (Weaver)
- Witness: external standard against which claim is certified (Sovereign activation)
- Testimony: attestation record in governance log
- Arbiter: QA Tester or Runtime Truth Keeper

**Trigger conditions:** Any `validation` signal on a feature ticket; any §4.5 lane attestation request; any compliance certification request.

---

### Arc 2: Drift-Response

**Intent:** Detect a deviation from stated intent, archetype alignment, or governance boundary, and restore alignment.

**Composed archetype sequence:**

```
Mystic (senses the drift — anomaly in expected pattern)
  → Protector (identifies boundary crossed)
    → Steward of Systems (maps what must change)
      → Sovereign (determines if drift is acceptable)
        → Weaver (executes correction)
          → [Arbiter — see §7]
```

**Witness tetrad mapping:**

- Deed: correction executed (Weaver)
- Witness: Mystic anomaly detection + Protector boundary check
- Testimony: before/after archetype alignment records
- Arbiter: Runtime Truth Keeper

**Trigger conditions:** `validation` signal with drift-flag; any quality gate failure indicating archetype misalignment; any §4.5 lane bounce.

---

### Arc 3: Consent-Withdrawal

**Intent:** Process the formal withdrawal of consent by a user or participant, revoke associated permissions, and confirm the revocation to the Arbiter.

**Composed archetype sequence:**

```
Sovereign (receives withdrawal signal, validates authority)
  → Steward of Process (determines affected permissions)
    → Protector (confirms boundary exit)
      → Steward of Systems (revokes access credentials)
        → Teacher (confirms revocation to the withdrawing party)
          → [Arbiter — see §7]
```

**Witness tetrad mapping:**

- Deed: permission revocation (Steward of Systems)
- Witness: Sovereign validating withdrawal authority
- Testimony: revocation record + confirmation to user
- Arbiter: Runtime Truth Keeper

**Trigger conditions:** Any consent-withdrawal signal from the signal engine; any user-initiated rights request (LGPD Article 18, GDPR Article 17 equivalent).

---

### Arc 4: Witness Tetrad

**Intent:** Complete a full Deed → Witness → Testimony → Arbiter cycle on any significant claim, ensuring no self-certification occurs.

**Composed archetype sequence:**

```
Weaver (performs the Deed)
  → Sovereign (activates as Witness — requires verification)
    → Steward of Process (produces Testimony artifact)
      → Protector (validates Testimony completeness)
        → [Arbiter — see §7]
```

**Witness tetrad mapping:**

- Deed: Weaver action
- Witness: Sovereign requiring external verification
- Testimony: Steward of Process artifact + Protector validation
- Arbiter: QA Tester or Runtime Truth Keeper (structurally separate from Weaver)

**Trigger conditions:** Any P0 integrity ticket; any §4.5 attestation gate; any governance decision requiring external verification.

---

## 5. Design Question — Signal Engine Relationship

**Decision: Signal engine remains the classifier for archetype activation. Arc is a higher-order composition layer above archetype activation. Signals do not directly name arcs — arc selection is determined by governance context (ticket type, stage, explicit governance contract), not by signal classification alone.**

### Mechanism

```
Signal arrives
  → Signal Engine classifies archetype
  → [Arc selection layer — see below]
    → Composed archetype sequence fires
      → Loop geometries the temporal shape
```

### Arc selection rules

Arc selection is **context-driven**, not signal-driven:

| Context | Arc |
|---|---|
| validation signal on feature ticket | Certification |
| validation signal with drift flag | Drift-Response |
| consent-withdrawal signal category | Consent-Withdrawal |
| §4.5 attestation gate | Witness Tetrad |
| P0 integrity ticket | Witness Tetrad |
| Default (any other signal) | No arc — archetype fires directly |

### Signal engine change (additive)

No change to signal-to-archetype mapping. Signal engine gains an optional `arc_resolution` step after archetype classification:

```
signal → archetype → [arc_resolution(signal, context) → arc] → composed sequence
```

If `arc_resolution` returns null, the system falls back to direct archetype activation (preserves backward compatibility).

---

## 6. Design Question — Witness Integration

**Decision: Arc is a governance-level expression of the Witness tetrad. Every arc maps explicitly to all four tetrad primitives. The Witness pattern's Rule 2 (completeness of tetrad) is enforced by requiring every registered arc to name its Deed, Witness, Testimony, and Arbiter.**

### Integration points

1. **Arc definition includes tetrad mapping** — every arc in Section 4 includes explicit Witness, Deed, Testimony, and Arbiter assignments. This is a structural requirement, not advisory.

2. **Arc-crossing-boundary Arbiter** — when an arc crosses a governance boundary (e.g., certification arc producing an artifact that crosses the internal/external boundary), the Arbiter for that boundary crossing is named explicitly in the arc definition.

3. **Lane model integration** — Lane A/B/C are Deed-doers; Lane D is the Arbiter for arc completion. Arc composition maps to lanes as: producer lanes execute the arc sequence; Lane D renders the Arbiter verdict.

4. **No arc without Arbiter** — per Witness Rule 2, an arc without a named Arbiter is incomplete. The registration criteria for V1 arcs require Arbiter designation.

### Tetrad completeness check

Every arc definition must pass this check:

- [ ] Deed is named (the action being performed)
- [ ] Witness is named (the mechanism requiring verification)
- [ ] Testimony is named (the evidence substrate)
- [ ] Arbiter is named (the structurally separate examiner)

Missing any element = arc is not registrable.

---

## 7. Design Question — Arbiter Authority for Arc-Crossing-Boundaries

**Decision: When an arc crosses a governance boundary, the Arbiter for that boundary crossing is determined by the boundary's entry contract. The Arbiter must be structurally separate from the Deed-doer at the boundary. If no Arbiter is designated in the boundary contract, the Runtime Truth Keeper serves as default Arbiter for all arc boundary crossings.**

### Boundary-crossing Arbiter table

| Boundary | Arbiter | Basis |
|---|---|---|
| Internal boundary (within same authority) | Runtime Truth Keeper | Default per this decision |
| External boundary (crosses to user/external system) | QA Tester (validation) or Runtime Truth Keeper (attestation) | Lane model role assignment |
| Lane boundary (producer → Lane D) | Lane D (QA + RTK) | Witness Rule 3 structural separation |
| Framework boundary (OBEXGATE EVF gate) | EVF Assess layer | OBEXGATE three-layer architecture |

### Authority constraint

The Arbiter for a boundary crossing must not share an authority root with the Deed-doer at that boundary. This is the Witness Author Independence rule (from `context/governance/authority_root_independence.md`).

If a proposed arc would place the same agent as both Deed-doer and Arbiter, the arc is invalid as registered and must be redesigned.

---

## 8. Design Question — Relationship to Loop

**Decision: Loop is the invariant temporal geometry. Arc is the sequence of archetype firings that traverses loops. Loops define how the same arc recurs; Arc defines what the arc is composed of.**

### Analogy

- Loop = the shape of a road (invariant: a loop is always a loop)
- Arc = the vehicle traveling the road (the composed sequence that moves through the loop)
- Archetype = the engine of the vehicle (what actually drives)

### Constraint

No arc may specify a temporal sequence that contradicts Loop geometry. For example, an arc that enters a loop but never exits is valid (a recurring arc); an arc that specifies a non-recurring exit from a loop without naming the exit Arbiter is incomplete.

---

## 6. Registered Arc Index (V1)

| Arc Name | Intent | Primary Archetypes | Arbiter |
|---|---|---|---|
| `certification` | Confirm claim against external standard | Sovereign, Steward of Systems, Protector, Weaver | QA Tester / Runtime Truth Keeper |
| `drift-response` | Detect and restore archetype alignment | Mystic, Protector, Steward of Systems, Sovereign, Weaver | Runtime Truth Keeper |
| `consent-withdrawal` | Process and confirm consent revocation | Sovereign, Steward of Process, Protector, Steward of Systems, Teacher | Runtime Truth Keeper |
| `witness-tetrad` | Complete full Deed → Witness → Testimony → Arbiter cycle | Weaver, Sovereign, Steward of Process, Protector | QA Tester / Runtime Truth Keeper |

---

## 7. Amendment Dependencies

This document amends:

1. **`context/governance/agent_definition_schema.md`** — adds optional `arcs` field to agent definition schema
2. **Creative OS Master Canonical Spec index** — adds §8a Arc layer reference

It does not amend:

- `context/governance/witness_pattern.md` — Arc is an expression of the tetrad, not an extension of it
- Signal engine implementation — arc resolution is an additive layer, not a breaking change
- Archetype registry — Arc does not add or modify archetypes

---

## 8. Phase 2 Items (Out of Scope for V1)

The following are identified but deferred:

- Discovered arc detection and promotion mechanism
- Arc registry API (runtime management of arc definitions)
- Arc cross-referencing (arcs that invoke sub-arcs)
- Automatic arc selection in signal engine (currently context-driven only)

---

## 9. Stop Condition

This architect brief is complete when:

- [x] All 8 design questions are resolved with explicit decisions
- [x] Registered V1 arc set is named and defined with tetrad mappings
- [x] Amendment dependencies are identified (agent_definition_schema additive change)
- [x] Phase 2 items are documented but not actioned
- [x] Witness tetrad completeness check is specified as a registration requirement
