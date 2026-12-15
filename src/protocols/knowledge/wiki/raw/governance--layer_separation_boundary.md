# Layer Separation Boundary: Persistence Execution Layer vs Role Pipeline Layer

**Status:** canonical
**Signal:** boundary_definition
**Produced in response to:** Jake's structural claim — "candidate_state must exist as a first-class artifact in the role pipeline; Engineering hands off files, not candidate_state objects"
**Authority:** canonical/governance/

---

## 1. Finding

The persistence execution layer and the role pipeline layer are **structurally separate**. They govern different execution contexts. WQ-117's candidate_state independence invariant applies to the persistence layer only. It does not apply to the role pipeline layer, and the role pipeline does not require candidate_state objects as typed artifacts.

Jake's claim is correct about the persistence layer. It does not identify a gap in the role pipeline.

---

## 2. What Each Layer Governs

### 2.1 Persistence Execution Layer

Governed by:
- `candidate_state_schema.md` (WQ-117)
- `candidate_formation_admissibility.md` (WQ-112)
- `admissibility_invariant_extended.md` (WQ-111)
- `commit_bound_contract_v0_2.md`

**This layer governs:**
- State objects that persist across turns, sessions, or system boundaries
- Candidate state that crosses the execution boundary into canonical memory, the work queue, or projection layers
- Formation of typed artifacts with provenance chains, freshness markers, and authority classification
- The separation between exploratory state and candidate state that can acquire influence

**The falsifiability requirement applies here** because persistence is where state becomes durable and influential. A candidate that crosses into persistence must be independently constructable and evaluable against canonical state — otherwise the system cannot prove deviation was possible after the fact.

**Artifacts in this layer:** `candidate_state` objects, `work_queue_item` objects, `memory_event` objects, `derived_artifact` objects.

### 2.2 Role Pipeline Layer

Governed by:
- `execution_layer_rules.md`
- `validation_layer_rules.md`
- `role_handoff_schema.md`
- `governance_router.md`

**This layer governs:**
- Scoped implementation work flowing through Engineering → QA → RTK
- Alignment checking: does the output match the spec, scope, and constraints in the handoff packet?
- Truth verification: are delivery and execution claims supported by evidence?
- Role separation: Engineering does not validate, QA does not implement, RTK does not fix

**The falsifiability requirement does not apply here** in the WQ-117 sense. The role pipeline does not produce persistent state objects — it produces implementation artifacts (files, docs, specs) evaluated against a bounded handoff packet. The evaluation is alignment-based by design.

**Artifacts in this layer:** files, spec documents, implementation outputs — evaluated against the incoming `role_handoff_schema` packet, not against independently formed canonical state objects.

---

## 3. Why the Two Layers Are Separate

The role pipeline layer operates on **bounded, turn-scoped work** defined by a handoff packet. Each packet specifies inputs, constraints, and a stop condition. The evaluation context is fully defined within the packet — there is no cross-turn persistent state that could be corrupted by a missing provenance chain.

The persistence layer operates on **durable state** that survives turns and accumulates influence. This is where independence between canonical and candidate state matters: without it, a candidate can quietly become canonical without a recorded decision boundary.

Conflating the two would require Engineering to construct a `candidate_state` object with provenance chain, freshness marker, and authority classification for every implementation task — even a one-line comment fix. That is not the intent of WQ-117. WQ-117 governs state that crosses into persistence, not every artifact produced during execution.

---

## 4. Where Jake's Claim Does Apply

Jake's falsifiability requirement is correctly applied to:

- Work queue item formation (WQ-119, WQ-120)
- Memory event construction (admissibility gates)
- Candidate state crossing into projection, embedding, or retrieval layers
- Any state object that becomes durable and is later evaluated against canonical state

In those contexts, the system must be able to prove: "this candidate was independently constructable and could have been rejected." The construction gates in `runtime/admissibility/construction_gates.py` enforce this.

---

## 5. What the Role Pipeline Actually Provides

The role pipeline provides **alignment verification and truth grounding** — not falsification in the WQ-117 sense. This is appropriate for its execution context.

What it guarantees:
- Output matches the spec defined in the handoff packet (QA)
- Delivery and execution claims are supported by evidence (RTK)
- Role separation prevents implementation from contaminating validation

What it does not guarantee (and is not required to):
- That an alternative implementation was independently constructable
- That the evaluation was performed against a canonical state object
- That deviation from canonical state was provably possible

These guarantees are required at the persistence boundary, not the role pipeline boundary.

---

## 6. Conclusion

| Question | Answer |
|---|---|
| Are the two layers the same execution context? | No — structurally separate |
| Does WQ-117 apply to the role pipeline? | No — scoped to persistence layer |
| Does the role pipeline have a falsifiability gap? | No — alignment verification is correct for its context |
| Where does Jake's claim apply? | Persistence layer — construction gates, queue admissibility, memory formation |
| Is there an implementation gap to close? | No — the separation is already correct |

---

## 7. Constraints on Downstream Work

- Do not require Engineering to construct `candidate_state` objects for role pipeline tasks
- Do not add provenance chains or freshness markers to role handoff packets
- Do not modify `execution_layer_rules.md` or `validation_layer_rules.md` based on this finding
- WQ-117 and WQ-112 remain scoped to the persistence layer — no changes required
- If a future work item crosses the persistence boundary, the construction gates in `runtime/admissibility/` apply
