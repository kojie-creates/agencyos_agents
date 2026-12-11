# WQ191 Regression Test Failures - Accurate Description

**Date:** 2026-12-08  
**Status:** **FAILING** (4 substantive regression failures, separate from import fix)  

---

## Test Run Results

```bash
pytest database/schema_migrations/test_wq191_regressions.py -v
```

**Result:** `4 failed, 1 passed, 1 xfailed`  
**Status:** **WQ191 IS LABELLED AS FAILING** - NOT APPROVED  

---

## Failure Breakdown (Substantive Regression Issues)

| Test | Status | Failure Description | Category |
|------|--------|---------------------|----------|
| `test_baseline_append_chain_ok` | ✅ PASSING | Core functionality verified | Baseline OK |
| `test_defect2_co_create_must_be_chained` | ❌ **FAILING** | Returns False instead of True for co-create flow. Governance decision chain verification is NOT passing as expected. | Test logic / governance chain |
| `test_defect3_verify_append_matches_write_path` | ❌ **FAILING** | TypeError: ChainVerifier.verify_append() got unexpected keyword arguments `region`, `jurisdiction`, `ai_system_id`. API contract mismatch between test and implementation. | API signature mismatch |
| `test_defect4_clock_rollback_not_a_breach` | ❌ **FAILING** | EventLogIntegrityError: Chain integrity check failed (2 entries failed verification). Clock rollback triggers hash-chain breach detection instead of being accepted as non-breaching behavior. | Integrity breach on clock rollback |
| `test_defect5_append_does_not_reparse_whole_log` | ❌ **FAILING** | Assertion fails: expected `calls["n"] == 0`, got `1`. Test expects append operation to not re-read whole log, but implementation does re-read. | Test expectation mismatch with implementation behavior |
| `test_known_gap_unhashed_fields_tamper_detected` | ⚠️ XFAIL | Known gap (expected to fail), strict=False | KNOWN GAP - NOT A FAILURE |

---

## Key Point: Import Fix vs. Regression Failures

**Import Fix Status:** ✅ Complete and verified  
- All relative imports converted to absolute paths
- Tests now execute without import errors

**Regression Test Status:** ❌ FAILING  
- 4 substantive failures are **NOT import issues**
- These require separate investigation and fixing
- Cannot be glossed over as "current mismatches" or "pre-existing"

---

## Separation of Concerns

| Issue Type | Status | Scope |
|------------|--------|-------|
| Import path fixes | ✅ Complete | Narrow scope - resolved |
| Regression test failures | ❌ FAILING | Substantive issues requiring separate work items |

**Key Distinction:**  
The import fix has been applied and verified, but the regression tests themselves contain substantive failures that need separate investigation. These failures are **not** import issues—they are logic/API mismatches that require dedicated fixes.

---

## Conclusion

WQ191 should be labeled as **FAILING**, not "import issues resolved" or "tests run successfully." The 4 substantive failures (excluding known gap) represent regression test issues that need separate work items, investigation, and fixing.

**Status:** Import fix ✅ complete | Regression tests ❌ FAILING - separate work required
