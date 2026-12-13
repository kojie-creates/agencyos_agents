# WQ-UNI Lifecycle Implementation Guide

**Purpose:** This document captures the complete process for implementing WQ-UNI tickets through the full InnerLight agent lifecycle: Product Steward → Architect → Engineering → QA Tester → Runtime Truth Keeper → Product Steward (closure).

**Reference:** This guide was created from the successful implementation of WQ-UNI-041, WQ-UNI-042, and WQ-UNI-043.

---

## Phase 1: Product Steward (Routing)

### Objective

Route the ticket from Notion to the Architect stage with proper context.

### Steps

1. **Fetch the Notion ticket** once user has given link [URL]

   ```python
   # Use notion-fetch with the ticket URL or ID
   # Example: https://www.notion.so/WQ-UNI-041-3424eebea4c180608032e28a4f02a2a0
   ```

2. **Extract ticket metadata**
   - `wq_id` — e.g., "WQ-UNI-041"
   - `goal` — Primary objective
   - `success_criteria` — Array of completion requirements
   - `constraints` — Any limitations
   - `evidence_required` — What proof is needed

3. **Create Architect handoff packet**

   ```markdown
   signal: structural_design
   primary_owner: Architect
   task_goal: [Copy the goal from Notion]

   inputs:

   - Notion ticket: [URL]
   - Success criteria: [List from ticket]

   constraints:

   - Follow existing patterns in [related module]
   - Do NOT modify [specific files]
   - Must integrate with [existing system]

   stop_condition: |
   Architect produces structural_design packet with: - File creation/modification list - Schema definitions - Integration points - Test strategy

   handoff_to: Engineering
   ```

4. **Document the routing**
   - Record which ticket was routed
   - Note any dependencies on other WQ items

---

## Phase 2: Architect (Structural Design)

### Objective

Produce a bounded structural design that Engineering can execute.

### Input

Product Steward's role_handoff_schema packet.

### Process

1. **Review existing patterns**
   - Read related modules for schema patterns
   - Check causal_trace.py for event type patterns
   - Review existing stores for storage patterns

2. **Design the schema layer**

   ```python
   # Pattern: Enum for closed taxonomy
   class MyCondition(str, Enum):
       VALID = "valid"
       EXPIRED = "expired"
       DEPRECATED = "deprecated"
       NOT_YET_VALID = "not_yet_valid"

   # Pattern: Frozen dataclass for immutable records
   @dataclass(frozen=True)
   class MyRecord:
       record_id: str
       entity_id: str
       condition: MyCondition
       # ... required fields
       def to_dict(self) -> dict:
           return {...}
   ```

3. **Design the storage layer**

   ```python
   # Pattern: Append-only JSONL store
   class MyStore:
       def __init__(self, storage_path: Path) -> None:
           self._path = storage_path
           self._lock = threading.Lock()
           self._items: List[MyRecord] = []
           self._load()

       def append(self, item: MyRecord) -> None:
           with self._lock:
               self._items.append(item)
               with open(self._path, "a") as f:
                   f.write(json.dumps(item.to_dict()) + "\n")
   ```

4. **Design the service layer**

   ```python
   # Pattern: Service with optional integrations
   class MyService:
       def __init__(
           self,
           trace_emitter: Optional[TraceEmitter] = None,
           proof_emit_fn: Optional[Callable] = None,
       ) -> None:
           self._trace_emitter = trace_emitter
           self._proof_emit_fn = proof_emit_fn

       def process(self, ...) -> MyRecord:
           record = MyRecord(...)
           self._emit_trace_event(record)
           self._emit_proof_event(record)
           return record
   ```

5. **Identify integration points**
   - What event types need to be added to causal_trace.py?
   - What existing modules does this integrate with?
   - What modules must NOT be modified?

6. **Define test strategy**
   - Schema tests (enum values, record creation, to_dict)
   - Store tests (append, query, filters, summary)
   - Service tests (emission, error handling)
   - Integration tests (full workflow)

### Output

```markdown
signal: structural_design
primary_owner: Engineering
task_goal: [Implementation task]

inputs:

- Schema: [file path]
- Store: [file path]
- Service: [file path]

constraints:

- [List each constraint explicitly]

stop_condition: |
All files created, tests passing, integration verified

handoff_to: QA Tester
```

---

## Phase 3: Engineering (Implementation)

### Objective

Implement the structural design exactly as specified.

### Steps

1. **Create schema file**

   ```python
   # runtime/<domain>/<feature>_schema.py
   """
   WQ-XXX — Feature Name: Schema

   [Description from Architect packet]
   """

   from __future__ import annotations

   from dataclasses import dataclass
   from enum import Enum
   from typing import Any, Dict, List, Optional

   class MyType(str, Enum):
       """Closed taxonomy."""
       VALUE1 = "value1"
       VALUE2 = "value2"

   MY_TYPES = frozenset({...})

   @dataclass(frozen=True)
   class MyRecord:
       """Immutable record."""
       # fields here
   ```

2. **Create store file**

   ```python
   # runtime/<domain>/<feature>_store.py
   """
   WQ-XXX — Feature Name: Store

   [Description]
   """

   from __future__ import annotations

   import json
   import threading
   from pathlib import Path
   from typing import List, Optional

   class MyStore:
       """Append-only store."""

       def __init__(self, storage_path: Path = _DEFAULT_PATH) -> None:
           self._path = storage_path
           self._lock = threading.Lock()
           self._items: List[MyRecord] = []
           self._load()

       def _load(self) -> None:
           if not self._path.exists():
               return
           with open(self._path, "r") as f:
               for line in f:
                   # parse and load
                   pass

       def append(self, item: MyRecord) -> None:
           if item is None:
               raise ValueError("Item cannot be None")
           with self._lock:
               self._items.append(item)
               self._ensure_dir()
               with open(self._path, "a") as f:
                   f.write(json.dumps(item.to_dict()) + "\n")
   ```

3. **Create service file**

   ```python
   # runtime/<domain>/<feature>_service.py
   """
   WQ-XXX — Feature Name: Service

   [Description]
   """

   from __future__ import annotations

   import logging
   import uuid
   from datetime import datetime, timezone
   from typing import Any, Callable, Optional, TYPE_CHECKING

   if TYPE_CHECKING:
       from runtime.diagnostics.causal_trace import TraceEmitter

   logger = logging.getLogger(__name__)

   class MyService:
       """Service layer."""

       def __init__(
           self,
           trace_emitter: Optional[TraceEmitter] = None,
           proof_emit_fn: Optional[Callable[[str, Dict[str, Any]], None]] = None,
       ) -> None:
           self._trace_emitter = trace_emitter
           self._proof_emit_fn = proof_emit_fn

       def process(self, ...) -> MyRecord:
           record = MyRecord(...)
           self._emit_trace_event(record)
           self._emit_proof_event(record)
           logger.info("Processed: %s", record.id)
           return record

       def _emit_trace_event(self, record: MyRecord) -> None:
           if self._trace_emitter is None:
               return
           try:
               self._trace_emitter.emit(
                   event_type="my_event_type",
                   actor="my_service",
                   input_state={},
                   output_state={},
                   verdict="pass",
               )
           except Exception as exc:
               logger.warning("Trace emission failed: %s", exc)

       def _emit_proof_event(self, record: MyRecord) -> None:
           if self._proof_emit_fn is None:
               return
           try:
               self._proof_emit_fn("my_event", {"id": record.id})
           except Exception as exc:
               logger.warning("Proof emission failed: %s", exc)
   ```

4. **Add event type to causal_trace.py**

   ```python
   # runtime/diagnostics/causal_trace.py

   # Add constant
   MY_EVENT_TYPE = "my_event_type"

   # Add to frozenset
   EVENT_TYPES = frozenset({
       # ... existing types
       MY_EVENT_TYPE,
   })
   ```

5. **Create test file**

   ```python
   # runtime/<domain>/test_wq_xxx_feature.py
   """
   WQ-XXX — Feature Name: Test Suite
   """

   import pytest
   from unittest.mock import Mock

   from runtime.<domain>.<feature>_schema import MyType, MyRecord
   from runtime.<domain>.<feature>_store import MyStore
   from runtime.<domain>.<feature>_service import MyService

   class TestMyType:
       def test_values_exist(self):
           assert MyType.VALUE1 == "value1"

   class TestMyRecord:
       def test_creation(self):
           record = MyRecord(...)
           assert record.id is not None

   class TestMyStore:
       @pytest.fixture
       def temp_store(self, tmp_path):
           store_path = tmp_path / "test.jsonl"
           return MyStore(storage_path=store_path), store_path

       def test_append(self, temp_store):
           store, path = temp_store
           record = MyRecord(...)
           store.append(record)
           assert len(store.get_all()) == 1

   class TestMyService:
       def test_emits_trace(self):
           mock_trace = Mock()
           service = MyService(trace_emitter=mock_trace)
           service.process(...)
           assert mock_trace.emit.called
   ```

6. **Run tests**

   ```bash
   python -m pytest runtime/<domain>/test_wq_xxx_feature.py -v
   ```

7. **Fix any failures**
   - Read error messages carefully
   - Check if error is in our code vs external
   - Don't change both sides of an interface simultaneously

---

## Phase 4: QA Tester (Validation)

### Objective

Validate implementation against Architect requirements.

### Validation Report Template

```markdown
## QA Stage — WQ-XXX Feature Name

### Implementation Verification

| Requirement          | Status    | Evidence                |
| -------------------- | --------- | ----------------------- |
| Created schema file  | PASS/FAIL | File path, line numbers |
| Created store file   | PASS/FAIL | File path, line numbers |
| Created service file | PASS/FAIL | File path, line numbers |
| Added event type     | PASS/FAIL | causal_trace.py line    |
| Tests created        | PASS/FAIL | Test count              |
| All tests passing    | PASS/FAIL | pytest output           |

### Test Coverage Summary

- Schema tests: [count] — [what they cover]
- Store tests: [count] — [what they cover]
- Service tests: [count] — [what they cover]
- Integration tests: [count] — [what they cover]

### Files Modified/Created

**Created:**

- `path/to/file1.py`
- `path/to/file2.py`

**Modified:**

- `path/to/file3.py`

---

**QA Validation: PASSED/FAILED** ✅/❌

[Summary statement]
```

---

## Phase 5: Runtime Truth Keeper (Truth Validation)

### Objective

Verify that all implementation claims are honest and supported by evidence.

### Validation Report Template

```markdown
## Runtime Truth Keeper — WQ-XXX Feature Name

### Truth Validation Report

**Claim 1:** _"[Specific claim from implementation]"_

- **Verification:** [How you verified]
- **Evidence:** [File path, line numbers]
- **Verdict:** ✅ TRUE / ❌ FALSE

**Claim 2:** _"[Another claim]"_

- **Verification:** [How you verified]
- **Evidence:** [File path, line numbers]
- **Verdict:** ✅ TRUE / ❌ FALSE

### Structural Integrity Check

| Concern           | Risk         | Mitigation           |
| ----------------- | ------------ | -------------------- |
| [Potential issue] | [Risk level] | [How it's addressed] |

### Boundary Conditions Tested

- ✅ [Edge case 1]
- ✅ [Edge case 2]
- ❌ [Missing edge case]

### Truth Verdict

**All claims are HONEST and SUPPORTED by implementation evidence.** / **Deceptive claims detected: [list]**

[Summary statement]
```

---

## Phase 6: Product Steward (Closure)

### Objective

Close the ticket in Notion with full closure report.

### Steps

1. **Fetch the Notion ticket**

   ```python
   # Use notion-fetch with ticket ID
   ```

2. **Update status to "closed"**

   ```python
   # Use notion-update-page with command: update_properties
   # properties: {"status": "closed"}
   ```

3. **Write closure report to page content**

   ```markdown
   # WQ-XXX — Feature Name

   ## Status: CLOSED

   ## Implementation Summary

   ### Files Created

   1. **`path/to/file1.py`**
      - [What it contains]

   2. **`path/to/file2.py`**
      - [What it contains]

   ### Files Modified

   - **`path/to/file3.py`**
     - [What changed]

   ### Architecture Compliance

   | Constraint     | Verification |
   | -------------- | ------------ |
   | [Constraint 1] | ✅ Verified  |
   | [Constraint 2] | ✅ Verified  |

   ### Test Results
   ```

   [pytest output summary]

   ```

   ### Lifecycle Stages Completed

   | Stage | Status | Evidence |
   |-------|--------|----------|
   | Product Steward | ✅ Complete | Ticket routed |
   | Architect | ✅ Complete | Handoff packet |
   | Engineering | ✅ Complete | Files created, tests passing |
   | QA Tester | ✅ Complete | Validation report |
   | Runtime Truth Keeper | ✅ Complete | Truth claims verified |
   | Product Steward (Closure) | ✅ Complete | This report |

   ### Closure Verification

   - **Success Criteria Met:**
     - ✅ [Criterion 1 from ticket]
     - ✅ [Criterion 2 from ticket]
     - ✅ [Criterion 3 from ticket]

   ---
   *Closed by InnerLight Agent — WQ-XXX implementation complete*
   ```

4. **Verify closure**
   - Confirm status is "closed"
   - Confirm report is on page
   - Document completion

---

## Code Patterns Reference

### Pattern 1: Closed Taxonomy Enum

```python
class MyCondition(str, Enum):
    """Closed taxonomy — cannot extend without WQ item."""
    VALID = "valid"
    EXPIRED = "expired"
    DEPRECATED = "deprecated"
    NOT_YET_VALID = "not_yet_valid"

MY_CONDITIONS = frozenset({...})
```

### Pattern 2: Immutable Record

```python
@dataclass(frozen=True)
class MyRecord:
    """Immutable record — no modifications after creation."""
    record_id: str
    entity_id: str
    condition: MyCondition
    timestamp: str

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "entity_id": self.entity_id,
            "condition": self.condition.value,
            "timestamp": self.timestamp,
        }
```

### Pattern 3: Append-Only Store

```python
class MyStore:
    """Append-only JSONL store."""

    def __init__(self, storage_path: Path) -> None:
        self._path = storage_path
        self._lock = threading.Lock()
        self._items: List[MyRecord] = []
        self._load()

    def append(self, item: MyRecord) -> None:
        if item is None:
            raise ValueError("Item cannot be None")
        with self._lock:
            self._items.append(item)
            self._ensure_dir()
            with open(self._path, "a") as f:
                f.write(json.dumps(item.to_dict()) + "\n")
```

### Pattern 4: Service with Traceability

```python
class MyService:
    """Service with traceability emission."""

    def __init__(
        self,
        trace_emitter: Optional[TraceEmitter] = None,
        proof_emit_fn: Optional[Callable] = None,
    ) -> None:
        self._trace_emitter = trace_emitter
        self._proof_emit_fn = proof_emit_fn

    def process(self, ...) -> MyRecord:
        record = MyRecord(...)
        self._emit_trace_event(record)
        self._emit_proof_event(record)
        return record

    def _emit_trace_event(self, record: MyRecord) -> None:
        if self._trace_emitter is None:
            return
        try:
            self._trace_emitter.emit(
                event_type="my_event",
                actor="my_service",
                input_state={},
                output_state={},
                verdict="pass",
            )
        except Exception as exc:
            logger.warning("Trace emission failed: %s", exc)
```

### Pattern 5: Causal Trace Integration

```python
# In causal_trace.py
MY_EVENT = "my_event"

EVENT_TYPES = frozenset({
    # ... existing
    MY_EVENT,
})

# In service
self._trace_emitter.emit(
    event_type="my_event",  # Must match constant
    actor="my_service",
    ...
)
```

---

## Common Pitfalls

| Pitfall                       | Symptom             | Fix                                     |
| ----------------------------- | ------------------- | --------------------------------------- |
| Missing import                | NameError           | Add `from dataclasses import dataclass` |
| Wrong event type              | Trace doesn't match | Use constant from causal_trace.py       |
| Changing both interface sides | Breaking changes    | Change one side, verify, then other     |
| Truncated files               | Silent 502s         | Check file is complete on write         |
| Assuming error source         | Wrong fix           | Verify where error originated first     |

---

## Checklist for Next WQ-UNI Ticket

- [ ] Fetch Notion ticket
- [ ] Extract goal, success_criteria, constraints
- [ ] Create Architect handoff packet
- [ ] Wait for structural_design response
- [ ] Create schema file
- [ ] Create store file
- [ ] Create service file
- [ ] Add event type to causal_trace.py
- [ ] Create test file
- [ ] Run tests
- [ ] Fix failures
- [ ] Write QA validation report
- [ ] Write Truth Keeper report
- [ ] Update Notion status to "closed"
- [ ] Write closure report

---

**Document Version:** 1.0
**Created From:** WQ-UNI-041, WQ-UNI-042, WQ-UNI-043 implementations
**Date:** 2026-04-14
