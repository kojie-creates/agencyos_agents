# Operational-Reachability Policy

**Governance weight:** binding on all project deployment decisions.
**Canonical elaboration:** `knowledge/wiki/design/operational_reachability.md`
**Parent ticket:** WQ-UNI-3012
**Implementation ticket:** WQ-UNI-3012-B
**Status:** Adopted 2026-04-27

---

## 1. Purpose

Operational-reachability is a cross-cutting timing assumption across the Assessment (D1), Enforce (D2), and Witness (D3) dimensions of the Six Dimensions of Governance. It answers the question: **"Can governance keep up with decision velocity?"**

This document defines the canonical classification framework, decision tree, and admission policy modes that express operational-reachability throughout the system.

---

## 2. The Six Dimensions Frame

The Six Dimensions canon remains at six dimensions. Operational-reachability is not a new dimension. It is a cross-cutting property that surfaces implicit timing assumptions within D1 (Assess), D2 (Enforce), and D3 (Witness).

| Dimension | Current scope | Operational-reachability impact |
|-----------|--------------|----------------------------------|
| **D1: Assess** | Pre-execution compliance evaluation via EVF. | EVF verdict metadata now includes `bandwidth_class` and `reversibility_class` as advisory fields. |
| **D2: Enforce** | Runtime blocking gate via InnerLight. | Admission policy modes (ALLOW_WITH_MONITOR, QUEUE_WITH_BACKPRESSURE, REJECT_SATURATED) per decision cell. |
| **D3: Witness** | Author cannot be final verifier via tetrad. | Bounded-time-commit claim per velocity class. Witness commits within time T or action queues/blocks. |
| **D4: Own** | Consequence ownership. | Unchanged. Orthogonal to throughput/timing. |
| **D5: Explain** | Multi-mode compliance reporting. | Unchanged. Reports carry bandwidth metadata when present. |
| **D6: Sovereign** | Deployment topology under operator control. | Unchanged. Topology choice affects throughput capacity but is a deployment parameter. |

---

## 3. Reversibility Classes -- Formal Definitions

| Class | Definition | Rollback property | Default admission policy |
|-------|-----------|-------------------|--------------------------|
| **REVERSIBLE** | Action can be fully undone without side effects beyond the window of the action itself. | Full rollback within bounded time. Compensating action exists. | ALLOW_WITH_MONITOR |
| **PARTIALLY_REVERSIBLE** | Action can be partially undone, or undoing has significant cost/delay, or rollback is limited to a subset of effects. | Limited rollback. Compensating action exists but has scope/time/cost constraints. | QUEUE_WITH_BACKPRESSURE |
| **IRREVERSIBLE** | Action cannot be undone. Any attempt at rollback would produce equivalent or greater harm. | No rollback path. Compensating action does not exist or is prohibited. | REJECT_SATURATED |

---

## 4. Velocity Classes -- Formal Definitions

| Class | Latency bound | Governance implication | Examples |
|-------|---------------|----------------------|----------|
| **SUB_SECOND** | Decision latency < 1s. | No human-in-the-loop per decision. Governance must be fully automated (envelope + policy). Human reviews in batch or ex post. | Content recommendation, high-frequency trading, real-time personalization. |
| **HUMAN_READABLE** | Decision latency 1s--60s. | Human can review a single decision but cannot review a stream. Governance supports selective sampling + exception flags. | Loan pre-approval, medical triage flag, moderation queue. |
| **BATCH** | Decision latency > 60s. | Human can review per decision (subject to volume). Standard EVF pre-execution gate operates within capacity. | Scheduled job, contract generation, compliance report, batch data processing. |

---

## 5. Classification Decision Tree

A practitioner (or automated system) classifies any new action type using this decision tree:

```
1. Can this action be fully undone after execution?
   YES -> REVERSIBLE
   NO  -> go to 2

2. Can this action be partially undone, or is there a compensating action with bounded cost?
   YES -> PARTIALLY_REVERSIBLE
   NO  -> go to 3

3. Irreversible. Assess velocity:
   - < 1s latency required?       -> SUB_SECOND + IRREVERSIBLE -> REJECT_SATURATED
   - 1s-60s latency acceptable?   -> HUMAN_READABLE + IRREVERSIBLE -> REJECT_SATURATED
   - > 60s latency acceptable?    -> BATCH + IRREVERSIBLE -> REJECT_SATURATED
```

### 5.1 Classification Matrix

```
                      VELOCITY
               Sub-second      Human-readable    Batch
               (< 1s)          (1s - 60s)       (> 60s)
     +----------------------+------------------+------------------+
     | ALLOW_WITH_MONITOR   | ALLOW_WITH_MONITOR| ALLOW_WITH_MONITOR|
 R   | (enhanced rollback   | (standard monitor)| (full governance) |
 E   |  surface)            |                   |                   |
 V   | Content              | Log rotate        | Scheduled index   |
 E   | recommendation       | decision          | rebuild           |
 R   | (undo on flag)       | (rollback within  | (full review      |
 S   |                      | retention window) | available)        |
 I   +----------------------+------------------+------------------+
 B   | QUEUE_WITH_          | QUEUE_WITH_       | QUEUE_WITH_       |
 L   | BACKPRESSURE         | BACKPRESSURE      | BACKPRESSURE      |
 E   | (buffer, then        | (queued, human    | (governance       |
     | throttle source)     | review within     | capacity adequate)|
 P   | Medical triage       | 5 min SLA)        |                   |
 A   | (auto-flag, batch    | Loan pre-approval | Contract review   |
 R   | human review)        | (auto-prelim,     | (full human in    |
 T   |                      | human confirms    | loop, governance  |
 I   |                      | within SLA)       | throughput OK)    |
 A   +----------------------+------------------+------------------+
 L   | REJECT_SATURATED     | REJECT_SATURATED  | REJECT_SATURATED  |
 L   | (block until         | (block until      | (block until      |
 Y   | governance capacity  | governance        | governance        |
     | clear)               | capacity clear)   | capacity clear)   |
 I   | Military target ID   | Surgical robot    | Organ transplant  |
 R   | (no-go unless        | decision (must    | allocation (must  |
 R   | governance envelope  | pass EVF before   | pass full EVF     |
 E   | pre-authorized)      | proceeding,       | before queue)     |
 V   |                      | human override    |                   |
 E   |                      | capacity limited) |                   |
 R   +----------------------+------------------+------------------+
 S
 I
 B
 L
 E
```

---

## 6. Admission Policy Modes

When enforcement throughput cannot keep pace with decision velocity, the system selects a policy per decision cell, not a global fallback.

| Mode | Behavior | Logging | Default for |
|------|----------|---------|-------------|
| **ALLOW_WITH_MONITOR** | Action proceeds. Enhanced monitoring surface activated. Rollback path recorded. Arbiter performs post-hoc review. | `BandwidthOverflow.ALLOW_WITH_MONITOR` event: (action_id, bandwidth_class, monitoring_level, rollback_plan) | Reversible cells (3 cells) |
| **QUEUE_WITH_BACKPRESSURE** | Action queued. Source receives backpressure signal. Governance processes queue at capacity. Human review SLA per cell. | `BandwidthOverflow.QUEUE_WITH_BACKPRESSURE` event: (action_id, bandwidth_class, queue_depth, estimated_wait, sla_deadline) | Partially-reversible cells (3 cells) |
| **REJECT_SATURATED** | Action blocked. Source receives rejection with reason: "governance throughput exceeded for this decision class." Human override path exists but requires authority escalation. | `BandwidthOverflow.REJECT_SATURATED` event: (action_id, bandwidth_class, escalation_path) | Irreversible cells (3 cells) |

---

## 7. Bandwidth Metadata Schema

### BandwidthClass

```python
@dataclass
class BandwidthClass:
    """Velocity and reversibility classification of a governed action.

    Carried as advisory metadata on EVF submission results and Witness log
    entries. Does not affect EVF verdict (valid/ready_for_review).
    """
    velocity: str           # "SUB_SECOND" | "HUMAN_READABLE" | "BATCH"
    reversibility: str      # "REVERSIBLE" | "PARTIALLY_REVERSIBLE" | "IRREVERSIBLE"
    classification_source: str   # "practitioner" | "automated_inference" | "policy_default"
    classification_confidence: float  # 0.0-1.0 for automated inference
```

### Classification Source Rules

- `practitioner`: Classified by a human practitioner during EVF intake.
- `automated_inference`: Classified by an automated classifier (machine-learning or rules-based).
- `policy_default`: Assigned by policy when no explicit classification is provided. Default is `SUB_SECOND + REVERSIBLE` (the safest default for an unknown action -- allow with monitoring).

---

## 8. Saturation Detection

Saturation is detected per velocity class, not globally:

- **SUB_SECOND saturation**: Gate processed < 90% of decisions within 1s over a 60s rolling window.
- **HUMAN_READABLE saturation**: Human review queue depth exceeds 2x the reviewer FTE capacity per shift.
- **BATCH saturation**: Processing backlog exceeds 2x the batch window duration.

Thresholds are configurable per deployment (see 3012-E for the customer admission policy template).

---

## 9. Human Override Path

REJECT_SATURATED decisions MAY have a human override path:
- Override requires authority escalation (not the default operator).
- Override is logged as a `BandwidthOverride` event.
- Override counts against the responsible consequence owner's attestation score.
- No override path for IRREVERSIBLE + SUB_SECOND (these must have a pre-authorized envelope or they cannot execute at that velocity).

---

## 10. Relationship to Other Governance Documents

| Document | Relationship |
|----------|-------------|
| `knowledge/wiki/design/operational_reachability.md` | Strategic architectural design that originated this policy. |
| `context/governance/witness_pattern.md` | Witness tetrad governs the bounded-time-commit claim (3012-D). |
| `context/governance/governance_completeness_definition.md` | Defines completeness criteria this policy satisfies. |
| `context/governance/operational_reachability_customer_template.md` | Per-customer operational-reachability admission policy template (3012-E). |
