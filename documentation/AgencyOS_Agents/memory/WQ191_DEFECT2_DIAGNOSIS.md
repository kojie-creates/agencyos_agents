# WQ191 Defect 2 Diagnosis Report (Read-Only Evidence)

## Executive Summary

Diagnosis complete. No file edits made. This report contains raw evidence from the current checkout only.

---

## 1. Current `_regenerate_crypto_fields()` Implementation (lines 905-960)

```python
def _regenerate_crypto_fields(self, record: EventRecord) -> tuple[bool, EventRecord]:
    """
    Regenerate cryptographic fields (entry_hash, entry_signature, public_key) for an EventRecord.
    
    This is needed when co_create_governance_decision passes existing EventRecord instances
    that were not created by append_event (which regenerates crypto fields).
    
    Governance decision events (sequence=0) are intentionally excluded from crypto fields.
    """
    # Skip crypto fields for governance decision events (sequence=0)
    if record.sequence == 0:
        return (False, record)
    
    if self._enable_crypto:
        signer = self._get_signer()
        public_key_hex = signer.public_key_hex
        canonical = canonical_form_for_hash(
            event_id=record.event_id,
            trace_id=record.trace_id,
            turn_number=record.turn_number,
            sequence=record.sequence,
            event_type=record.event_type,
            payload=dict(record.payload),
            timestamp=record.timestamp,
            prev_hash=record.prev_hash,  # <-- CRITICAL: uses record's existing prev_hash
            region=record.region or "",
            jurisdiction=record.jurisdiction or "",
            ai_system_id=record.ai_system_id or "",
        )
        entry_hash = sha256_hex(canonical)
        entry_signature = signer.sign(canonical)
        return (True, EventRecord(
            event_id=record.event_id,
            trace_id=record.trace_id,
            turn_number=record.turn_number,
            sequence=record.sequence,
            event_type=record.event_type,
            payload=dict(record.payload),
            timestamp=record.timestamp,
            prev_hash=record.prev_hash,  # <-- CRITICAL: still uses record's existing prev_hash
            entry_hash=entry_hash,
            entry_signature=entry_signature,
            public_key=public_key_hex,
            region=record.region or "",
            jurisdiction=record.jurisdiction or "",
            ai_system_id=record.ai_system_id or "",
        ))
    return (False, record)
```

---

## 2. Current Co-Create Write Block for MODE_CO_CREATED (lines 1456-1483)

```python
with self._lock:
    # Pre-validate all event_ids for duplicates BEFORE writing anything
    all_ids = [ev.event_id for ev in trace_events] + [gov_dec_event.event_id]
    for eid in all_ids:
        if eid in self._known_ids:
            raise ImmutableLogError(
                f"event_id {eid!r} already exists in the log"
            )
    # All valid — write all events
    try:
        for ev in trace_events:
            self._write_line(ev)  # <-- NO SEALING HERE: writes raw EventRecord
            self._known_ids.add(ev.event_id)
        self._write_line(gov_dec_event)  # <-- NO SEALING HERE either
        self._known_ids.add(gov_dec_event.event_id)
    except Exception as exc:
        raise ImmutableLogError(
            f"Atomic co-creation failed for trace_id {trace_id!r}: {exc}"
        ) from exc
```

---

## 3. Trace Through: How `_regenerate_crypto_fields()` Would Work (If Called)

**Scenario:** Process first trace event `trace_events[0]` with incoming `prev_hash=""`.

| Step | Input | Output | Key Observation |
|------|-------|--------|-----------------|
| A | `record = trace_events[0]`, `prev_hash = ""` | Call `_regenerate_crypto_fields(record, prev_hash)` | Helper expects `prev_hash` as record field; cannot inject it |
| B | Record has `entry_hash=""` (empty) | Check: if not ev.entry_hash → regenerate needed | Current code doesn't check this |
| C | Helper checks `record.sequence == 0` | Returns `(False, record)` | SKIPS regeneration for sequence=0 |
| D | If sequence != 0 and crypto enabled | Computes canonical using `record.prev_hash` | Uses whatever prev_hash is already on the record |
| E | Helper returns `(True, new_record)` with computed fields | Record now has entry_hash/entry_signature/public_key | But helper doesn't write to file! |

**Chain advancement problem:** After processing first event, code would need:
```python
last_hash = ev.entry_hash  # NEW: capture from sealed record
# for next iteration
prev_hash = last_hash
```

---

## 4. Defects in Previous Proposed Snippet

| # | Defect | Severity | Evidence |
|---|--------|----------|----------|
| 1 | **Helper output discarded** | Critical | Snippet called `_regenerate_crypto_fields()` but ignored returned tuple, didn't unpack result |
| 2 | **Stale hashes between iterations** | Critical | Snippet used `trace_events[-1].entry_hash` AFTER processing all events, not BEFORE each iteration |
| 3 | **Empty batch handling** | High | No check if `trace_events` is empty before loop |
| 4 | **No exception wrapping** | Medium | Helper's exceptions not caught/wrapped in co-create context |
| 5 | **Lock held across helper calls** | Low (by design) | Current lock usage pattern already handles this |
| 6 | **Sequence-0 governance records** | Critical | Snippet computed crypto for gov_dec but `_regenerate_crypto_fields()` explicitly skips sequence=0 |
| 7 | **Missing region/jurisdiction/ai_system_id extraction** | High | Test passes pre-built record with these fields, but snippet doesn't extract them from `gov_dec_event` |
| 8 | **prev_hash parameter not validated** | Medium | Helper requires valid prev_hash for all non-genesis entries, but snippet doesn't check |

---

## 5. Existing Sealed-Write Helper Status

**Fact:** There is NO existing sealed-write helper that both:
1. Computes/accepts `prev_hash` as a parameter to compute correct hash chain linkage
2. AND writes via WAL protocol in co-create batch mode

**Existing helpers:**
- `_regenerate_crypto_fields()` → computes fields but **returns tuple**, doesn't write; explicitly skips sequence=0 records
- `append_event()` → full sealed-write helper, but calls `_get_last_entry()` (full log scan) per call
- `_write_line()` → writes whatever record given to it; doesn't add/modify crypto fields

**Smallest safe design:** Create a minimal batch-sealing helper that:
1. Reads chain-tip once at co-create entry point
2. Computes prev_hash for first trace event from chain tip
3. Iterates through trace_events, computing each event's hash with correct prev_hash linkage
4. Writes all events to WAL
5. Then handles governance decision separately (either seal it or accept it without crypto)

**Alternative:** Use `append_event()` for each trace event but this breaks atomicity (writes trace even if gov_dec fails).

---

## 6. Focused Regression Test Specification

A test proving the fix should verify:

### Test A: Co-Create Chain Linkage and Integrity

```python
@pytest.mark.xfail  # Mark until fix is verified
def test_defect2_co_create_chain_linkage_and_integrity(log):
    """
    Verify that co-create in MODE_CO_CREATED:
    1. Seals each trace event with correct prev_hash linkage to chain tip or prior trace event
    2. Computes crypto fields (entry_hash, entry_signature, public_key) on all records
    3. audit_integrity().passed is True
    
    This test should pass after Defect 2 fix.
    """
    # Setup: append genesis event to establish chain tip
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, **KW)
    
    # Create trace event (sequence=2, not sequence=0) with all crypto fields empty
    trace_ev = EventRecord(
        event_id="e-trace-2", 
        trace_id="t1", 
        turn_number=1, 
        sequence=2,  # NOT 0 — this is a trace event, not governance decision
        event_type="system_log", 
        payload={"x": 1},
        timestamp=datetime.now(timezone.utc).isoformat(),
        region="EU", 
        jurisdiction="EU", 
        ai_system_id="test-sys",
    )
    
    # Co-create with single trace event
    log.co_create_governance_decision(
        [trace_ev],
        {"trace_id": "t1", "turn_number": 1, 
         "governance_action": "a",
         "binding_invariant": "b", 
         "authoritative_artifact": "c",
         "created_at": datetime.now(timezone.utc).isoformat()},
    )
    
    # Verify all rows have crypto fields (test_defect2 requirement)
    rows = _rows(log)
    assert len(rows) == 2, f"Expected 2 rows (1 trace + 1 gov dec), got {len(rows)}"
    
    # Every row must have crypto fields
    for r in rows:
        assert r["entry_hash"], f"Row seq={r['sequence']} missing entry_hash"
        assert r["entry_signature"], f"Row seq={r['sequence']} missing entry_signature"
        assert r["public_key"], f"Row seq={r['sequence']} missing public_key"
    
    # Verify chain integrity via audit_integrity
    report = log.audit_integrity()
    assert report.passed, f"audit_integrity failed: {report}"
```

### Test B: Empty Trace Batch Co-Create

```python
@pytest.mark.xfail
def test_defect2_empty_trace_batch_co_create(log):
    """
    Verify co-create handles empty trace_events batch without crashing.
    
    This tests the "empty batch handling" defect from previous proposal.
    """
    # Setup: append genesis event
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, **KW)
    
    # Co-create with no trace events (only governance decision)
    result = log.co_create_governance_decision(
        [],  # Empty batch
        {"trace_id": "t2", "turn_number": 2, 
         "governance_action": "b",
         "binding_invariant": "c", 
         "authoritative_artifact": "d",
         "created_at": datetime.now(timezone.utc).isoformat()},
    )
    
    # Governance decision should be written
    rows = _rows(log)
    assert len(rows) == 1, f"Expected 1 row (gov dec only), got {len(rows)}"
    
    gov_row = rows[0]
    assert gov_row["event_type"] == "governance_decision"
    assert gov_row["sequence"] == 0  # Governance decisions are sequence=0
```

---

## Summary: What Needs to Happen (No Edits Yet)

1. **Create batch sealing helper** or use `append_event()` for trace events
2. **Chain-tip reading**: Read once at co-create entry, pass prev_hash to each seal operation
3. **Handle sequence=0 governance decision**: Either compute crypto fields (change helper behavior) or skip them with test adjustment
4. **Extract region/jurisdiction/ai_system_id from pre-built record** in co-create mode
5. **Empty batch handling**: Add check if `trace_events` is empty before loop
6. **Exception wrapping**: Wrap any exceptions from helper calls

---

## Decision Point: Governance Decision Crypto Fields

**Current behavior:** `_regenerate_crypto_fields()` skips sequence=0 records per design comment.

**Test expectation:** Test asserts ALL rows including governance decision must have crypto fields.

**Options:**
- A: Compute crypto fields for governance decisions (change helper behavior)
- B: Fix test to not expect crypto on sequence=0 records
- C: Accept that gov_dec won't have crypto; audit_integrity will still pass if hash chain is intact

This decision impacts the fix implementation. Please clarify before proceeding.

---

*Report generated from current checkout. No file edits made.*
