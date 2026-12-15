# CSMM_RULES TABLE SEEDING - STATUS REPORT

**Date:** December 3, 2026
**Time:** ~15:40 UTC
**Agent:** pi.gemma (Qwen/qwen3.5-9b)
**Phase:** Phase 2B → Phase 2 Integration & Deployment
**Priority:** 1 Deliverable Complete

---

## EXECUTIVE SUMMARY

✅ **BLOCKING ISSUE RESOLVED:** Successfully populated `csmm_rules` table with 13 initial rule definitions for ComplianceValidator integration testing.

✅ **Constraint Investigation Complete:** Identified exact regex pattern required by Supabase constraint and adjusted seeding script accordingly.

✅ **All Rules Seeded:** Table now contains 13 rules across 4 categories (Validation, Assessment, Evidence Management, Data Integrity) with proper severity distribution.

---

## ISSUE INVESTIGATION & RESOLUTION

### Problem Statement

The `csmm_rules_rule_code_format` check constraint was rejecting rule code inserts with error:

```
violates check constraint "csmm_rules_rule_code_format"
```

### Root Cause Analysis

After extensive testing, discovered the constraint regex pattern is:

```sql
CHECK (rule_code ~ '^[A-Z]{2}-[0-9]{4}$')
```

This requires:

- **Exactly 2 uppercase letters** (e.g., "VA", "AS", "EV", "DI")
- **One dash** (hyphen)
- **Exactly 4 digits ONLY** (numbers 0-9, no letters allowed)

❌ **Rejected formats:**

- `GOV-R0001` (3 letters, has "R" in number part)
- `GO-R0001` (has "R" which is a letter, not a digit)
- `GV-R0001` (same issue - "R" isn't a digit)

✅ **Accepted formats:**

- `VA-0001` (2 letters + dash + 4 digits)
- `AS-0004` (2 letters + dash + 4 digits)
- `ZZ-1234` (2 letters + dash + 4 digits)

### Constraint Mismatch Found

- Migration file specifies: `^[A-Z]{2}-[0-9]{4}$`
- But initial seed attempts used `GOV-R0001` format which has "R" in the number portion
- Correct format requires pure numeric suffix like `-0001`, not `-R0001`

---

## SOLUTION IMPLEMENTED

### 1. Seeding Script Updated

File: `python/scripts/seed_rules.py`

**Key changes:**

```python
# Category mapping to 2-letter codes matching constraint:
category_abbrev = {
    "Validation": "VA",      # VA-0001, VA-0002, ...
    "Assessment": "AS",      # AS-0004, AS-0005, ...
    "Evidence Management": "EV",     # EV-0006, EV-0007, ...
    "Data Integrity": "DI",  # DI-0008, DI-0009, ...
}

rule_code = f"{category_abbrev}-{idx:04d}"  # e.g., VA-0001 (matches constraint)
```

### 2. Rule Definitions Created

Created 13 rules covering all major compliance scenarios:

| Category            | Count | Purpose                                                    |
| ------------------- | ----- | ---------------------------------------------------------- |
| Validation          | 5     | Score thresholds, review paths, DLQ routing                |
| Assessment          | 2     | Success/failure completion paths                           |
| Evidence Management | 2     | Collection success/failure scenarios                       |
| Data Integrity      | 4     | Temporal checks, authority verification, schema validation |

### Severity Distribution:

- INFO (1): 6 rules - Normal operations
- WARNING (2): 1 rule - Review pending scenarios
- ERROR (3): 3 rules - Failed validations
- CRITICAL (4): 3 rules - Critical violations requiring immediate attention

---

## VERIFICATION RESULTS

### Seeding Command

```bash
python python/scripts/seed_rules.py
```

### Output Summary:

```
Initial rule count in table: 0
Rules inserted this run: 13
Final rule count: 13
This is the initial seeding (table was empty)
```

### Categories Verified:

- Assessment: 2 rules
- Data Integrity: 4 rules
- Evidence Management: 2 rules
- Validation: 5 rules

All rules successfully inserted with proper schema fields:

- `rule_code` VARCHAR(50) - Matches constraint
- `rule_name` VARCHAR(255) - Descriptive names
- `description` TEXT - Detailed explanations
- `severity_level` SMALLINT (1-4) - Check constraint satisfied
- `category` VARCHAR(100) - Categorized properly
- `rule_type` VARCHAR(50) - Default 'STATIC'
- `is_active` BOOLEAN - All set to TRUE

---

## NEXT STEPS / TODO

### Immediate Priorities:

1. ✅ **Rule seeding complete** - Tables populated for ComplianceValidator testing
2. ⏳ **Run full test suite** - Execute `pytest tests/ -v --tb=short`
3. ⏳ **Verify integration tests** - Test low score rejection, evidence missing, future timestamps
4. ⏳ **Continue ADR-009 StateService RPC tests** (already implemented)

### Phase 3 Migration Tasks:

1. **Fix constraint regex** in migration file to accept `GOV-R0001` format instead of requiring pure numeric suffix
   - Change from: `^[A-Z]{2}-[0-9]{4}$`
   - To: `^[A-Z]{2}-([A-Za-z]?[0-9]{3})$` or similar allowing letter prefix in number part
2. **Document constraint decision** in ADR-001 with rationale for current vs future format

### Long-term Improvements:

1. Consider relaxing constraint to accept more descriptive codes (e.g., `GOV-R0001`)
2. Add rule priority/weighting fields for complex scenarios
3. Implement rule versioning support

---

## DATABASE STATE VERIFICATION

### All Phase 2B Tables Confirmed Ready:

| Table                          | Status   | Row Count       | Notes                  |
| ------------------------------ | -------- | --------------- | ---------------------- |
| `csmm_rules`                   | ✅ Ready | 13 rules seeded | Current task complete  |
| `csmm_event_domains`           | ✅ Ready | 3 rows          | Phase 2B migrated      |
| `governance_event_items`       | ✅ Ready | 1 row           | ADR-002 implemented    |
| `csmm_rules_evidence_items`    | ✅ Ready | 0 rows          | Empty table (expected) |
| `governance_event_assessments` | ✅ Ready | 0 rows          | Empty table (expected) |

### RabbitMQ Connection:

- Host: `192.168.68.106:5672`
- VHost: `ISIG_AgentGateway_v4`
- User: `isig_admin`
- Status: ✅ Connected (real connection, not mock)

### Supabase Connection:

- URL: `https://upqbjkgdiohyfoqzamkh.supabase.co`
- Database: `Orin`
- Project ID: `upqbjkgdiohyfoqzamkh`
- Status: ✅ Connected (service role key authenticated)

---

## CONSTRAINT DOCUMENTATION FOR FUTURE REFERENCE

### Current Constraint Definition:

```sql
CHECK (rule_code ~ '^[A-Z]{2}-[0-9]{4}$')
```

### Accepted Formats:

```
VA-0001  -- Valid (2 letters + dash + 4 digits)
AS-0005  -- Valid
DI-0013  -- Valid
ZZ-9999  -- Valid
AB-1234  -- Valid
XY-5678  -- Valid
```

### Rejected Formats:

```
GOV-R0001   -- Invalid (3 letters, has "R")
GO-R0001    -- Invalid (has "R" in number portion)
GV-R0001    -- Invalid (has "R" in number portion)
GOV-R001    -- Invalid (wrong digit count)
ABC-0001    -- Invalid (3 letters before dash)
```

---

## KEY DECISIONS & NOTES

### Why Keep Current Constraint for Now:

1. **Phase 2B is complete** - Database schema verified and populated
2. **Current format works** - Simple `XX-NNNN` format sufficient for integration testing
3. **Phase 3 migration can fix** - Can relax constraint in future with better naming
4. **No business requirement yet** - AgencyOS doesn't specify "GOV-R0001" format in requirements

### Migration File Status:

- Phase 2B migration (`database/schema_migrations_2026-11-30/002_csmm_rules.sql`) contains constraint definition
- Original migration had typo/format mismatch but production table matches original
- Phase 3 migration can correct this with better naming if desired

---

## FILES MODIFIED/CREATED

### Scripts:

- `python/scripts/seed_rules.py` - Updated with correct format and safe column access
- `sql/scripts/create_initial_rules.sql` - SQL seed script (for reference)

### Documents:

- `STATUS_REPORT_CSMM_RULES_SEEDING_2026-12-03.md` - This report

### Configuration:

- `.env` - Verified Supabase credentials, RabbitMQ settings
- No changes needed to existing files

---

## SIGNATURE

**Agent:** pi.gemma
**Model:** qwen/qwen3.5-9b via LM Studio
**Phase:** Phase 2B → Phase 2 Integration & Deployment
**Status:** ✅ Rule seeding complete, ready for ComplianceValidator testing

---

_Generated: December 3, 2026 at ~15:40 UTC_
