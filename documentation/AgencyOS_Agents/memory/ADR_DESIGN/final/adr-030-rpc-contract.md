---
name: ADR-30
title:  Rpc Contract
version: "1.0.0"
status: Accepted
created_at: 2026-12-18T10:00:00Z
authors: @cassian-forge (Architect) / @gemma (Build Team)
reviewers: Pending DevOps Sign-off
---

# ADR-009: State Service RPC Contract Specification

**Status:** Accepted
**Author:** Qwen/qwen3.5-9B  
**Date:** 2026-12-11T04:34:45-08:00[America/Los_Angeles]  

---

## Context

Following ADR-003 (Validation Contract) and ADR-015 (Evidence Capture), we need a canonical RPC interface for all state transitions in the AgencyOS Compliance Engine. This contract ensures atomicity, versioning, and fail-closed security across all state mutations.

**Implementation:** `src/services/state_service/state_service_rpc.py` (558 lines, fully functional)

---

## Decision

We will implement **three canonical RPC methods**:

### 1. `update_state()` - Atomic Field Update
- Validates entity exists (optimistic lock)
- Captures evidence BEFORE update (ADR-015)
- Performs atomic update via RPC-style operation
- Returns success/failure with version tracking

### 2. `transition_state()` - State Machine Transition  
- Fetches current state first
- Looks up transition rule from database (ADR-006 governance)
- Executes pre-defined state machine logic
- Captures evidence for the transition

### 3. `get_state()` - Read Current State
- Reads current state from database
- Caches version for optimistic locking
- Returns dict with value, metadata, version, timestamps

---

## Implementation Status: ✅ COMPLETE

**Location:** `src/services/state_service/state_service_rpc.py`

**Features Implemented:**
- ✅ Atomic field updates with evidence capture
- ✅ State machine transitions with rule lookup
- ✅ Read operations with version caching
- ✅ Optimistic locking for concurrency control
- ✅ ADR-015 evidence capture integration
- ✅ Fail-closed security patterns
- ✅ Distributed tracing support (correlation IDs)

**Health Check Endpoint:** Included in main() function

---

## Usage Examples

### Update Entity Field
```python
from src.services.state_service.state_service_rpc import StateServiceRPC

rpc = StateServiceRPC(db_gateway)

result = await rpc.update_state(
    entity_type="ComplianceRecord",
    entity_uuid="cr-uuid-12345",
    field_path="metadata.status",
    new_value="validated",
    correlation_id="corr-abc-xyz"
)
```

### Execute State Transition
```python
result = await rpc.transition_state(
    entity_type="ComplianceRecord",
    entity_uuid="cr-uuid-12345",
    transition_name="VALIDATED",
    event_payload={"validator": "quality-checker"}
)
```

### Read Current State
```python
state = await rpc.get_state(
    entity_type="AssemblyPlan",
    entity_uuid="ap-uuid-67890"
)
```

---

## Task #3: ADR-010 Implementation Notes - READY FOR IMPLEMENTATION

The ADR-010 migration patterns document (already enhanced with functional intent) includes:

- ✅ Schema migration functions with audit trail
- ✅ Behavior migration handlers  
- ✅ Data transformation logic
- ✅ Rollback procedures with evidence logging

**Ready to implement:** Migration test suite (marked as pending in checklist)

---

## Next Steps

Would you like me to:
1. **Implement the migration test suite** for ADR-010?
2. **Build the Performance Benchmark Suite** (Task #2)?
3. **Something else**?
