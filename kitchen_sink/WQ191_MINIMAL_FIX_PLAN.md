# WQ191 Minimal Fix Plan (Review Before Implementation)

## Problem Summary

### Defect 2: `co_create_governance_decision()` Missing Crypto Fields in Co-Create Mode

`co_create_governance_decision()` in MODE_CO_CREATED writes pre-built EventRecord objects without computing crypto fields. The test expects ALL rows including governance decisions to have entry_hash, entry_signature, and public_key.

### Defect 3: `verify_append()` Contract Mismatch

`verify_append()` accepts only 12 parameters but the test passes 14 (includes region/jurisdiction/ai_system_id as keyword arguments).

---

## Proposed Changes

### File: `src/protocols/runtime/state/immutable_event_log.py`

#### Change 1.1 — Inline Sealing in MODE_CO_CREATED Block

Replace the current MODE_CO_CREATED block (lines ~1462-1487) with:

```python
if mode == self.MODE_CO_CREATED:
    # Get chain-tip hash for genesis linkage (or "" for empty log)
    last_entry = self._get_last_entry()
    last_hash = last_entry.entry_hash if last_entry else ""
    
    # Pre-validate all event_ids for duplicates BEFORE any writes
    all_ids = [ev.event_id for ev in trace_events] + [gov_dec_event.event_id]
    for eid in all_ids:
        if eid in self._known_ids:
            raise ImmutableLogError(
                f"event_id {eid!r} already exists in the log"
            )
    
    # Seal and write each trace event with proper chain linkage
    for idx, ev in enumerate(trace_events):
        # First entry gets genesis prev_hash; subsequent entries link to previous
        prev_hash = last_hash if idx == 0 else None
        
        if not ev.entry_hash:
            # Need to set prev_hash before regeneration (it's required parameter)
            if prev_hash is None:
                raise ImmutableLogError("prev_hash not available for chain linkage")
            
            ev, _regenerated = self._regenerate_crypto_fields(ev)
        
        self._write_line(ev)
        self._known_ids.add(ev.event_id)
    
    # Chain-tip advancement after all trace events
    last_hash = trace_events[-1].entry_hash

    # Governance decision (sequence=0) — compute crypto fields for chain linkage
    if not gov_dec_event.entry_hash:
        prev_gdec_hash = last_hash  # Use last trace event's hash as prev_hash
        
        if self._enable_crypto:
            signer = self._get_signer()
            public_key_hex = signer.public_key_hex
            
            canonical = canonical_form_for_hash(
                event_id=gov_dec_event.event_id,
                trace_id=trace_id,
                turn_number=turn_number,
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
    
    self._write_line(gov_dec_event)
    self._known_ids.add(gov_dec_event.event_id)
```

#### Change 1.2 — Fix Governance Decision Region/Jurisdiction/ai_system_id

The test passes a pre-built EventRecord with specific region/jurisdiction/ai_system_id values, but the code doesn't use them (defaults to empty). Extract these from the record and pass to canonical form.

---

### File: `src/protocols/runtime/state/chain_verifier.py`

#### Change 2 — Extend verify_append() Signature

Add three optional keyword-only parameters after line 218:

```python
def verify_append(
    self,
    event_id: str,
    trace_id: str,
    turn_number: int,
    sequence: int,
    event_type: str,
    payload: dict,
    timestamp: str,
    prev_hash: str,
    entry_hash: str,
    entry_signature: str,
    public_key: str,
    region: str = "",           # NEW
    jurisdiction: str = "",     # NEW
    ai_system_id: str = "",     # NEW
) -> Tuple[bool, List[str]]:
```

Update the docstring to document these optional fields. Then in the canonical computation (around line 257), extend it to include region/jurisdiction/ai_system_id:

```python
canonical = canonical_form_for_hash(
    event_id, trace_id, turn_number, sequence, event_type, payload, timestamp, prev_hash,
    region, jurisdiction, ai_system_id,
)
```

---

### Alternative Approach for Defect 2

Instead of inline sealing, we could route trace_events through `append_event()` but this breaks atomicity (would write trace events even if governance decision fails).

**Decision needed:** Should we maintain true atomicity (inline sealing) or prioritize simplicity (route through append)? Given the test explicitly checks for atomic co-creation, I recommend inline sealing.

---

## Design Questions Before Implementation

### Q1: Should governance decisions (sequence=0) have crypto fields?

The current `_regenerate_crypto_fields()` skips them per design comment ("Governance decision events are intentionally excluded from crypto fields"), but the test expects them. 

**Options:**
- **A:** Change `_regenerate_crypto_fields()` to skip sequence=0 records (current behavior)
- **B:** Remove the sequence=0 check so all records get crypto fields
- **C:** Fix the test to not expect crypto on sequence=0 records

### Q2: Should verify_append() signature change or test fix?

Changing the verifier signature is more invasive; fixing the test to match its contract is simpler but means test was wrong all along.

**Options:**
- **A:** Change verify_append() signature (preferred for correctness)
- **B:** Fix test to pass only 12 params (simpler but hides design debt)

### Q3: Atomicity vs. Simplicity Trade-off

The inline sealing approach reads chain tip once per co-create (unlike append's per-call read). Is this acceptable?

**Current behavior:** `_get_last_entry()` does a full log scan every time. Inlined, it scans once at the start of co_create instead of once-per-record.

**Decision:** Inline sealing is more efficient and maintains atomicity.

---

## Implementation Commands

After approval, run:

```bash
# 1. Edit immutable_event_log.py to implement Change 1.1 & 1.2
# 2. Edit chain_verifier.py to implement Change 2
# 3. Review diffs
# 4. Run focused tests:
pytest database/schema_migrations/test_wq191_regressions.py::test_defect2_co_create_must_be_chained -xvs
pytest database/schema_migrations/test_wq191_regressions.py::test_defect3_verify_append_matches_write_path -xvs
# 5. Run full regression file:
pytest database/schema_migrations/test_wq191_regressions.py -xvs
```

---

## Verification Checklist

- [ ] test_defect2 passes: co-create produces chained records with crypto fields
- [ ] test_defect3 passes: verify_append matches write path contract
- [ ] No existing tests regress
- [ ] Code review approved for hash-chain integrity changes
