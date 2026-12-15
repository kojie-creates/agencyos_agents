# Aku/Oku Bridge — Pre-Gate Authority Enforcement (WQ-UNI-3087)

**Date:** 2026-05-01
**Status:** Implemented (commit `735d942` on main)
**Tenant:** IDA-NZ

## Problem

Maori data governance framework (Aku/Oku) classifies data into:

- **A-category** (individual): requires individual consent
- **O-category** (collective/belonging): requires individual + collective authority consent
- **AMBIGUOUS**: cannot classify — stop-default, block

Existing OBEXGATE pipeline had no pre-gate authority check. Governance rules ran before verifying whether the system had authority to act on the data at all. Aku/Oku must run *before* governance — if data authority cannot be established, no governance rules should evaluate.

## Architecture

```
Input elements + consent context
         │
         ▼
┌─────────────────────┐
│  1. Classify        │  AkuOkuClassifierEngine
│     A / O / AMBIG   │  (element_type + metadata)
└────────┬────────────┘
         │
    ┌────┴────┐
    │ AMBIG   │  ──►  stop-default, write UCL-013 violation, BLOCK
    └─────────┘
         │
         ▼
┌─────────────────────┐
│  2. Validate        │  AkuOkuAuthorityGate
│     dual-authority  │  individual + collective consent
└────────┬────────────┘
         │
    ┌────┴────┐
    │ FAIL    │  ──►  write UCL-013 violation, BLOCK
    │ PASS    │  ──►  tag element, persist, trace
    └─────────┘
         │
         ▼
┌─────────────────────┐
│  3. Persist + Trace │  Supabase (non-blocking)
│     ─ classification│    aku_oku_classifications
│     ─ authority     │    aku_oku_authority_decisions
│     ─ split directive│   aku_oku_split_directives
│     ─ trace record  │    aku_oku_trace_records
└─────────────────────┘
         │
         ▼
    Passed elements → governance rules (nz_ipps, gdpr_art22)
    Blocked elements → back to caller with violations
```

## Integration Point

Aku/Oku runs **before** governance rule evaluation. Host router invokes `AkuOkuBridge.evaluate()` for IDA tenant data elements:

- All elements blocked → no governance rules run
- Mixed → passed elements proceed with classification tags
- Violations feed into `EnforcementGate` via UCL-013 control ID

## Key Decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Pre-gate, not compliance engine | `AkuOkuBridge` called by host router before governance | Authority check must precede governance — data-level gate, not assessment engine |
| Non-blocking persistence | Exceptions logged + swallowed | Persistence is side-effect, not enforcement. DB failure must not block governance decisions |
| UCL-013 control ID | Mapped to T1 (never-exceptionable) | Aku/Oku authority failures are structural, not overridable |
| Split-handling directives | `TaggedElement.split_directive` field | A-category element with O-category content carries downstream instructions (not_indexed, not_enrolled) |
| O-category traces | PRISM-compatible `AkuOkuTraceRecord` | Audit trail for collective authority decisions — required for certification |
| AMBIGUOUS = stop-default | Synthetic AMBIGUOUS classification | Unknown element types also treated as AMBIGUOUS — fail closed |
| Service key auth | Bearer token in `apikey` + `Authorization` headers | Matches `runtime/evf/intake/supabase_persistence.py` pattern |

## Data Flow Per Element

1. **Generate ID**: `element_id` or auto-generated `{type}_{uuid}`
2. **Classify**: `AkuOkuClassifierEngine.classify_element(element_type, metadata, element_id)`
   - ValueError (unknown type) → synthetic AMBIGUOUS, block
3. **Persist classification**: Supabase `aku_oku_classifications` (non-blocking)
4. **Check AMBIGUOUS**: stop-default, write UCL-013 violation, block
5. **Validate authority**: `AkuOkuAuthorityGate.validate_authority(classification, consent, context)`
   - O-category: context includes `collective_consent`, optional `specific_authority`, `o_category_type`
   - A-category: only individual consent checked
6. **Persist authority decision**: Supabase `aku_oku_authority_decisions` (non-blocking)
7. **Build trace**: O-category → `build_o_category_trace()` → persist `aku_oku_trace_records`
8. **Authority FAIL**: write UCL-013 violation, block with explanation
9. **Detect split handling**: `requires_split_handling=True` → `detect_split_handling()` → persist directive
10. **Return**: `TaggedElement` (passed) or `BlockedElement` (blocked)

## Tables (Supabase)

| Table | Purpose | Key Columns |
|-------|---------|-------------|
| `aku_oku_classifications` | Classification results | data_element_id, primary_category, confidence, element_type |
| `aku_oku_split_directives` | Split-handling directives | data_element_id, a/o_content_description, o_restrictions |
| `aku_oku_authority_decisions` | Authority validation results | data_element_id, passed, individual/collective_consent |
| `aku_oku_trace_records` | PRISM-compatible audit trace | trace_id, classification_snapshot, authority_snapshot |

All tables: append-only, RLS enabled with service-key pass-through.

## Files

| File | Role |
|------|------|
| `runtime/compliance/aku_oku/supabase_persistence.py` | Supabase REST adapter (requests + service key) |
| `runtime/compliance/aku_oku/ucl013_bridge.py` | Bridge: classify → authority → tag/block → persist |
| `supabase/migrations/wq_uni_3087_aku_oku_persistence.sql` | Migration (4 tables, indexes, RLS) |
| `runtime_state/tenant_compliance_config/ida-nz.json` | Tenant config enabling nz_ipps + gdpr_art22 |
| `tests/test_3087_aku_oku_persistence.py` | 14 tests, 100% coverage |
| `tests/test_3087_aku_oku_bridge.py` | 26 tests, 100% coverage |

## Test Coverage

- A-category pass + fail (individual consent)
- O-category pass + fail (dual consent required)
- AMBIGUOUS stop-default + violation + trace
- Unknown element type → synthetic AMBIGUOUS
- Split-handling detection + persistence
- Trace production (O-category + AMBIGUOUS)
- No-trace (plain A-category pass)
- Batch evaluation (mixed pass/block)
- Non-blocking persistence (Supabase + violation writer failures)
- Tenant context passthrough
- Auto-generated vs. provided element IDs
- Consent defaults
- Build-auth-context edge branches (specific_authority, o_category_type)
