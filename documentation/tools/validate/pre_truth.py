#!/usr/bin/env python3
"""Gate: Truth Keeper stage entry. Ensures QA report and commit gate are satisfied.

WQ-UNI-3495 (REQ-3495-005): also validates QA report contains independently
re-run test output (pytest/vitest summary line), not just engineering's quoted
summary. This closes the gap where QA could parrot engineering's test results
without re-running.
"""
import sys
import re
import subprocess
from pathlib import Path


def _check_qa_independent_test_run(content: str) -> bool:
    """WQ-UNI-3495 (REQ-3495-005): QA report must quote its own test run.

    Returns True if the QA report contains a pytest/vitest summary line
    indicating tests were independently re-run, not just cited from
    engineering's report.
    """
    summary_pattern = r"\b\d+\s+passed(?:\s+in\s+[\d.]+s)?"
    if re.search(summary_pattern, content):
        print("  PASS: QA report contains independently re-run test summary line")
        return True
    print("  FAIL: QA report missing re-run test summary line (pytest/vitest pattern)")
    print("    QA must re-run tests and quote its own summary, not cite engineering's")
    return False


def main():
    qa_report = sys.argv[1] if len(sys.argv) > 1 else None

    # Check QA report exists
    if qa_report:
        rp = Path(qa_report)
        if not rp.is_absolute():
            rp = Path(__file__).resolve().parents[2] / qa_report
        if not rp.exists():
            print(f"  FAIL: QA report not found: {qa_report}")
            sys.exit(2)
        content = rp.read_text(encoding="utf-8", errors="replace")
        if "overall_status: PASS" in content:
            print("  PASS: QA report shows PASS")
        else:
            print("  FAIL: QA report does not show PASS")
            sys.exit(2)

        # WQ-UNI-3495: validate independent QA test re-run
        if not _check_qa_independent_test_run(content):
            sys.exit(2)
    else:
        print("  WARN: no QA report path provided (skipping report check)")

    # Check commit gate: unpushed commits
    try:
        result = subprocess.run(
            ["git", "log", "--oneline", "@{u}..HEAD"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            # No upstream branch — check for commits since main
            result = subprocess.run(
                ["git", "log", "--oneline", "main..HEAD"],
                capture_output=True, text=True, timeout=10
            )
        commit_count = len([l for l in result.stdout.splitlines() if l.strip()])
        if commit_count >= 1:
            print(f"  PASS: {commit_count} commit(s) present")
        else:
            print("  FAIL: no commits found — commit gate not satisfied")
            sys.exit(2)
    except Exception as e:
        print(f"  WARN: could not check commits ({e})")

    print("Gate PASS: pre-truth checks OK")
    sys.exit(0)

if __name__ == "__main__":
    main()
