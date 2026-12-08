#!/usr/bin/env python3
"""Gate: verify implementation report claims against filesystem reality.

Goes deeper than pre_qa.py:
  - Locates the architect design doc adjacent to the implementation report
    (same WQ-UNI-NNN ticket id, suffix _architect_design.md or
    _architect_to_engineering.md).
  - Extracts the deliverable list from the design.
  - Asserts every deliverable from the design is present in the
    implementation report's claimed-files block AND exists on disk.
  - Validates that test_evidence and coverage_evidence blocks (per
    updated engineering.md output format) are present and quote real
    summary lines.

Exit codes:
  0 — all checks pass
  2 — fabrication detected (missing files, missing evidence blocks,
      design deliverable not implemented)
  1 — usage error
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

try:  # works as `python tools/validate/verify_artifacts.py` and as a package import
    from tools.validate.ticket_id import extract_ticket_id
except ImportError:
    from ticket_id import extract_ticket_id

REPO_ROOT = Path(__file__).resolve().parents[2]


PATH_PATTERN = (
    r"(?:runtime|tools|tests|dashboard|knowledge|docs|team/handoffs|context|ui|sdks|\.claude)"
    r"/[\w./\-]+\.(?:tsx|jsx|yaml|yml|json|ps1|md|py|ts|js|sql|sh)"
)


def _ticket_id(report_path: Path) -> str | None:
    return extract_ticket_id(report_path.name)


def _find_design_doc(ticket_id: str) -> Path | None:
    handoff_dir = REPO_ROOT / "team" / "handoffs"
    if not handoff_dir.exists():
        return None
    for suffix in ("_architect_design.md", "_architect_to_engineering.md"):
        candidate = handoff_dir / f"{ticket_id}{suffix}"
        if candidate.exists():
            return candidate
    return None


def _extract_paths(text: str) -> set[str]:
    return {m.group(0).replace("\\", "/") for m in re.finditer(PATH_PATTERN, text)}


def _extract_deliverables_block(design_text: str) -> str | None:
    """Find a 'deliverables' section heading and return its body until
    the next heading. Returns None if no such section exists."""
    pattern = re.compile(
        r"(?:^|\n)#+\s*[^\n]*deliverables[^\n]*\n(.*?)(?=\n#+\s|\Z)",
        re.DOTALL | re.IGNORECASE,
    )
    m = pattern.search(design_text)
    return m.group(1) if m else None


def _check_design_coverage(report_text: str, design_path: Path) -> tuple[int, list[str], str]:
    """Every path inside the design's deliverables section must appear
    in the implementation report. Falls back to whole-doc scan with
    WARN severity if no deliverables block is found.
    """
    design_text = design_path.read_text(encoding="utf-8", errors="replace")
    deliverables_block = _extract_deliverables_block(design_text)
    if deliverables_block is not None:
        design_paths = _extract_paths(deliverables_block)
        severity = "FAIL"
    else:
        design_paths = _extract_paths(design_text)
        severity = "WARN"
    report_paths = _extract_paths(report_text)
    missing = sorted(design_paths - report_paths)
    if missing:
        return (2 if severity == "FAIL" else 0), missing, severity
    return 0, [], severity


def _check_evidence_blocks(report_text: str) -> tuple[int, list[str]]:
    """Validate the engineering.md output-format evidence requirements."""
    issues: list[str] = []
    if "test_evidence" not in report_text and "test evidence" not in report_text.lower():
        issues.append("missing test_evidence block (engineering.md output format)")
    if "coverage" not in report_text.lower():
        issues.append("missing coverage block (engineering.md output format)")
    summary_pattern = r"\b\d+\s+passed(?:\s+in\s+[\d.]+s)?"
    if not re.search(summary_pattern, report_text):
        issues.append(
            'no pytest/vitest summary line (e.g. "26 passed in 32.72s") - '
            "tests may be claimed but not actually run"
        )
    return (2 if issues else 0), issues


def _check_files_exist(report_text: str) -> tuple[int, list[str]]:
    paths = _extract_paths(report_text)
    missing: list[str] = []
    empty: list[str] = []
    for rel in sorted(paths):
        p = REPO_ROOT / rel
        if not p.exists():
            missing.append(rel)
            continue
        if p.is_file() and p.stat().st_size == 0:
            empty.append(rel)
    issues = []
    if missing:
        issues.append(f"{len(missing)} file(s) DO NOT EXIST: {missing[:5]}")
    if empty:
        issues.append(f"{len(empty)} file(s) EMPTY: {empty[:5]}")
    return (2 if issues else 0), issues


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: verify_artifacts.py <implementation_report.md>")
        sys.exit(1)
    report_path = Path(sys.argv[1])
    if not report_path.is_absolute():
        report_path = (REPO_ROOT / sys.argv[1]).resolve()
    if not report_path.exists():
        print(f"FAIL: implementation report not found: {report_path}")
        sys.exit(1)

    report_text = report_path.read_text(encoding="utf-8", errors="replace")
    ticket = _ticket_id(report_path)
    overall_rc = 0

    print(f"[verify_artifacts] Report: {report_path.relative_to(REPO_ROOT)}")
    print(f"[verify_artifacts] Ticket: {ticket or 'UNKNOWN'}")

    file_rc, file_issues = _check_files_exist(report_text)
    if file_issues:
        for i in file_issues:
            print(f"  FAIL: {i}")
        overall_rc = max(overall_rc, file_rc)
    else:
        print("  PASS: all claimed files exist with non-zero size")

    ev_rc, ev_issues = _check_evidence_blocks(report_text)
    if ev_issues:
        for i in ev_issues:
            print(f"  FAIL: {i}")
        overall_rc = max(overall_rc, ev_rc)
    else:
        print("  PASS: evidence blocks present and well-formed")

    if ticket:
        design = _find_design_doc(ticket)
        if design:
            dc_rc, dc_missing, severity = _check_design_coverage(report_text, design)
            if dc_missing:
                label = severity
                print(f"  {label}: {len(dc_missing)} design path(s) not in report ({severity}):")
                for m in dc_missing[:10]:
                    print(f"    - {m}")
                overall_rc = max(overall_rc, dc_rc)
            else:
                print(f"  PASS: all design deliverables ({design.name}) accounted for")
        else:
            print("  WARN: no architect design doc found - design coverage skipped")

    if overall_rc == 0:
        print("[verify_artifacts] PASS")
    else:
        print("[verify_artifacts] FAIL - fabrication or coverage gap detected")
    sys.exit(overall_rc)


if __name__ == "__main__":
    main()
