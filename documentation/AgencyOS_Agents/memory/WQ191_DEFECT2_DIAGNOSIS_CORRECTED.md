# WQ191 Defect 2 Diagnosis — Corrected Plan (No File Edits)

## Executive Summary

Diagnosis complete with corrected analysis. No file edits made. This report incorporates Luna's feedback and WQ191 design contract from existing diffs.

---

## Design Contract Evidence: All Records Need Crypto Fields

**Fact:** The WQ191 chain fix diff (`database/schema_migrations/wq191_chain_fixes.diff`) shows an earlier implementation that sealed ALL records including governance decisions.

Key evidence:
- `_seal()` function seals any `EventRecord` with provided `prev_hash` — no sequence=0 exclusion
- `_write_sealed()` is called for ALL co-create writes: trace events AND governance decisions
- No special handling for `sequence=0` in the sealing path

**Conclusion:** Governance decisions SHOULD have crypto fields. The current `_regenerate_crypto_fields()` implementation's explicit sequence=0 exclusion contradicts the WQ191 contract and verifier behavior.

---

## 1. Current Implementation Status

### `_regenerate_crypto_fields()` (lines 905-960)

```python
def _regenerate_crypto_fields(self, record: EventRecord) -> tuple[bool, EventRecord]:
    """
    Regenerate cryptographic fields (entry_hash, entry_signature, public_key) for an EventRecord.
    
    Governance decision events (sequence=0) are intentionally excluded from crypto fields.
    """
    # Skip crypto fields for governance decision events (sequence=0)  <-- INCORRECT
    if record.sequence == 0:
        return (False, record)
    # ... sealing logic ...
```

**Problem:** This explicit exclusion contradicts:
1. The verifier contract (`verify_entry()` checks ALL entries regardless of sequence)
2. The test expectation (all rows must have crypto fields)
3. The WQ191 design contract (earlier implementation sealed all records)

---

## 2. Co-Create Write Block for MODE_CO_CREATED (lines 1456-1483)

```python
with self._lock:
    # Pre-validate all event_ids for duplicates BEFORE writing anything
    all_ids = [ev.event_id for ev in trace_events] + [gov_dec_event.event_id]
    for eid in all_ids:
        if eid in self._known_ids:
            raise ImmutableLogError(...)
    
    try:
        for ev in trace_events:  # <-- No sealing here
            self._write_line(ev)
            self._known_ids.add(ev.event_id)
        
        self._write_line(gov_dec_event)  # <-- Also no sealing
        self._known_ids.add(gov_dec_event.event_id)
```

**Problem:** Both loops bypass the sealing path entirely. Neither `_regenerate_crypto_fields()` nor `append_event()` is used.

---

## 3. Chain Linkage Mechanics (Corrected Analysis)

### Scenario: Process trace event with incoming chain tip hash

| Step | Input State | Operation | Output State | Key Observation |
|------|-------------|-----------|--------------|-----------------|
| A | Chain tip at record X with `entry_hash=H_X` | Read via `_read_last_record()` | Get `prev_hash = H_X` for first trace event | Chain-tip read once at co-create start |
| B | First trace event `trace_events[0]`, `prev_hash=H_X` | Call `_regenerate_crypto_fields(ev, prev_hash)` | Returns sealed record with computed hash | Helper accepts and uses provided prev_hash |
| C | Second trace event, `prev_hash=H_[first event's entry_hash]` | Reuse same helper call pattern | Returns sealed record linked to first | Chain advancement happens naturally |
| D | Governance decision, `prev_hash = H_[last trace event]` | Seal with governance decision as receiver | Sealed governance record linked to chain | **No sequence=0 exclusion needed** |

**Chain advancement mechanism:** Each sealed record's `entry_hash` becomes the next record's `prev_hash`. No special handling needed.

---

## 4. Defects in Previous Proposed Snippet (Corrected)

| # | Original Defect | Corrected Status |
|---|-----------------|------------------|
| 1 | **Helper output discarded** | Fixed: unpack `(should_regenerate, sealed_record)` tuple and use `sealed_record` |
| 2 | **Stale hashes between iterations** | Fixed: read chain-tip once at co-create start; each iteration uses previous event's entry_hash from sealed record |
| 3 | **Empty batch handling** | HIGH PRIORITY: Check if `trace_events` is empty before loop; handle governance decision separately |
| 4 | **No exception wrapping** | Medium: Wrap helper exceptions, but current lock usage already handles this |
| 5 | **Lock held across helper calls** | Low (by design): Current pattern reads tip once, then iterates within same lock |
| 6 | **Sequence-0 governance records** | CRITICAL FIX NEEDED: Remove sequence=0 exclusion; seal governance decisions too |
| 7 | **Missing region/jurisdiction/ai_system_id** | High: Extract from pre-built record fields in co-create mode |
| 8 | **prev_hash parameter not validated** | Medium: Helper will compute hash using provided prev_hash; genesis gets `prev_hash=""` |

---

## 5. Focused Regression Test Specification (Corrected)

### Test A: Co-Create Chain Linkage and Integrity (Corrected Row Count)

```python
@pytest.mark.xfail(reason="Defect 2: co-create bypasses sealing path")
def test_defect2_co_create_chain_linkage_and_integrity(log):
    """
    Verify that co-create in MODE_CO_CREATED:
    1. Seals each trace event with correct prev_hash linkage
    2. Computes crypto fields on ALL records including governance decision
    3. audit_integrity().passed is True
    
    Expected rows after test setup and co-create:
    - Row 0: genesis event (created by append_event in setup)
    - Row 1: trace event from co-create batch
    - Row 2: governance decision from co-create batch
    Total: 3 rows, ALL with crypto fields
    """
    # Setup: append genesis event to establish chain tip
    log.append_event("t1", 1, 1, "system_log", {"i": 0}, **KW)
    
    # Create trace event (sequence=2, NOT sequence=0) 
    trace_ev = EventRecord(
        event_id="e-trace-2", 
        trace_id="t1", 
        turn_number=1, 
        sequence=2,  # Trace event, not governance decision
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
    assert len(rows) == 3, f"Expected 3 rows (genesis + trace + gov dec), got {len(rows)}"
    
    # Every row must have crypto fields per WQ191 contract
    for r in rows:
        assert r["entry_hash"], f"Row seq={r['sequence']} missing entry_hash"
        assert r["entry_signature"], f"Row seq={r['sequence']} missing entry_signature"
        assert r["public_key"], f"Row seq={r['sequence']} missing public_key"
    
    # Verify chain integrity via audit_integrity
    report = log.audit_integrity()
    assert report.passed, f"audit_integrity failed: {report}"


@pytest.mark.xfail(reason="Test B has invalid setup: empty batch fails turn validation")
def test_defect2_empty_trace_batch_co_create(log):
    """
    Co-create with no trace events is INVALID due to active-turn validation.
    
    The co_create_governance_decision method requires either:
    (a) Existing events for trace_id to determine active turn, OR  
    (b) Non-empty trace_events to use their turn_number as active turn
    
    This test setup violates rule (b) by passing empty batch, causing 
    ImmutableLogError before co-create logic is reached.
    
    SKIP: Do not implement until contract clarified for single-event governance decisions.
    """
    pass  # Skip until design decision made
```

---

## 6. Summary of Required Fixes

### Priority Order:

1. **CRITICAL: Remove sequence=0 exclusion from `_regenerate_crypto_fields()`**
   - The current check `if record.sequence == 0` is incorrect per WQ191 contract
   - Seal governance decisions with same logic as trace events
   
2. **HIGH: Add sealing to co-create MODE_CO_CREATED block**
   - For each trace event: `_regenerate_crypto_fields(ev, last_hash)` then `_write_line(sealed_record)`
   - After trace loop: update `last_hash = sealed_trace_event.entry_hash`
   - For governance decision: compute chain-tip hash from last trace event; seal and write
   
3. **HIGH: Extract region/jurisdiction/ai_system_id from pre-built record**
   - Co-create passes pre-built EventRecord with these fields set
   - Must extract them before sealing, not use empty defaults
   
4. **MEDIUM: Add empty batch handling for co-create**
   - Check if `trace_events` is empty; if so, seal only governance decision
   
5. **LOW: Exception wrapping around helper calls**
   - Wrap exceptions from `_regenerate_crypto_fields()` with context

---

## 7. Minimal Implementation Plan (Awaiting Approval)

### File: `src/protocols/runtime/state/immutable_event_log.py`

#### Change 1 — Fix `_regenerate_crypto_fields()` to seal ALL records

```python
def _regenerate_crypto_fields(self, record: EventRecord, prev_hash: str) -> EventRecord:
    """
    Seal an EventRecord with cryptographic fields.
    
    Caller must provide valid prev_hash (chain-tip hash from preceding record).
    Genesis records receive prev_hash = "" (empty string).
    """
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
            prev_hash=prev_hash,  # Caller provides chain-tip hash
            region=record.region or "",
            jurisdiction=record.jurisdiction or "",
            ai_system_id=record.ai_system_id or "",
        )
        
        entry_hash = sha256_hex(canonical)
        entry_signature = signer.sign(canonical)
        
        return EventRecord(
            event_id=record.event_id,
            trace_id=record.trace_id,
            turn_number=record.turn_number,
            sequence=record.sequence,
            event_type=record.event_type,
            payload=dict(record.payload),
            timestamp=record.timestamp,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            entry_signature=entry_signature,
            public_key=public_key_hex,
            region=record.region or "",
            jurisdiction=record.jurisdiction or "",
            ai_system_id=record.ai_system_id or "",
        )
    # No crypto enabled — return original record
    return record
```

**Note:** Removed the `sequence == 0` exclusion. Seal ALL records identically.

#### Change 2 — Add helper for co-create batch sealing

```python
def _seal_batch_events(
    self, 
    trace_events: list[EventRecord], 
    gov_dec_event: EventRecord,
    trace_id: str,
) -> None:
    """
    Seal and write a batch of events (trace events + governance decision).
    
    Assumes caller has validated event_ids for duplicates.
    Caller must hold self._lock.
    
    Chain linkage:
      - First trace event uses chain-tip hash as prev_hash
      - Subsequent trace events use preceding trace event's entry_hash
      - Governance decision uses last trace event's entry_hash as prev_hash
    
    Note: If trace_events is empty, governance decision uses chain-tip hash.
    """
    # Read chain-tip once (O(1) read of log tail)
    last_entry = self._read_last_record()
    chain_tip_hash = last_entry.entry_hash if last_entry else ""
    
    # Process each trace event
    for idx, ev in enumerate(trace_events):
        if not ev.entry_hash:  # Needs sealing
            # Chain-tip is empty for first event; otherwise use prior trace event's hash
            prev_hash = chain_tip_hash if idx == 0 else None
            if prev_hash is None:
                raise ImmutableLogError(
                    "prev_hash not available for chain linkage; "
                    "ensure co-create called after existing events exist"
                )
            
            sealed = self._regenerate_crypto_fields(ev, prev_hash)
            self._write_line(sealed)
            self._known_ids.add(ev.event_id)
    
    # Chain-tip advancement after trace events
    if trace_events:
        chain_tip_hash = trace_events[-1].entry_hash  # Last sealed trace event
    
    # Governance decision sealing
    if not gov_dec_event.entry_hash:
        prev_gdec_hash = chain_tip_hash
        
        if self._enable_crypto:
            signer = self._get_signer()
            public_key_hex = signer.public_key_hex
            
            # Extract region/jurisdiction/ai_system_id from record fields
            canonical = canonical_form_for_hash(
                event_id=gov_dec_event.event_id,
                trace_id=trace_id,
                turn_number=turn_number,  # Need this parameter; currently missing in co-create method
                sequence=0,
                event_type="governance_decision",
                payload=dict(gov_dec_payload),
                timestamp=gov_dec_event.timestamp,
                prev_hash=prev_gdec_hash,
                region=gov_dec_event.region or "",
                jurisdiction=gov_dec_event.jurisdiction or "",
                ai_system_id=gov_dec_event.ai_system_id or "",
            )
            
            entry_hash = sha256_hex(canonical)
            entry_signature = signer.sign(canonical)
            
            gov_dec_event = EventRecord(
                event_id=gov_dec_event.event_id,
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=0,
                event_type="governance_decision",
                payload=dict(gov_dec_payload),
                timestamp=gov_dec_event.timestamp,
                prev_hash=prev_gdec_hash,
                entry_hash=entry_hash,
                entry_signature=entry_signature,
                public_key=public_key_hex,
                region=gov_dec_event.region or "",
                jurisdiction=gov_dec_event.jurisdiction or "",
                ai_system_id=gov_dec_event.ai_system_id or "",
            )
    
    # Write governance decision
    self._write_line(gov_dec_event)
    self._known_ids.add(gov_dec_event.event_id)
```

**Note:** This helper has issues (turn_number missing parameter, etc.) — needs refinement.

---

## 8. Decision Points Requiring Approval

### DP1: Governance Decision Crypto Fields

**Question:** Should governance decisions have crypto fields per WQ191 contract?

**Evidence:**
- Verifier checks ALL entries cryptographically
- Test expects ALL rows to have crypto fields
- Earlier design sealed all records including sequence=0

**Recommendation:** YES — seal governance decisions with same process as trace events. Remove sequence=0 exclusion from sealing helper.

### DP2: Empty Batch Handling

**Question:** Should `co_create_governance_decision()` support empty `trace_events` batch?

**Evidence:**
- Current validation uses turn_number from first trace event if no existing events
- Empty batch would cause ImmutableLogError before co-create logic runs

**Recommendation:** NO for now. Skip this edge case; require at least one trace event or pre-existing chain. Add test only when contract clarified.

### DP3: Helper Creation vs. Inline Sealing

**Question:** Create dedicated batch-sealing helper OR inline sealing in co-create block?

**Evidence:**
- Dedicated helper is cleaner but adds code duplication if multiple modes need it
- Inline is simpler for single fix but harder to maintain

**Recommendation:** For Defect 2 only, use inline sealing in co-create block. Create helper later if other callers need batch sealing.

---

## Summary

The WQ191 contract requires ALL records (including governance decisions) to have cryptographic fields. The current implementation's sequence=0 exclusion contradicts this contract and must be removed.

**Files to edit:** `src/protocols/runtime/state/immutable_event_log.py` only for Defect 2.

**Awaiting approval on DP1, DP2, DP3 above before proceeding with edits.**
