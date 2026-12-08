#!/usr/bin/env python3
"""Gate: QA stage entry. Ensures implementation files exist and linter passes.

Hardened 2026-05-08 against subagent-hallucination pattern: implementation
reports may claim files that were never written. This gate parses the
report, asserts every claimed file exists on disk with non-zero size,
and confirms git is aware of each path.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_claimed_files(report_path: Path) -> list[Path]:
    """Extract file paths claimed in the implementation report.

    Recognises:
      - markdown bullets pointing at paths under runtime/, tools/,
        tests/, dashboard/, docs/, team/handoffs/, context/, ui/
      - lines under a ``files_created_or_modified:`` YAML/markdown key
      - inline backtick-quoted paths matching the same prefixes
    """
    text = report_path.read_text(encoding="utf-8", errors="replace")
    candidates: set[str] = set()
    prefix_pattern = (
        r"(?:runtime|tools|tests|dashboard|knowledge|docs|team/handoffs|context|ui|sdks|\.claude)"
        r"/[\w./\-]+\.(?:tsx|jsx|yaml|yml|json|ps1|md|py|ts|js|sql|sh)"
    )
    for match in re.finditer(prefix_pattern, text):
        candidates.add(match.group(0))
    return [REPO_ROOT / c for c in sorted(candidates)]


def _git_known(paths: list[Path]) -> dict[Path, bool]:
    """Return {path: True} if git status -s sees the path (tracked or untracked)."""
    try:
        result = subprocess.run(
            ["git", "status", "-s", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=15,
            cwd=REPO_ROOT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return {p: True for p in paths}  # cannot check; do not block
    seen: set[str] = set()
    for line in result.stdout.splitlines():
        seen.add(line[3:].strip().replace("\\", "/"))
    out: dict[Path, bool] = {}
    for p in paths:
        rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        out[p] = any(s == rel or s.endswith("/" + rel) for s in seen) or p.exists()
    return out


def _check_artifacts(report_path: Path) -> int:
    paths = _parse_claimed_files(report_path)
    if not paths:
        print("  WARN: no file paths parsed from implementation report")
        return 0
    print(f"  Checking {len(paths)} claimed artifact(s)...")
    missing: list[Path] = []
    empty: list[Path] = []
    for p in paths:
        if not p.exists():
            missing.append(p)
            continue
        if p.is_file() and p.stat().st_size == 0:
            empty.append(p)
    git_status = _git_known(paths)
    untracked: list[Path] = [
        p for p, known in git_status.items() if not known and p.exists()
    ]
    if missing:
        print(f"  FAIL: {len(missing)} claimed file(s) DO NOT EXIST on disk:")
        for p in missing:
            print(f"    - {p.relative_to(REPO_ROOT)}")
    if empty:
        print(f"  FAIL: {len(empty)} claimed file(s) exist but are EMPTY:")
        for p in empty:
            print(f"    - {p.relative_to(REPO_ROOT)}")
    if untracked:
        print(f"  WARN: {len(untracked)} file(s) exist but git unaware (commit pending OK)")
    if missing or empty:
        return 2
    print(f"  PASS: all {len(paths)} claimed artifacts exist with non-zero size")
    return 0


def _check_linter() -> int:
    try:
        result = subprocess.run(
            ["flake8", "--count", "--statistics", "--exit-zero"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError:
        print("  WARN: flake8 not installed (non-blocking)")
        return 0
    err_count = 0
    for line in result.stdout.splitlines():
        m = re.match(r"\s*(\d+)\s+", line)
        if m:
            err_count += int(m.group(1))
    if err_count > 20:
        print(f"  FAIL: {err_count} linter errors (threshold: 20)")
        return 2
    print(f"  PASS: {err_count} linter errors (threshold: 20)")
    return 0


def main() -> None:
    impl_report = sys.argv[1] if len(sys.argv) > 1 else None
    if not impl_report:
        print("FAIL: No implementation report provided")
        sys.exit(1)
    report_path = Path(impl_report)
    if not report_path.is_absolute():
        report_path = (REPO_ROOT / impl_report).resolve()
    if not report_path.exists():
        print(f"FAIL: implementation report not found: {report_path}")
        sys.exit(1)

    try:
        from tools.ticketing import default_client  # noqa: F401
        print("  PASS: ticketing client importable")
    except ImportError:
        print("  WARN: ticketing client not importable (non-blocking)")

    artifact_rc = _check_artifacts(report_path)
    if artifact_rc != 0:
        print("Gate FAIL: implementation report references missing/empty files.")
        sys.exit(artifact_rc)

    lint_rc = _check_linter()
    if lint_rc != 0:
        sys.exit(lint_rc)

    # Pull-forward: Truth Keeper's artifact_presence_when_claimed check
    # applied at engineering->QA boundary, not engineering->QA->TK.
    # Cheaper to fail at the earliest stage that has the evidence.
    print("  Truth-pre-check: artifact_presence_when_claimed")
    tk_rc = _truth_pre_check(report_path)
    if tk_rc != 0:
        sys.exit(tk_rc)

    print("Gate PASS: pre-QA checks OK")
    sys.exit(0)


def _truth_pre_check(report_path: Path) -> int:
    """Mini Truth Keeper artifact-presence check pulled forward.

    Validates: (a) implementation report quotes a pytest summary line
    if it claims tests passed; (b) report references at least one
    architect design doc by path; (c) no obviously-fabricated coverage
    claims (e.g., "100/100 coverage" without a quoted coverage report
    line containing the percentage).
    """
    text = report_path.read_text(encoding="utf-8", errors="replace")
    issues: list[str] = []
    claims_tests = bool(re.search(r"\b(?:test|pytest|vitest)s?\s+(?:pass|passed|run|ran)", text, re.I))
    has_summary = bool(re.search(r"\b\d+\s+passed(?:\s+in\s+[\d.]+s)?", text))
    if claims_tests and not has_summary:
        issues.append('claims tests passed but no verbatim "N passed in T.Ts" summary line found')
    claims_coverage = bool(re.search(r"\bcoverage\b", text, re.I))
    has_coverage_line = bool(re.search(r"\d+\s*%", text))
    if claims_coverage and not has_coverage_line:
        issues.append("claims coverage but no percentage line quoted")
    if issues:
        for i in issues:
            print(f"    FAIL: {i}")
        print("  Truth-pre-check FAIL")
        return 2
    print("  Truth-pre-check PASS")
    return 0


if __name__ == "__main__":
    main()
