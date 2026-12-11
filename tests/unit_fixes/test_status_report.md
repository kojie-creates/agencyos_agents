# Unit Tests Status Report

Generated: 2026-12-08 12:08:18

## Summary

```
Python: 3.14.2
Working directory: C:/Users/felix/Desktop/workspace/agencyos_agents
Total tests passed: 10
Total tests failed: 2
Import errors: 1 (Intake Gate)
```

## Test Results

| Test | File | Status | Details |
|------|------|--------|---------|
| Evidence Store | `tests/unit/test_evidence_store.py` | ✅ PASS | 3/3 passed |
| State Service | `tests/unit/test_state_service.py` | ✅ PASS | 3/3 passed |
| Compliance Validator (partial) | `tests/unit/test_compliance_validator.py` | ⚠️ PARTIAL | 4/5 passed - 1 failed due to validation error |
| Intake Gate | `tests/unit/test_intake_gate.py` | ❌ IMPORT ERROR | Module not found: `src.services.intake_gate` |

## Failed Test Details

### Compliance Validator - test_successful_validation

**Error:** `ComplianceValidationError: Compliance violation detected. Violations found for 1 rules.`

The test expects validation to succeed with a properly formed payload, but the validator is detecting violations from database rules (dynamic governance rules). The mocked DB gateway returns empty list, but the validator still raises an exception on violations.

**Root cause:** Test uses mock DB gateway but validator checks dynamic rules that may have been pre-populated or test data doesn't match expected schema.

### Intake Gate - Import Error

**Error:** `ModuleNotFoundError: No module named 'src.services.intake_gate'`

The test imports from `src.services.intake_gate` but the actual file is named `intake_gate_entry.py`.

**Fix needed:** Either rename `intake_gate_entry.py` to `intake_gate.py`, or update import in test.

## Files Tested

- `tests/unit/test_evidence_store.py` - 3 tests, all passed
- `tests/unit/test_compliance_validator.py` - 5 tests, 4 passed, 1 failed  
- `tests/unit/test_state_service.py` - 3 tests, all passed
- `tests/unit/test_intake_gate.py` - Import error (0 tests run)

## Recommendations

1. **Fix Intake Gate import**: Rename file or update test import
2. **Fix Compliance Validator test**: Ensure mock DB gateway returns expected rules
3. **Run integration tests**: Test against live RabbitMQ broker with `test_rabbitmq_fixes.py`

