# WQ-UNI-062 — Supervisory System Layer: Architectural Design

**Status:** Architectural Design Record  
**Date:** 2026-04-14  
**Primary Owner:** Architect  
**Signal:** system_integrity

---

## Purpose

Formalize human oversight and intervention mechanisms as a first-class system component. The Supervisory System Layer implements a dual-system architecture where every governed AI operation has an associated human supervisor with explicit authority to intervene, override, or halt execution.

---

## Design Principles

1. **Explicit Authority:** Human oversight is not implicit — supervisors are explicitly assigned with documented authority boundaries.
2. **Intervention Mechanisms:** Multiple intervention levels exist (advisory, blocking, emergency) with clear escalation paths.
3. **Audit Trail:** All supervisory actions are immutably logged with temporal validity.
4. **Deterministic Handoffs:** Human-in-the-loop handoffs follow deterministic state machines.
5. **Failure on Missing:** Missing supervisor assignment results in failure state for critical operations.

---

## Section 1 — Supervisor Schema

### 1.1 SupervisorRole Enum (Closed Taxonomy)

```python
class SupervisorRole(str, Enum):
    ADVISORY = "advisory"           # Reviews post-execution, cannot block
    OVERSIGHT = "oversight"         # Pre-execution review required
    CONTROL = "control"             # Can halt/override execution
    EMERGENCY = "emergency"         # Full kill-switch authority
```

### 1.2 SupervisorAssignment Dataclass

```python
@dataclass(frozen=True)
class SupervisorAssignment:
    """Explicit assignment of a human supervisor to an AI system or operation."""
    assignment_id: str
    system_id: str                  # AI system being supervised
    supervisor_id: str              # Human supervisor identifier
    role: SupervisorRole            # Authority level
    scope: str                      # "global", "system:{id}", "operation:{type}"
    assigned_at: str                # ISO8601 UTC
    assigned_by: str                # Authority that made assignment
    valid_from: str                 # Temporal validity start
    valid_until: Optional[str]      # Temporal validity end (None = indefinite)
    intervention_count: int = 0     # Track intervention frequency
    last_intervention_at: Optional[str] = None
```

### 1.3 InterventionRecord Dataclass

```python
@dataclass(frozen=True)
class InterventionRecord:
    """Immutable record of a supervisory intervention."""
    intervention_id: str
    assignment_id: str              # References SupervisorAssignment
    system_id: str
    supervisor_id: str
    intervention_type: str          # "override", "halt", "modification", "advisory"
    reason: str
    timestamp: str                  # ISO8601 UTC
    prior_state_hash: str           # SHA256 of state before intervention
    post_state_hash: Optional[str]  # SHA256 of state after (if applicable)
    outcome: str                    # "executed", "blocked", "modified"
```

---

## Section 2 — Intervention Mechanisms

### 2.1 Intervention Levels

| Level | Authority | Use Case | Example |
|-------|-----------|----------|---------|
| Advisory | Post-execution review only | Low-risk operations | Bias monitoring feedback |
| Oversight | Pre-execution approval required | Medium-risk operations | Data classification changes |
| Control | Can halt/modify execution | High-risk operations | Model deployment approval |
| Emergency | Full kill-switch authority | Critical incidents | Safety-critical system halt |

### 2.2 Intervention Workflow State Machine

```
PENDING_SUPERVISOR_ASSIGNMENT
    ↓ (assign_supervisor)
ACTIVE_SUPERVISION
    ↓ (intervention_triggered)
INTERVENTION_UNDERWAY
    ↓ (intervention_resolved)
RESUMED_EXECUTION
    ↓ OR (emergency_halt)
HALTED
```

### 2.3 Human-in-the-Loop Handoff Packet

```python
@dataclass
class SupervisoryHandoffPacket:
    """Handoff packet for human-in-the-loop supervisory transitions."""
    packet_id: str
    system_id: str
    current_state: Dict[str, Any]
    pending_operation: str
    supervisor_id: str
    intervention_deadline: str       # ISO8601 UTC
    auto_action_on_timeout: str      # "proceed", "halt", "escalate"
    created_at: str
    created_by: str
```

---

## Section 3 — Audit Trail Requirements

### 3.1 Immutable Event Log

All supervisory events are written to an append-only JSONL log:
- `supervisor_assigned`
- `supervisor_revoked`
- `intervention_triggered`
- `intervention_resolved`
- `emergency_halt`
- `execution_resumed`

### 3.2 Temporal Validity

Every supervisory action includes:
- `valid_from`: When the action becomes effective
- `valid_until`: When the action expires (if applicable)
- `temporal_context`: Timezone-aware timestamp for audit

### 3.3 State Hash Verification

For interventions that modify state:
- `prior_state_hash`: SHA256 of system state before intervention
- `post_state_hash`: SHA256 of system state after intervention
- Enables deterministic replay and tamper detection

---

## Section 4 — Integration with Existing Governance

### 4.1 Kill Switch Integration

The Supervisory System Layer integrates with `runtime/governance/kill_switch.py`:
- `EMERGENCY` role supervisors can activate kill switches
- Kill switch events are recorded in `InterventionRecord`
- Scope model aligned: "global", "workflow:{id}", "org:{id}"

### 4.2 Override Service Integration

Integrates with `runtime/governance/override_service.py`:
- `CONTROL` and `EMERGENCY` roles can issue overrides
- Override requests reference `assignment_id`
- Decision quality monitored by `HumanDecisionQualityMonitor`

### 4.3 AI System Classification Integration

Integrates with `runtime/governance/ai_system_classification_engine.py`:
- `CRITICAL_AI` systems require `OVERSIGHT` or higher supervision
- `FULLY_AUTONOMOUS_AI` systems require `CONTROL` or higher supervision
- Classification drives supervisor assignment requirements

---

## Section 5 — Files to Implement

### Schema Layer
- `runtime/governance/supervisory_schema.py`
  - `SupervisorRole` enum (4 roles)
  - `SupervisorAssignment` dataclass
  - `InterventionRecord` dataclass
  - `SupervisoryHandoffPacket` dataclass
  - `SUPERVISOR_ROLES` frozenset

### Store Layer
- `runtime/governance/supervisory_store.py`
  - `SupervisorAssignmentStore` (append-only, indexed by system_id, supervisor_id)
  - `InterventionRecordStore` (append-only, indexed by system_id, intervention_type)
  - `SupervisoryEventLogStore` (append-only event log)

### Engine Layer
- `runtime/governance/supervisory_engine.py`
  - `SupervisorySystemEngine`
    - `assign_supervisor()` — assign supervisor to system
    - `revoke_supervisor()` — remove supervisor assignment
    - `get_applicable_supervisor()` — find supervisor for operation
    - `trigger_intervention()` — initiate human-in-the-loop
    - `resolve_intervention()` — complete intervention cycle
    - `emergency_halt()` — immediate system halt
    - `generate_supervisory_report()` — audit snapshot

### Test Layer
- `runtime/governance/test_wq_uni_062_supervisory_system.py`
  - Schema tests (enums, dataclasses)
  - Store tests (append, query, indexing)
  - Engine tests (assignment, intervention, halt)
  - Integration tests (full supervisory workflow)

### Causal Trace Integration
- `runtime/diagnostics/causal_trace.py`
  - Add `SUPERVISORY_ASSIGNMENT = "supervisory_assignment"`
  - Add `SUPERVISORY_INTERVENTION = "supervisory_intervention"`

---

## Section 6 — Success Criteria Validation

| Criterion | Validation Method |
|-----------|-------------------|
| Outputs deterministic | SupervisoryHandoffPacket hash verification |
| Behavior observable | All events in causal trace + event log |
| No implicit states | Explicit assignment required before operation |

---

## Section 7 — Authority Alignment

**Upstream Dependencies:**
- WQ-UNI-048 (AI System Classification) — drives supervisor assignment requirements
- WQ-300 (Kill Switch) — emergency intervention mechanism
- WQ-237 (Override Service) — intervention execution path
- WQ-315 (Human Decision Quality) — supervisor reliability monitoring

**Downstream Consumers:**
- Runtime execution gates — check supervisor assignment before execution
- Audit/compliance systems — consume supervisory event log
- Incident response — emergency halt triggers

---

## Handoff To: Engineering

**Task Goal:** Implement supervisory system layer per this design record.

**Constraints:**
- Closed taxonomy for `SupervisorRole` (4 roles only)
- Append-only stores with thread-safe operations
- Deterministic replay via state hashes
- Causal trace integration required
- 30+ tests covering schema, stores, engine, integration

**Stop Condition:**
- All files implemented
- Tests passing (100%)
- Causal trace events registered
- Pattern consistency with WQ-UNI-045/049/048
