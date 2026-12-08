"""WQ-UNI-3154 — Incident canonical-writer lint (error-mode after WQ-UNI-3157).

Enforces the architecture decision in
knowledge/docs/architecture/incident_pipeline_canonical_2026-05-02.md:

  1. WQ-UNI-110 IncidentRecord (runtime/compliance/incident_response/schema.py)
     is the canonical incident record.
  2. WQ-275 IncidentRecord (runtime/incident/schema.py) is a projection-only
     shape. It MUST be constructed only inside:
       - runtime/incident/classifier.py
       - runtime/incident/projection.py
  3. ControlViolationRecord constructors in production code MUST also reference
     `canonical_incident_emit` or import IncidentResponseEngine — i.e. the
     auto-promote path is wired.

Exit policy: WQ-UNI-3157 ratcheted lint to error-mode (exit 1 on findings).
Run: ``python tools/lint/incident_canonical_writer_lint.py``
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Files allowed to construct V275 IncidentRecord directly.
V275_CONSTRUCTOR_ALLOWLIST = {
    "runtime/incident/classifier.py",
    "runtime/incident/projection.py",
}

# A V275 IncidentRecord constructor is identified by an `IncidentRecord(...)` call
# whose call site uses the `escalation_action=` kwarg (V275-specific).
V275_CTOR_PATTERN = re.compile(r"IncidentRecord\s*\([^)]*escalation_action\s*=", re.MULTILINE | re.DOTALL)

# A ControlViolationRecord constructor is any literal `ControlViolationRecord(`.
CV_CTOR_PATTERN = re.compile(r"ControlViolationRecord\s*\(")

# Tokens whose presence in the same file proves the canonical-promote path is
# wired or that the file is itself the canonical writer module.
CV_PROMOTE_TOKENS = (
    "canonical_incident_emit",
    "IncidentResponseEngine",
    # The CV writer module defines the helper; allow it to define ControlViolationRecord.
    "def canonical_incident_emit",
)

# Roots scanned. Tests + handoffs + docs are out of scope.
SCAN_ROOTS = ("runtime/", "tools/", "dashboard/")
SKIP_DIR_TOKENS = ("__pycache__", ".git", "node_modules", "tests", "test_", "/tests/")

# The lint module itself contains the V275 ctor regex literal
# `IncidentRecord(...escalation_action=` and would otherwise self-flag.
SELF_PATH = "tools/lint/incident_canonical_writer_lint.py"


def _iter_python_files() -> list[Path]:
    out: list[Path] = []
    for root in SCAN_ROOTS:
        base = REPO_ROOT / root
        if not base.is_dir():
            continue
        for p in base.rglob("*.py"):
            rel = p.relative_to(REPO_ROOT).as_posix()
            if any(tok in rel for tok in SKIP_DIR_TOKENS):
                continue
            out.append(p)
    return out


def _scan(path: Path) -> list[str]:
    rel = path.relative_to(REPO_ROOT).as_posix()
    if rel == SELF_PATH:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []

    findings: list[str] = []

    # Rule 1: V275 IncidentRecord(...) outside allowlist.
    if V275_CTOR_PATTERN.search(text) and rel not in V275_CONSTRUCTOR_ALLOWLIST:
        findings.append(
            f"WARN {rel}: constructs V275 IncidentRecord (escalation_action=...) outside "
            f"{sorted(V275_CONSTRUCTOR_ALLOWLIST)}. Use canonical V110 + project_canonical_to_v275()."
        )

    # Rule 2: ControlViolationRecord(...) without canonical-promote signal.
    if CV_CTOR_PATTERN.search(text) and not any(tok in text for tok in CV_PROMOTE_TOKENS):
        # Allow the schema/test integration files inside incident_response.
        findings.append(
            f"WARN {rel}: constructs ControlViolationRecord without canonical_incident_emit/"
            f"IncidentResponseEngine reference. Wire WQ-UNI-3154 auto-promote path."
        )

    return findings


def main() -> int:
    findings: list[str] = []
    for path in _iter_python_files():
        findings.extend(_scan(path))

    if findings:
        # WQ-UNI-3157: ratcheted to error-mode. Each finding is now a hard fail.
        print(f"[incident-canonical-lint] {len(findings)} finding(s):")
        for f in findings:
            # Replace the historical "WARN " prefix with "ERROR " in error-mode
            # output to make CI logs unambiguous.
            print(f.replace("WARN ", "ERROR ", 1))
        return 1
    print("[incident-canonical-lint] clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
