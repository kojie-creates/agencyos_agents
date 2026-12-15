#!/usr/bin/env python3
"""
WQ-059 — Unified Signal Validation Suite Runner

Runs all context _read_signal() test suites in one command.
Returns exit code 0 on full pass, non-zero on any failure or error.

Suites included:
  test_charged_moment        — charged-moment entry validation (5 scenarios)
  test_care_insight_boundary — care vs insight boundary (9 scenarios)
  test_false_positive_audit  — false-positive audit (18 scenarios)
  test_substring_audit       — token/cue substring audit (12 scenarios)

Usage:
  python run_signal_tests.py
"""

import sys
import unittest

# Ensure project root is on the path so test modules resolve correctly.
sys.path.insert(0, ".")

_SUITES = [
    "test_charged_moment",
    "test_care_insight_boundary",
    "test_false_positive_audit",
    "test_substring_audit",
]


def main() -> None:
    loader = unittest.TestLoader()
    combined = unittest.TestSuite()

    for module_name in _SUITES:
        try:
            suite = loader.loadTestsFromName(module_name)
            combined.addTests(suite)
        except Exception as exc:
            print(
                f"ERROR: could not load suite '{module_name}': {exc}", file=sys.stderr
            )
            sys.exit(1)

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(combined)

    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
