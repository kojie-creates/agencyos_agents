# WQ-UNI-188 — Shadow-Mode Graduation Workflow

**Status**: Designed  
**Ticket**: WQ-UNI-188  
**Created**: 2026-04-16  
**Source**: Gap-review audit 2026-04-15, capability narrative item 14

---

## 1. Problem Statement

`runtime/compliance/invariant/shadow_mode.py` (WQ-UNI-167) is a **global singleton primitive** — the entire OBEXGATE operates in either SHADOW or ENFORCE mode via the `OBEXGATE_MODE` env var. The gap:

| Aspect | Current State | Gap |
|--------|--------------|-----|
| Mode scope | Global — one env var for entire system | No per-control granularity |
| Registry integration | `UCLCriticalityEntry` has no `enforcement_mode` field | Cannot express "this control is shadow" |
| Shadow records | `ShadowDecisionRecord` stored in-memory | Not written to ImmutableEventLog; fails WQ-UNI-185 audit-completeness |
| Telemetry | In-memory counts | No would-block vs would-allow distinction |
| Graduation | None | No lifecycle states, no criteria, no max duration |
| Transition audit | Not logged | No ImmutableEventLog trail for shadow→enforced |

---

## 2. Design Decisions

### 2.1 Lifecycle States

```
shadow → candidate → enforced
  ↓         ↓
 retired   (forced decision after max duration)
```

- **shadow**: Control evaluates fully; dispatch always proceeds; decisions logged as shadow records. Never blocks.
- **candidate**: Ready for graduation. Shadow evaluation shows acceptable false-positive rate. Waiting for Product Steward sign-off.
- **enforced**: Full enforcement — blocks on violations exactly as today's ENFORCE mode does.
- **retired**: Control was in shadow but Product Steward decided not to graduate it; removed from active governance.

**Constraint**: T1 controls (never-exceptionable) cannot enter the candidate state. T1 shadow → enforced or T1 shadow → retired. T1 must always be enforced in production.

### 2.2 Per-Control Mode Storage

A new **`ShadowControlRegistry`** (separate from `UCLCriticalityEntry`) holds per-control shadow state:

```python
# runtime/compliance/invariant/shadow_control_registry.py

@dataclass(frozen=True)
class ShadowControlEntry:
    control_id: str
    mode: EnforcementMode          # SHADOW | ENFORCED
    shadow_started_at: str        # ISO8601 — when control entered shadow
    last_evaluated_at: str        # ISO8601 — last shadow evaluation
    would_block_count: int        # shadow records where would_have_been != ALLOWED
    would_allow_count: int        # shadow records where would_have_been == ALLOWED
    graduation_deadline: str      # ISO8601 — shadow_started_at + max_shadow_duration

class EnforcementMode(str, Enum):
    SHADOW = "shadow"
    ENFORCED = "enforced"
```

**Why not extend `UCLCriticalityEntry`?** The UCL registry is a governed artifact. Adding an operational field (`enforcement_mode`) couples governance metadata to runtime operational state. A separate registry is non-breaking and preserves the separation of concerns.

### 2.3 Shadow Telemetry → ImmutableEventLog

Shadow decisions must satisfy WQ-UNI-185 (audit-completeness invariant). The in-memory `ShadowDecisionStore` is deprecated. Instead, every shadow evaluation emits a `shadow_decision_recorded` event to the `ImmutableEventLog`:

```python
EventType.shadow_decision_recorded = "shadow_decision_recorded"

# payload:
{
    "record_id": str,              # uuid4
    "violation_id": str,
    "control_id": str,
    "would_have_been": str,        # EnforcementState value
    "tier": str,                   # ViolationTier value
    "resolution_type": str,
    "unblocking_conditions": list,
    "observed_at": str,            # ISO8601
    "temporal_context": str,
}
```

**Telemetry aggregation** for Product Steward review uses `ImmutableEventLog.get_events(event_type="shadow_decision_recorded", ...)` filtered by `control_id`.

### 2.4 Graduation Criteria

A control in `shadow` mode is eligible to graduate to `candidate` when **both**:

1. **Time minimum**: At least `OBEXGATE_MIN_SHADOW_DAYS` days in shadow (default: 7)
2. **False-positive rate**: `would_allow_count / (would_block_count + would_allow_count) >= OBEXGATE_MIN_ALLOW_RATE` (default: 0.80)

**Forcing a decision**: If `shadow_started_at + OBEXGATE_MAX_SHADOW_DURATION_DAYS` (default: 30) is reached with no graduation:
- System escalates a `shadow_duration_warning` event to ImmutableEventLog
- Product Steward must make a `graduate` or `retire` decision
- If no decision within `OBEXGATE_FORCED_DECISION_DAYS` (default: 7), auto-retire

### 2.5 Transition Audit Trail

Every mode transition emits a `shadow_mode_transition` event to `ImmutableEventLog`:

```python
EventType.shadow_mode_transition = "shadow_mode_transition"

# payload:
{
    "transition_id": str,          # uuid4
    "control_id": str,
    "from_mode": str,              # EnforcementMode value
    "to_mode": str,
    "trigger": str,                # "graduated" | "retired" | "forced" | "initialized"
    "graduated_by": str | None,    # role that approved (for graduated transitions)
    "reason": str,
    "telemetry_snapshot": {
        "would_block_count": int,
        "would_allow_count": int,
        "days_in_shadow": float,
    },
    "transitioned_at": str,        # ISO8601
}
```

### 2.6 Relationship to Global `OBEXGATE_MODE` Env Var

The env var becomes a **master override**, not the per-control driver:

- `OBEXGATE_MODE=shadow` → all controls behave as if in shadow (legacy calibration mode)
- `OBEXGATE_MODE=enforce` → per-control `ShadowControlRegistry` drives behavior (default)
- New controls added to `ShadowControlRegistry` default to `SHADOW` mode

### 2.7 Module Structure

```
runtime/compliance/invariant/
  ├── shadow_graduation.py          # NEW: workflow logic, EnforcementMode, transitions
  ├── shadow_control_registry.py    # NEW: per-control registry
  ├── shadow_mode.py                # MODIFIED: delegate to shadow_graduation, emit events
  ├── enforcement_gate.py           # MODIFIED: check ShadowControlRegistry before evaluating
  └── tests/
      ├── test_shadow_graduation.py # NEW
      ├── test_shadow_control_registry.py  # NEW
      └── test_shadow_mode.py       # MODIFIED: integration with new registry
```

---

## 3. API Surface

### 3.1 ShadowControlRegistry

```python
class ShadowControlRegistry:
    """Per-control enforcement mode registry."""

    def get_mode(self, control_id: str) -> EnforcementMode:
        """Return ENFORCED if control_id not in registry (default)."""

    def set_mode(self, control_id: str, mode: EnforcementMode, transitioned_by: str) -> None:
        """Set control to shadow or enforced. Emits shadow_mode_transition event."""

    def get_entry(self, control_id: str) -> ShadowControlEntry | None:

    def get_all_shadow_controls(self) -> tuple[ShadowControlEntry, ...]:

    def record_shadow_evaluation(
        self,
        control_id: str,
        would_have_been: EnforcementState,
    ) -> None:
        """Increment counters and emit shadow_decision_recorded event."""

    def get_telemetry(self, control_id: str) -> ShadowTelemetry:
        """Aggregate telemetry for a control."""

    def check_graduation_eligibility(self, control_id: str) -> GraduationEligibility:
        """Returns eligible/ineligible with reason."""
```

### 3.2 GraduatedControls (read-only view for Product Steward)

```python
class GraduatedControls:
    """Tracks controls in candidate/enforced/retired states."""

    def transition_to_candidate(self, control_id: str, reason: str) -> None: ...
    def graduate(self, control_id: str, approved_by: str, reason: str) -> None: ...
    def retire(self, control_id: str, approved_by: str, reason: str) -> None: ...
    def force_retire(self, control_id: str, reason: str) -> None: ...  # max duration reached
```

### 3.3 EnforcementGate Integration

Before evaluating, the gate checks:
```python
mode = shadow_registry.get_mode(control_id)
if mode == EnforcementMode.SHADOW:
    # evaluate fully, record to ImmutableEventLog, never block
    decision = gate.evaluate(...)
    shadow_registry.record_shadow_evaluation(control_id, decision.would_have_been)
    return decision  # but caller proceeds with dispatch regardless
else:
    # normal enforcement
    return gate.evaluate(...)
```

---

## 4. Constraints

1. **Existing enforced controls do not regress to shadow** without explicit Product Steward ratification.
2. **Shadow telemetry is subject to audit-completeness** (WQ-UNI-185) — must use ImmutableEventLog, not in-memory store.
3. **No indefinite shadow** — `OBEXGATE_MAX_SHADOW_DURATION_DAYS` forces a decision.
4. **T1 controls** (never-exceptionable) can be shadow but cannot graduate — shadow → enforced or shadow → retired only.
5. **Graduation requires explicit Product Steward sign-off** — transition logged to ImmutableEventLog.

---

## 5. Engineering Handoff

**Deliverables**:
1. `runtime/compliance/invariant/shadow_graduation.py` — `EnforcementMode` enum, `GraduationEligibility`, `ShadowGraduationWorkflow`
2. `runtime/compliance/invariant/shadow_control_registry.py` — `ShadowControlEntry`, `ShadowControlRegistry`
3. `runtime/compliance/invariant/shadow_mode.py` — refactor to delegate to new modules, emit ImmutableEventLog events
4. `runtime/compliance/invariant/enforcement_gate.py` — integrate `ShadowControlRegistry.get_mode()` check before evaluate
5. Tests for all new modules
6. No regression in existing enforcement behavior
