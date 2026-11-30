#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

SPRAWL_PATTERNS = (
    r"\bcreate\s+(?:a\s+|one\s+|two\s+|three\s+|\d+\s+)?(?:new\s+)?(?:follow[- ]?up|child)\s+tickets?\b",
    r"\bopen\s+(?:a\s+|one\s+|two\s+|three\s+|\d+\s+)?(?:new\s+)?(?:follow[- ]?up|child)\s+tickets?\b",
    r"\bsplit\s+(?:this\s+|the\s+)?ticket\s+into\b",
    r"\bclose\s+(?:the\s+)?parent\b",
    r"\bheld\s+open\s+as\s+parent\b",
    r"\bdeferred\s+follow[- ]?up\b",
)

REVIEW_ONLY_PATTERNS = (
    r"\bengineering\s+review\s+only\b",
    r"\bengineering\s+readiness\s+review\b",
    r"\bdo\s+not\s+implement\b",
    r"\bno\s+engineering\s+implementation\b",
)

ALLOWED_REVIEW_MARKERS = (
    "review-only: true",
    "architecture-only: true",
    "blocked: true",
)


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    issues: list[str]


def _has_split_approval(text: str) -> bool:
    lowered = text.lower()
    if "split_approval:" in lowered or "split approval:" in lowered:
        return True
    return bool(re.search(r"team/handoffs/[A-Z0-9_-]+_split_approval\.md", text, re.IGNORECASE))


def _contains_any(patterns: tuple[str, ...], text: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def _has_affirmative_sprawl(text: str) -> bool:
    for line in text.splitlines():
        lowered = line.strip().lower()
        if not lowered:
            continue
        if any(guard in lowered for guard in ("do not ", "don't ", "must not ", "forbid", "forbidden", "unless")):
            continue
        if _contains_any(SPRAWL_PATTERNS, line):
            return True
    return False


def _has_affirmative_review_only(text: str) -> bool:
    for line in text.splitlines():
        lowered = line.strip().lower()
        if not lowered:
            continue
        if lowered.startswith(("engineering review only", "engineering readiness review")):
            return True
        if any(guard in lowered for guard in ("forbidden", "unless", "do not ", "must not ")):
            continue
        if _contains_any(REVIEW_ONLY_PATTERNS, line):
            return True
    return False


def validate_text(text: str, *, expected_ticket: str | None = None) -> ValidationResult:
    issues: list[str] = []
    lowered = text.lower()

    if expected_ticket and expected_ticket not in text:
        issues.append(f"missing expected ticket id: {expected_ticket}")
    if "execution_mode: full" not in lowered:
        issues.append("missing execution_mode: full")
    if "current_ticket_only: true" not in lowered:
        issues.append("missing current_ticket_only: true")
    if "no_child_tickets_without_ps_approval: true" not in lowered:
        issues.append("missing no_child_tickets_without_ps_approval: true")
    if "stop_condition: closure_or_blocker_only" not in lowered:
        issues.append("missing stop_condition: closure_or_blocker_only")
    if "engineering" not in lowered or "implement feasible in-scope work" not in lowered:
        issues.append("Engineering implementation requirement missing")
    if "qa tester is required before closure" not in lowered:
        issues.append("QA Tester requirement missing")
    if "runtime truth keeper is required before closure" not in lowered:
        issues.append("Runtime Truth Keeper requirement missing")

    if _has_affirmative_sprawl(text) and not _has_split_approval(text):
        issues.append("ticket sprawl language found without Product Steward split approval")

    if _has_affirmative_review_only(text):
        has_allowed_marker = any(marker in lowered for marker in ALLOWED_REVIEW_MARKERS)
        if not has_allowed_marker:
            issues.append("Engineering review-only language found without review-only/architecture-only/blocked marker")

    return ValidationResult(ok=not issues, issues=issues)


def read_brief_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("Usage: validate_dispatch_brief.py <brief.md> [WQ-UNI-NNNN]")
        return 1

    path = Path(argv[0])
    if not path.is_absolute():
        path = (REPO_ROOT / path).resolve()
    if not path.exists():
        print(f"FAIL: brief not found: {path}")
        return 1

    expected_ticket = argv[1] if len(argv) > 1 else None
    result = validate_text(read_brief_text(path), expected_ticket=expected_ticket)
    if result.ok:
        print("[validate_dispatch_brief] PASS")
        return 0

    print("[validate_dispatch_brief] FAIL")
    for issue in result.issues:
        print(f"  - {issue}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
