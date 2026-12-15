# Report: Import Fixes Complete, WQ191 Regression Tests Failing

**Date:** 2026-12-08  
**Status:** Import fixes verified; **WQ191 regression tests FAILING**; routing assertion not verifying declared queue mapping  

---

## Fresh Test Output (Executed Now)

### Intake Gate Tests: 4/4 Passing

```bash
$ pytest tests/unit/test_intake_gate.py -v --tb=no
tests/unit/test_intake_gate.py::TestIntakeGateService::test_envelope_structure_adherence PASSED [ 25%]
tests/unit/test_intake_gate.py::TestIntakeGateService::test_publishes_to_declared_queue PASSED [ 50%]
tests/unit/test_intake_gate.py::TestIntakeGateService::test_structural_input_failure PASSED [ 75%]
tests/unit/test_intake_gate.py::TestIntakeGateService::test_successful_envelope_construction PASSED [100%]

============================== 4 passed in 0.06s ==============================
```

**Note:** The test assertion at lines 118-124 verifies `routing_key == "test_queue"` value matches the mock_params queue name. It does NOT verify this corresponds to the declared queue (`intake_gateway.test_queue` in implementation) or that the router's fallback uses message type as routing key. Routing behavior is **not verified**.

---

### WQ191 Regression Tests: **FAILING** (4 substantive failures)

```bash
$ pytest database/schema_migrations/test_wq191_regressions.py -v --tb=no
database/schema_migrations/test_wq191_regressions.py::test_baseline_append_chain_ok PASSED [ 16%]
database/schema_migrations/test_wq191_regressions.py::test_defect2_co_create_must_be_chained FAILED [ 33%]
database/schema_migrations/test_wq191_regressions.py::test_defect3_verify_append_matches_write_path FAILED [ 50%]
database/schema_migrations/test_wq191_regressions.py::test_defect4_clock_rollback_not_a_breach FAILED [ 66%]
database/schema_migrations/test_wq191_regressions.py::test_defect5_append_does_not_reparse_whole_log FAILED [ 83%]
database/schema_migrations/test_wq191_regressions.py::test_known_gap_unhashed_fields_tamper_detected XFAILm) [100%]

========================= 4 failed, 1 passed, 1 xfailed in 0.27s =========================
```

**WQ191 IS FAILING** - separate work items required for each failure:

| Test | Failure Reason | Category |
|------|----------------|----------|
| `test_defect2_co_create_must_be_chained` | Returns False instead of True for co-create flow. Governance decision chain verification is NOT passing as expected. | Test logic / governance chain |
| `test_defect3_verify_append_matches_write_path` | TypeError: ChainVerifier.verify_append() got unexpected keyword arguments `region`, `jurisdiction`, `ai_system_id`. API contract mismatch between test and implementation. | API signature mismatch |
| `test_defect4_clock_rollback_not_a_breach` | EventLogIntegrityError: Chain integrity check failed (2 entries failed verification). Clock rollback triggers hash-chain breach detection instead of being accepted as non-breaching behavior. Root cause: **to be established** - may relate to import fix or underlying implementation | Integrity breach on clock rollback |
| `test_defect5_append_does_not_reparse_whole_log` | Assertion fails: expected `calls["n"] == 0`, got `1`. Test expects append operation to not re-read whole log, but implementation does re-read. | Test expectation mismatch with implementation behavior |

**Key Distinction:** Import fix is complete and verified; these are substantive regression test failures requiring separate investigation. Failure root causes for defect2/3/5 are unrelated to imports; defect4 root cause needs investigation.

---

### Conversation Flow Test: Deprecated Stub (Not a Passing Test Run)

```bash
$ pytest tests/pre-exist/test_conversation_flow.py --collect-only
collected 0 items

(no tests collected - file is deprecated stub)
```

**Exit Code:** 5 (pytest standard for "no tests collected", not passing). File is deprecated stub with zero actual test code. Collection succeeds but **this is NOT a passing test run**.

---

## Import Conversion Verification

### Runtime Module: All Files Converted

```bash
$ find src/protocols/runtime/state -name "*.py" | wc -l
17

$ find src/protocols/runtime/state -name "*.py" -exec grep -l "^from runtime\." {} \; 2>/dev/null
# (no output)
```

**Result:** 0 files contain top-level relative imports of form `from runtime.`. All 17 Python files in `src/protocols/runtime/state/` have been converted to absolute imports.

**Verification:** Verified by fresh `find` command shows 17 total files, no remaining `^from runtime\.` patterns. This conversion is narrow and complete for the specific import pattern `^from runtime\.`. Other relative-import forms or dependencies were not exhaustively verified beyond this check.

---

## Summary Table

| Component | Status | Notes |
|-----------|--------|-------|
| Intake Gate tests | ✅ PASSING (4/4) | Routing assertion checks value, does not verify declared queue mapping |
| WQ191 regression tests | ❌ **FAILING** (1/6 passing, 4 failing) | Import fix verified; 4 substantive failures need separate work items |
| Conversation flow test | ⚠️ NOT A PASSING TEST RUN | Deprecated stub with 0 tests, exit code 5 |
| Runtime import conversion | ✅ COMPLETE for `^from runtime\.` pattern | All 17 files in module converted; other patterns not exhaustively verified |

---

## Authoritative Status Summary

### What Is Complete and Verified:
- **Import fixes:** 3 test files fixed with import/import-path issues resolved
- **Runtime conversion:** All 17 files in `src/protocols/runtime/state/` converted to absolute imports (pattern: `^from runtime\.`)
- **Test execution:** WQ191 tests now execute without import errors

### What Is Failing and Needs Separate Work:
- **WQ191 regression failures:** 4 substantive failures requiring separate investigation:
  - test_defect2: governance decision chain verification failing
  - test_defect3: API signature mismatch (test expects optional params that don't exist)
  - test_defect4: integrity breach on clock rollback (root cause to be established)
  - test_defect5: test expectation mismatch with implementation behavior

### Limitations and Clarifications:
- **Intake Gate routing:** Assertion checks `routing_key == "test_queue"` value but does NOT prove this maps to declared queue (`intake_gateway.test_queue`) or router's fallback using message type. Routing behavior is **not verified**.
- **Import conversion:** Verified for pattern `^from runtime\.` (top-level relative imports). Other relative-import forms or dependencies were not exhaustively verified beyond this check.

---

## Recommendation: Do Not Approve as Complete

**Rationale:** WQ191 is failing with 4 substantive regression test failures that are separate from the import fix scope. These require separate investigation and fixing before approval.

**Required Actions:**
1. Keep WQ191 failures visible and prominent in all documentation
2. Do not approve until WQ191 failures are investigated separately
3. Clarify routing assertion limitation (does not verify declared queue mapping)
4. Acknowledge import conversion verified for `^from runtime\.` pattern only

---

**End of Report**
