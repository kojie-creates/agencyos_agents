#!/usr/bin/env python3
"""Detect contradictions in lifecycle final reports.

This gate focuses on machine-checkable report drift, especially summaries that
claim no bypass while also documenting an evidence-gate bypass token.

Usage:
    python tools/validate/report_contradictions.py team/handoffs/WQ-UNI-XXXX_final_report.md
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


BYPASS_TOKEN_PATTERNS = (
    r"\bLIFECYCLE_EVIDENCE_GATE_ENFORCE\s*=\s*0\b",
    r"\bORIN_HANDOFF_CLOSURE_ENFORCE\s*=\s*0\b",
)

NO_BYPASS_PATTERNS = (
    r"\bno\s+(?:lifecycle\s+evidence\s+)?bypass(?:es| flags?)?\b",
    r"\bno\s+evidence-gate\s+bypass\b",
    r"\bno\s+bypass\s+flags?\s+(?:used|set)\b",
    r"\bbypass_used:\s*false\b",
)


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    issues: list[str]


def _field_value(text: str, field: str) -> str | None:
    pattern = rf"^\s*{re.escape(field)}\s*:\s*(.*?)\s*$"
    match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def _contains_any(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in patterns)


def validate_report_text(text: str) -> ValidationResult:
    issues: list[str] = []
    bypass_used = _field_value(text, "bypass_used")
    bypass_detail = _field_value(text, "bypass_detail")
    has_bypass_token = _contains_any(BYPASS_TOKEN_PATTERNS, text)
    has_no_bypass_claim = _contains_any(NO_BYPASS_PATTERNS, text)

    if bypass_used is None:
        issues.append("missing required machine-readable field: bypass_used")
    else:
        normalized = bypass_used.lower()
        if normalized not in {"true", "false"}:
            issues.append("bypass_used must be true or false")
        if normalized == "false" and has_bypass_token:
            issues.append("bypass_used:false contradicts bypass token in report")
        if normalized == "true":
            if not bypass_detail or bypass_detail.lower() in {"none", "n/a", "false"}:
                issues.append("bypass_used:true requires a non-empty bypass_detail")

    if has_no_bypass_claim and has_bypass_token:
        issues.append("no-bypass claim contradicts bypass token in report")

    return ValidationResult(ok=not issues, issues=issues)


def read_report_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", help="Lifecycle final report path")
    args = parser.parse_args(argv)

    path = Path(args.report)
    if not path.exists():
        print(f"[report-contradictions] FAIL: report not found: {path}")
        return 1

    result = validate_report_text(read_report_text(path))
    if result.ok:
        print("[report-contradictions] PASS")
        return 0

    print("[report-contradictions] FAIL")
    for issue in result.issues:
        print(f"  - {issue}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
