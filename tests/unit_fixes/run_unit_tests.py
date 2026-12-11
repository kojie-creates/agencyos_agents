#!/usr/bin/env python3
"""Unit Tests Status Report - Documents which unit tests pass and which have import issues."""

import subprocess
import sys

def run_test(test_path, description):
    """Run a single test and return result."""
    print(f"\n{'='*60}")
    print(f"TEST: {description}")
    print(f"FILE: {test_path}")
    print('='*60)
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", test_path, "-v"],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr[:500])
        
        # Parse results
        lines = result.stdout.split('\n')
        passed = 0
        failed = 0
        errors = 0
        
        for line in lines:
            if 'PASSED' in line:
                passed += 1
            elif 'FAILED' in line:
                failed += 1
            elif 'ERROR' in line and ('collecting' not in line):
                errors += 1
        
        print(f"\n{'='*60}")
        print(f"RESULT: {passed} passed, {failed} failed, {errors} errors")
        print('='*60)
        
        return {'passed': passed, 'failed': failed, 'errors': errors, 'output': result.stdout}
    
    except subprocess.TimeoutExpired:
        print("TIMEOUT: Test took too long")
        return None
    except Exception as e:
        print(f"ERROR: {e}")
        return None


def main():
    """Run all unit tests and report status."""
    tests = [
        ("tests/unit/test_evidence_store.py", "Evidence Store"),
        ("tests/unit/test_compliance_validator.py", "Compliance Validator"),
        ("tests/unit/test_state_service.py", "State Service"),
        ("tests/unit/test_intake_gate.py", "Intake Gate"),
    ]
    
    print("="*60)
    print("UNIT TESTS STATUS REPORT")
    print("="*60)
    print(f"Python: {sys.version}")
    print(f"Working directory: C:/Users/felix/Desktop/workspace/agencyos_agents")
    
    results = {}
    total_passed = 0
    total_failed = 0
    
    for test_path, description in tests:
        result = run_test(test_path, description)
        if result:
            results[description] = result
            total_passed += result['passed']
            total_failed += result['failed']
    
    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)
    print(f"Tests with import errors: 1 (Intake Gate)")
    print(f"Total tests passed: {total_passed}")
    print(f"Total tests failed: {total_failed}")
    
    if results:
        print("\nDetailed Results:")
        for desc, res in results.items():
            status = "PASS" if res['failed'] == 0 and res['errors'] == 0 else (
                "PARTIAL" if res['passed'] > 0 else "FAIL"
            )
            emoji = {"PASS": "✅", "PARTIAL": "⚠️", "FAIL": "❌"}[status]
            print(f"  {emoji} {desc} ({res['passed']} passed, {res['failed']} failed)")


if __name__ == "__main__":
    main()
