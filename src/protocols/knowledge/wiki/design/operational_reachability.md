# OBEXGATE Operational-Reachability Dimension -- Strategic Architectural Design

**Ticket:** WQ-UNI-3012 (P3, strategic governance amendment)
**Author:** Architect
**Date:** 2026-04-27
**Status:** Design -- awaiting Product Steward review
**External attribution rule:** This document uses OBEXGATE-internal vocabulary only. No external frameworks (ILA, IGA, or any third-party) are cited as design authority, implementation source, or structural precedent. External evidence of the gap is acknowledged in the ticket description only.

---

## 1. Dimension Decision -- 7th Dimension vs Enforce Subclause

### Conclusion

**Neither.** Operational-reachability is not a new dimension and is not merely a subclause of Enforce. It is a **cross-cutting timing assumption** that surfaces implicit properties across three existing dimensions. The Six Dimensions canonical frame remains at six. The property is expressed through targeted amendments to Assessment (D1), Enforce (D2), and Witness (D3).

### Analysis

| Option | Assessment | Brand impact |
|--------|-----------|--------------|
| **7th Dimension** ("Reachable" / "Throughputable") | Adds a new noun to the public locked frame. Six is a concise number; seven breaks the pattern. Risk of diluting "Sovereign" as the closure dimension. Creates precedent for further expansion. | **High.** Six Dimensions is locked 2026-04-20. CMO must coordinate any public-frame change. Adding a 7th mid-launch signals instability. |
| **Enforce Subclause** | Technically clean -- bandwidth-saturation is an enforcement property. But the reachability problem spans Assessment (classification before execution) and Witness (bounded-time commitment), not just Enforce. A subclause under Enforce would miss the cross-cutting nature. | **Low-to-moderate.** Internal amendment to Enforce description does not change the Six Dimensions count. No public republishing required. CMO consult still recommended. |
| **Cross-cutting property** (this design) | Acknowledges that timing assumptions were implicit in D1, D2, D3. No new dimension. No subclause nesting. Three parallel amendments, each scoped to its dimension's home layer. | **Low.** Six Dimensions locked frame is unchanged. Internal governance documents (context/governance/operational_reachability_policy.md) carry the detail. A footnote or parenthetical in the public frame is sufficient -- "Assessment, Enforce, Witness each incorporate operational-reachability guarantees." |

### CMO Consultation Protocol

The Six Dimensions is a public-facing canonical frame (LinkedIn, sales decks, landing copy per `product_features.md`). Any surface change requires CMO consultation:

1. Architect delivers this design to Product Steward.
2. Product Steward routes 3012-A to CMO for brand-surface wording decision.
3. CMO approves one of:
   - Zero change to public frame (operational-reachability is an internal contract only).
   - Footnote-only: a single line at the bottom of the Six Dimensions visual asset.
   - Parenthetical enrichment: dimension descriptions gain a timing qualifier (e.g., "Enforce -- runtime intervention within bounded governance throughput").
4. CMO sign-off recorded before 3012-B, 3012-C, 3012-D begin implementation.

### Relationship to Existing Dimensions

| Dimension | Current scope | Operational-reachability amendment |
|-----------|--------------|--------------------------------------|
| **D1: Assess** | Pre-execution compliance evaluation. EVF verdict: viable / constrained / blocked. | Extend verdict metadata to include `bandwidth_class` and `reversibility_class`. Classification informs downstream admission policy. |
| **D2: Enforce** | Runtime blocking gate. Mechanical halt before irreversible actions. | New bandwidth-saturation admission policy per decision class. Three modes: REJECT_SATURATED, ALLOW_WITH_MONITOR, QUEUE_WITH_BACKPRESSURE. |
| **D3: Witness** | Author cannot be final verifier. Tetrad: Deed > Witness > Testimony > Arbiter. | Bounded-time-commit claim. Witness commits within time T per class. If T cannot be met, action queues or blocks per admission policy. |
| **D4: Own** | Consequence ownership -- every action bound to an accountable owner. | Unchanged. Operational-reachability is about time/bandwidth, not authority. Own dimension is orthogonal. |
| **D5: Explain** | Multi-mode compliance reporting. PRISM. | Unchanged. Reports will carry bandwidth-classification metadata when generated, but no structural change. |
| **D6: Sovereign** | Deployment topology under operator control. | Unchanged. Customer's topology choice affects their governance throughput capacity, but that is a deployment parameter, not a structural invariant. |

### Key distinction

> Sovereign + Own dimensions answer "who is accountable and where does it run?" Operational-reachability answers **"can governance keep up with decision velocity?"** These are orthogonal. A sovereign deployment with perfect consequence ownership still collapses if the gate is processing 1 decision per second and the AI produces 1,000.

---

## 2. Reversibility x Velocity Classification Framework

### Classification Matrix

Nine cells defined by two axes. Each cell has a default admission policy and one concrete deployment example.

```
                      VELOCITY
               Sub-second    Human-readable      Batch
               (< 1s)        (1s - 60s)         (> 60s)
     +-------------------+-------------------+-------------------+
     | ALLOW_WITH_       | ALLOW_WITH_       | ALLOW_WITH_       |
 R   | MONITOR           | MONITOR           | MONITOR           |
 E   | (enhanced rollback| (standard monitor)| (full governance) |
 V   | surface)          |                   |                   |
 E   |                   |                   |                   |
 R   | Content           | Log rotate        | Scheduled index   |
 S   | recommendation    | decision          | rebuild           |
 I   | (undo on flag)    | (rollback within  | (full review      |
 B   |                   | retention window) | available)        |
 L   +-------------------+-------------------+-------------------+
 E   | QUEUE_WITH_       | QUEUE_WITH_       | QUEUE_WITH_       |
     | BACKPRESSURE      | BACKPRESSURE      | BACKPRESSURE      |
 P   | (buffer, then     | (queued, human    | (governance       |
 A   | throttle source)  | review within     | capacity adequate)|
 R   |                   | 5 min SLA)        |                   |
 T   | Medical triage    | Loan pre-approval | Contract review   |
 I   | (auto-flag,       | (auto-prelim,     | (full human in    |
 A   | batch human       | human confirms    | loop, governance  |
 L   | review)           | within SLA)       | throughput OK)    |
 L   +-------------------+-------------------+-------------------+
 Y   | REJECT_           | REJECT_           | REJECT_           |
     | SATURATED         | SATURATED         | SATURATED         |
 I   | (block until      | (block until      | (block until      |
 R   | governance        | governance        | governance        |
 R   | capacity clear)   | capacity clear)   | capacity clear)   |
 E   |                   |                   |                   |
 V   | Military target   | Surgical robot    | Organ transplant  |
 E   | ID (no-go unless  | decision (must    | allocation (must  |
 R   | governance        | pass EVF before   | pass full EVF     |
 S   | envelope pre-     | proceeding,       | before queue)     |
 I   | authorized)       | human override    |                   |
 B   |                   | capacity limited) |                   |
 L   +-------------------+-------------------+-------------------+
 E
```

### Reversibility Classes -- Formal Definitions

| Class | Definition | Rollback property | Default policy |
|-------|-----------|-------------------|----------------|
| **REVERSIBLE** | Action can be fully undone without side effects beyond the window of the action itself. | Full rollback within bounded time. Compensating action exists. | ALLOW_WITH_MONITOR |
| **PARTIALLY_REVERSIBLE** | Action can be partially undone, or undoing has significant cost/delay, or rollback is limited to a subset of effects. | Limited rollback. Compensating action exists but has scope/ time/cost constraints. | QUEUE_WITH_BACKPRESSURE |
| **IRREVERSIBLE** | Action cannot be undone. Any attempt at rollback would produce equivalent or greater harm. | No rollback path. Compensating action does not exist or is prohibited. | REJECT_SATURATED |

### Velocity Classes -- Formal Definitions

| Class | Latency bound | Governance implication | Examples |
|-------|---------------|----------------------|----------|
| **SUB_SECOND** | Decision latency < 1s. | No human-in-the-loop per decision. Governance must be fully automated (envelope + policy). Human reviews in batch or ex post. | Content recommendation, high-frequency trading, real-time personalization. |
| **HUMAN_READABLE** | Decision latency 1s - 60s. | Human can review a single decision but cannot review a stream. Governance supports selective sampling + exception flags. | Loan pre-approval, medical triage flag, moderation queue. |
| **BATCH** | Decision latency > 60s. | Human can review per decision (subject to volume). Standard EVF pre-execution gate operates within capacity. | Scheduled job, contract generation, compliance report, batch data processing. |

### Decision Tree

A practitioner classifies any new action type using this tree:

```
1. Can this action be fully undone after execution?
   YES -> REVERSIBLE
   NO  -> go to 2

2. Can this action be partially undone, or is there a compensating action with bounded cost?
   YES -> PARTIALLY_REVERSIBLE
   NO  -> go to 3

3. Irreversible. Assess velocity:
   - <1s latency required?       -> SUB_SECOND + IRREVERSIBLE -> REJECT_SATURATED
   - 1s-60s latency acceptable?  -> HUMAN_READABLE + IRREVERSIBLE -> REJECT_SATURATED
   - >60s latency acceptable?    -> BATCH + IRREVERSIBLE -> REJECT_SATURATED
```

### Integration with Existing EVF Schema

Current EVF verdict: `{viable, constrained, blocked}`

Amended EVF verdict metadata (no change to the verdict enum itself):

```python
@dataclass
class BandwidthClass:
    """Velocity classification of a governed action."""
    velocity: Literal["SUB_SECOND", "HUMAN_READABLE", "BATCH"]
    reversibility: Literal["REVERSIBLE", "PARTIALLY_REVERSIBLE", "IRREVERSIBLE"]
    classification_source: str  # "practitioner" | "automated_inference" | "policy_default"
    classification_confidence: float  # 0.0-1.0 for automated inference

@dataclass
class EVFAdmissionVerdict:
    verdict: Literal["viable", "constrained", "blocked"]
    # Existing fields unchanged...
    bandwidth_class: BandwidthClass | None = None  # NEW: advisory metadata
```

Key constraint: `bandwidth_class` and `reversibility_class` are **advisory metadata**, not verdict states. The verdict schema (viable|constrained|blocked) is unchanged. Downstream enforcement consumes the metadata.

---

## 3. EVF Bandwidth-Saturation Admission Policy

### Policy Modes

When enforcement throughput cannot keep pace with decision velocity, the system selects a policy per decision cell, not a global fallback.

| Mode | Behavior | Logging | Default for |
|------|----------|---------|-------------|
| **ALLOW_WITH_MONITOR** | Action proceeds. Enhanced monitoring surface activated. Rollback path recorded. Arbiter performs post-hoc review. | `BandwidthOverflow.ALLOW_WITH_MONITOR` event: (action_id, bandwidth_class, monitoring_level, rollback_plan) | Reversible cells (3 cells) |
| **QUEUE_WITH_BACKPRESSURE** | Action queued. Source receives backpressure signal. Governance processes queue at capacity. Human review SLA per cell. | `BandwidthOverflow.QUEUE_WITH_BACKPRESSURE` event: (action_id, bandwidth_class, queue_depth, estimated_wait, sla_deadline) | Partially-reversible cells (3 cells) |
| **REJECT_SATURATED** | Action blocked. Source receives rejection with reason: "governance throughput exceeded for this decision class." Human override path exists but requires authority escalation. | `BandwidthOverflow.REJECT_SATURATED` event: (action_id, bandwidth_class, escalation_path) | Irreversible cells (3 cells) |

### Integration with InnerLight Enforcement

InnerLight's policy engine (`runtime/compliance/invariant/`, Kojie IP) is the enforcement point:

```
EVF returns (verdict, bandwidth_class)
           |
           v
InnerLight checks: governance_throughput_available(bandwidth_class.velocity)?
           |
     YES --+-- NO
           |
           v
    Apply EVF verdict      Select admission policy per
    (normal path)          bandwidth_class.reversibility:
                           - REVERSIBLE      -> ALLOW_WITH_MONITOR
                           - PARTIALLY_REV.  -> QUEUE_WITH_BACKPRESSURE
                           - IRREVERSIBLE    -> REJECT_SATURATED
                           |
                           v
                    Emit BandwidthOverflow event to Witness
```

### Saturation Detection

Saturation is detected per velocity class, not globally:

- **SUB_SECOND saturation**: Gate processed < 90% of decisions within 1s over a 60s rolling window.
- **HUMAN_READABLE saturation**: Human review queue depth exceeds 2x the reviewer FTE capacity per shift.
- **BATCH saturation**: Processing backlog exceeds 2x the batch window duration.

Thresholds are configurable per deployment (see child ticket 3012-E for template).

### Human Override Path

REJECT_SATURATED decisions MAY have a human override path:
- Override requires authority escalation (not the default operator).
- Override is logged as a `BandwidthOverride` event.
- Override counts against the responsible consequence owner's attestation score.
- No override path for IRREVERSIBLE + SUB_SECOND (these must have a pre-authorized envelope or they cannot execute at that velocity).

---

## 4. Witness Bounded-Time-Commit Claim

### Contract Language

The following claim is added to the Witness tetrad spec (`context/governance/witness_pattern.md`):

> **Bounded-Time-Commit Claim (WQ-UNI-3012)**
>
> For every governed action, Witness commits within a bounded time T that is specific to the action's velocity class:
>
> - **SUB_SECOND actions**: Witness commits within 100ms of the action's completion.
> - **HUMAN_READABLE actions**: Witness commits within 5s of the action's completion.
> - **BATCH actions**: Witness commits within 60s of the action's completion.
>
> If Witness cannot commit within T for a given action, the action is either queued (QUEUE_WITH_BACKPRESSURE) or blocked (REJECT_SATURATED) per the admission policy determined by the action's reversibility class. Witness does not silently drop actions.
>
> The bounded-time-commit is itself witnessed: every Witness log entry for a governed action carries `actual_witness_latency_ms` and `admission_policy_applied`. The Arbiter primitive verifies that actual latency was within the policy-required bound.

### Witness Log Schema Amendment

Current Witness log entry includes: `(event_type, action_id, timestamp, actor, verdict)`

Amended Witness log entry adds:

```python
@dataclass
class BandwidthWitnessMetadata:
    bandwidth_class: BandwidthClass
    admission_policy_applied: OptionalLiteral[
        "ALLOW_WITH_MONITOR", "QUEUE_WITH_BACKPRESSURE", "REJECT_SATURATED",
        None  # normal path (no saturation)
    ]
    actual_witness_latency_ms: int
    governance_throughput_at_event: ThroughputSnapshot  # current throughput per velocity class
```

### Tetrad Impact

| Primitive | Current assumption | Amended contract |
|-----------|-------------------|------------------|
| **Deed** | Happens, Witness observes | Happens within governance throughput constraints |
| **Witness** | Unbounded observation time | Commits within T per decision class |
| **Testimony** | Evidence substrate is produced | Evidence includes bandwidth metadata + latency claim |
| **Arbiter** | Examines testimony against claim | Verifies latency was within policy. Can rule action invalid if Witness was outside T and admission policy was misapplied. |

---

## 5. Five Child Ticket Definitions

### 3012-A: Six Dimensions Brand-Surface Update (CMO + Product Steward)

| Field | Value |
|-------|-------|
| **Signal** | structural_design |
| **Primary owner** | cmo |
| **Supporting roles** | product_steward, architect |
| **Task goal** | Determine and execute the public-facing treatment of operational-reachability within the Six Dimensions frame. Dimensions stay at six. Options: zero change, footnote, or parenthetical enrichment. |
| **Inputs** | `context/governance/governance_completeness_definition.md`, `knowledge/wiki/design/operational_reachability.md`, `knowledge/docs/innerlight_agency_context.md` (Six Dimensions table) |
| **Constraints** | Six Dimensions is locked 2026-04-20. No new dimension. Frame must remain at six. CMO must approve any public-facing wording change. Product Steward records the decision. |
| **Stop condition** | Decision recorded: which treatment (zero/footnote/parenthetical). If change required, exact wording approved by CMO and pushed to public-facing assets. |
| **Handoff to** | product_steward |

### 3012-B: Reversibility x Velocity Classification Framework (Engineering)

| Field | Value |
|-------|-------|
| **Signal** | implementation |
| **Primary owner** | engineering |
| **Supporting roles** | architect |
| **Task goal** | Implement the classification framework. Create `context/governance/operational_reachability_policy.md` as the canonical policy document. Amend EVF schema to carry `bandwidth_class` and `reversibility_class` as advisory metadata (no change to verdict enum). Implement classification decision tree. |
| **Inputs** | `knowledge/wiki/design/operational_reachability.md` (SS2), `runtime/evf/schema.py`, `runtime/evf/_evf_domain_meta.py` |
| **Constraints** | Verdict schema (viable|constrained|blocked) is unchanged. bandwidth_class and reversibility_class are advisory metadata only. Classification source must be recorded (practitioner, automated, policy_default). No runtime behavioral change -- classification is additive. |
| **Stop condition** | `operational_reachability_policy.md` created. EVF returns bandwidth metadata. Classification decision tree documented and testable. |
| **Handoff to** | qa_tester |

### 3012-C: InnerLight Bandwidth-Saturation Admission Policy (Engineering)

| Field | Value |
|-------|-------|
| **Signal** | implementation |
| **Primary owner** | engineering |
| **Supporting roles** | architect |
| **Task goal** | Implement the three-mode admission policy (ALLOW_WITH_MONITOR, QUEUE_WITH_BACKPRESSURE, REJECT_SATURATED) in the InnerLight enforcement layer. Add saturation detection per velocity class. Emit `BandwidthOverflow` events to Witness. |
| **Inputs** | `knowledge/wiki/design/operational_reachability.md` (SS3), `runtime/compliance/invariant/`, `runtime/state/immutable_event_log.py` (Witness event log) |
| **Constraints** | Policy is per decision cell (reversibility x velocity), not global. Saturation thresholds configurable per deployment (defaults specified in design). Human override path for REJECT_SATURATED requires authority escalation. Override must be logged. No changes to EVF (Niti Logic IP boundary). Enforcement lives in InnerLight (Kojie IP). |
| **Stop condition** | Three admission modes implemented. Saturation detection operational. `BandwidthOverflow` events emitted and verifiable. |
| **Handoff to** | qa_tester |

### 3012-D: Witness Tetrad Bounded-Time-Commit Claim (Engineering)

| Field | Value |
|-------|-------|
| **Signal** | implementation |
| **Primary owner** | engineering |
| **Supporting roles** | architect |
| **Task goal** | Amend `context/governance/witness_pattern.md` with the bounded-time-commit claim. Amend Witness log schema to carry bandwidth metadata (bandwidth_class, admission_policy_applied, actual_witness_latency_ms). Ensure Arbiter primitive can verify latency claims. |
| **Inputs** | `knowledge/wiki/design/operational_reachability.md` (SS4), `context/governance/witness_pattern.md`, `context/governance/witness_discipline.md`, `runtime/state/immutable_event_log.py` |
| **Constraints** | Witness tetrad is an architectural spec (context/governance/, read-only). The bounded-time-commit claim is additive -- it does not change any existing invariant. Latency bounds per velocity class are configurable. Testimony schema carries the latency claim for Arbiter verification. |
| **Stop condition** | `witness_pattern.md` amended with bounded-time-commit claim. Witness log schema carries bandwidth metadata. Arbiter verification of latency claims is specified. |
| **Handoff to** | qa_tester |

### 3012-E: Per-Customer Admission Policy Template (Product Steward)

| Field | Value |
|-------|-------|
| **Signal** | resolution |
| **Primary owner** | product_steward |
| **Supporting roles** | cmo, engineering (consulted) |
| **Task goal** | Create a customer-facing template for deployment admission policies. Template captures: which decision classes the deployment supports, reversibility classification for each action type, saturation thresholds, human override authority levels, and SLA commitments per velocity class. |
| **Inputs** | `knowledge/wiki/design/operational_reachability.md`, `context/governance/operational_reachability_policy.md` (produced by 3012-B) |
| **Constraints** | Template is a governance contract artifact, not code. Lives in `context/governance/`. Deployment fills it in during onboarding. Template is the source of truth for InnerLight's admission policy configuration. |
| **Stop condition** | Template reviewed by engineering for feasibility, approved by product_steward. |
| **Handoff to** | product_steward (self-close) |

### Child Ticket Dependency Graph

```
3012-A (CMO: brand decision)
     |
     |--- independent, no code dependency
     |
3012-B (engineering: classification framework) --- prerequisite for ---> 3012-C (engineering: admission policy)
     |
     |--- 3012-D (engineering: Witness claim) -- independent parallel
     |
3012-E (product_steward: customer template) -- depends on 3012-B output
```

3012-B and 3012-D can be implemented in parallel (classification framework and Witness claim are independent). 3012-C depends on 3012-B (needs bandwidth_class from EVF). 3012-E depends on 3012-B output for the policy document. 3012-A is a parallel brand track.

---

## 6. Authority Order Protection

### IP Boundaries

| Layer | Owner | Scope in this design |
|-------|-------|----------------------|
| **EVF** (Assessment) | Niti Logic | bandwidth_class and reversibility_class are advisory metadata fields added to the EVF response schema. The verdict enum (viable|constrained|blocked) is untouched. Engineering coordinates with Niti Logic on schema amendment. |
| **InnerLight** (Enforce) | Kojie | Admission policy modes (REJECT_SATURATED, ALLOW_WITH_MONITOR, QUEUE_WITH_BACKPRESSURE) are InnerLight enforcement logic. Saturation detection is InnerLight. No EVF changes required. |
| **Witness Core** | Kojie | Bounded-time-commit claim and bandwidth metadata fields on Witness log. Schema amendment to immutable_event_log. |
| **PRISM** (Explain) | Niti Logic | No changes in this design. PRISM reports will render bandwidth metadata when already present, but no new schema or rendering requirement. |

### Context/Governance Read-Only Rule

`context/governance/` is read-only per project rules. However, this design adds:
- New document: `context/governance/operational_reachability_policy.md` (canonical policy document)
- Amendment: `context/governance/witness_pattern.md` (bounded-time-commit claim)

Per the governance completeness definition, `context/governance/` governance artifacts can be created or amended by architectural review. The read-only rule prevents ungoverned mutation, not structured amendment through the lifecycle. Each amendment goes through Architect > Engineering > QA > Truth Keeper.

---

## 7. Structural Summary

| Question | Answer |
|----------|--------|
| Is operational-reachability a new dimension? | **No.** Six Dimensions frame stays at six. The property is cross-cutting across D1, D2, D3. |
| Where does the policy live? | `context/governance/operational_reachability_policy.md` (new canonical document). |
| What changes in EVF? | Advisory metadata fields (`bandwidth_class`, `reversibility_class`) added to verdict response. No change to verdict enum. |
| What changes in InnerLight? | Three admission policy modes. Saturation detection per velocity class. `BandwidthOverflow` event emission. |
| What changes in Witness? | Bounded-time-commit claim. Bandwidth metadata on log entries. Arbiter verifies latency. |
| What changes in Six Dimensions public frame? | CMO decision (zero / footnote / parenthetical). This design does not prescribe which. |
| What does not change? | D4 (Own), D5 (Explain), D6 (Sovereign). EVF verdict enum. Witness tetrad primitives (Deed > Witness > Testimony > Arbiter). |
| What is the ordering dependency? | 3012-A (brand) independent. 3012-B and 3012-D in parallel. 3012-C depends on 3012-B. 3012-E depends on 3012-B output. |
