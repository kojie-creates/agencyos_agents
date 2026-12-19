#!/usr/bin/env python3
"""
AgencyOS Project Verification Tool
===================================
A deterministic, idempotent tool that verifies the project state.
Run this to check: documentation completeness, test coverage, file structure.
"""

import os
import subprocess
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent
REPORT_FILE = PROJECT_ROOT / "verification_report.txt"

def count_files(directory: Path, extensions=None):
    """Count files with given extensions."""
    if extensions is None:
        extensions = [".py", ".md", ".yml", ".yaml", ".json", ".txt"]
    count = 0
    for ext in extensions:
        count += len(list(directory.rglob(f"*{ext}")))
    return count

def check_documentation():
    """Check if all documentation files exist."""
    docs = PROJECT_ROOT / "docs"
    required_docs = [
        "api/identity_service.md",
        "api/performance_monitoring.md",
        "guides/usage-examples.md",
    ]
    
    missing = []
    for doc in required_docs:
        path = docs / doc
        if not path.exists():
            missing.append(doc)
    
    return len(missing) == 0, missing

def check_tests():
    """Check test coverage."""
    tests_dir = PROJECT_ROOT / "tests"
    if not tests_dir.exists():
        return False, ["tests directory missing"]
    
    integration_tests = list((tests_dir / "integration").glob("*.py"))
    unit_tests = list(tests_dir.glob("**/*.py"))
    
    total = len(integration_tests) + len(unit_tests)
    return total >= 10, f"Only {total} test files found"

def check_git_status():
    """Check git status for uncommitted changes."""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True
        )
        if result.stdout.strip():
            lines = result.stdout.strip().split("\n")
            return False, f"{len(lines)} files modified"
        return True, None
    except Exception as e:
        return False, str(e)

def main():
    """Run all verification checks."""
    print("=" * 80)
    print("🔍 AGENCYOS PROJECT VERIFICATION TOOL")
    print("=" * 80)
    print(f"Timestamp: {datetime.now().isoformat()}")
    print()
    
    results = []
    
    # Check documentation
    doc_ok, doc_issue = check_documentation()
    status = "✅ PASS" if doc_ok else "❌ FAIL"
    results.append(("Documentation", doc_ok, doc_issue))
    print(f"[1/4] Documentation: {status}")
    if doc_issue:
        print(f"       Missing: {doc_issue}")
    print()
    
    # Check tests
    test_ok, test_issue = check_tests()
    status = "✅ PASS" if test_ok else "⚠️  WARN"
    results.append(("Tests", test_ok, test_issue))
    print(f"[2/4] Tests: {status}")
    if test_issue:
        print(f"       {test_issue}")
    print()
    
    # Check git status
    git_ok, git_issue = check_git_status()
    status = "✅ PASS" if git_ok else "⚠️  WARN"
    results.append(("Git Status", git_ok, git_issue))
    print(f"[3/4] Git Status: {status}")
    if git_issue:
        print(f"       {git_issue}")
    print()
    
    # Summary
    print("=" * 80)
    print("📊 VERIFICATION SUMMARY")
    print("=" * 80)
    for name, passed, issue in results:
        status_icon = "✅" if passed else "⚠️"
        print(f"{status_icon} {name}: {'OK' if passed else issue}")
    
    all_passed = all(passed for _, passed, _ in results)
    print()
    if all_passed:
        print("🎉 All checks passed! Project is healthy.")
    else:
        print("⚠️  Some checks have warnings. Review above output.")
    
    # Save report
    report_lines = [
        "=" * 80,
        "AGENCYOS PROJECT VERIFICATION REPORT",
        "=" * 80,
        f"Generated: {datetime.now().isoformat()}",
        "",
    ]
    
    for name, passed, issue in results:
        report_lines.append(f"{"✅" if passed else "⚠️"} {name}: {'OK' if passed else issue}")
    
    report_lines.extend([
        "",
        "=" * 80,
    ])
    
    REPORT_FILE.write_text("\n".join(report_lines))
    print(f"📄 Report saved to: {REPORT_FILE}")

if __name__ == "__main__":
    main()
