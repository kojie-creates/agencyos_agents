#!/usr/bin/env python3
"""Gate: Engineering stage entry. Ensures handoff packet is complete.

Handles both yaml role_handoff_schema and markdown architect design doc formats.

WQ-UNI-3495: When the handoff file appears to be an engineering implementation
report (contains files_created_or_modified), also validates evidence blocks
required by engineering.md output format (REQ-3495-001).
"""
import sys
import re
from pathlib import Path

try:  # works as `python tools/validate/handoff_complete.py` and as a package import
    from tools.validate.ticket_id import TICKET_ID_PATTERN
except ImportError:
    from ticket_id import TICKET_ID_PATTERN

YAML_FIELDS = [
    ("signal", "signal:"),
    ("primary_owner", "primary_owner:"),
    ("task_goal", "task_goal:"),
    ("inputs", "inputs:"),
    ("constraints", "constraints:"),
    ("excluded_scope_field", "excluded_scope:"),
    ("stop_condition", "stop_condition:"),
    ("handoff_to", "handoff_to:"),
]

MARKDOWN_CHECKS = [
    ("wq_id", TICKET_ID_PATTERN),
    ("goal", r"Stop condition|## Task|task_goal:"),
    ("scope_boundary", r"does NOT do|explicitly NOT|Not building|excluded_scope:"),
    ("outputs", r"File:line targets|Target table|Target table|inputs:"),
    ("stop_condition", r"## \d+\. Stop condition|Stop condition|stop_condition:"),
    ("routing", r"## \d+\. Routing|## Routing|handoff_to:"),
    ("file_targets", r"File:line targets|Target table|absolute file:"),
]

def check_yaml(content):
    all_pass = True
    for name, field in YAML_FIELDS:
        if field not in content:
            print(f"  FAIL: missing '{field}'")
            all_pass = False
    scope_match = re.search(r"excluded_scope:\s*\n(\s*- (.+))", content)
    if not scope_match:
        print("  FAIL: excluded_scope declared but no items listed")
        all_pass = False
    return all_pass

def check_markdown(content):
    all_pass = True
    for name, pattern in MARKDOWN_CHECKS:
        if not re.search(pattern, content, re.IGNORECASE):
            print(f"  FAIL: no {name} found (looking for: {pattern})")
            all_pass = False
    return all_pass

def _check_engineering_evidence(content: str, file_path: str) -> bool:
    """WQ-UNI-3495 (REQ-3495-001): validate engineering implementation report
    has required evidence blocks per engineering.md output format.

    Only activates when the file contains files_created_or_modified
    (i.e., is an engineering implementation report, not an architect design).
    Returns True if check is not applicable (not an engineering report).
    """
    if "files_created_or_modified" not in content:
        return True  # not an engineering report; skip

    all_pass = True

    # test_evidence block with verbatim summary line
    if "test_evidence" not in content and "test evidence" not in content.lower():
        print("  FAIL: implementation report missing test_evidence block (engineering.md output format)")
        all_pass = False
    else:
        summary_pattern = r"\b\d+\s+passed(?:\s+in\s+[\d.]+s)?"
        if not re.search(summary_pattern, content):
            print("  FAIL: no pytest/vitest summary line (e.g. '26 passed in 32.72s') — may be fabricated")
            all_pass = False

    # coverage evidence
    if "coverage" not in content.lower():
        print("  FAIL: implementation report missing coverage block (engineering.md output format)")
        all_pass = False

    # gate_results block
    if "gate_results" not in content:
        print("  FAIL: implementation report missing gate_results block (engineering.md output format)")
        all_pass = False

    if all_pass:
        print("  PASS: engineering evidence blocks present and well-formed")
    return all_pass


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    if not path:
        print("FAIL: No handoff file provided")
        sys.exit(1)

    # If the path doesn't exist, check if it's relative to repo root
    file_path = Path(path)
    if not file_path.is_absolute() and not file_path.exists():
        repo_root = Path(__file__).resolve().parents[2]
        file_path = repo_root / path
    if not file_path.exists():
        print(f"FAIL: handoff file not found: {path}")
        sys.exit(1)

    content = file_path.read_text(encoding="utf-8", errors="replace")

    # Detect format: yaml packet has signal: field, markdown has ## headings
    is_yaml = "signal:" in content
    is_markdown = bool(re.search(r"^##\s+\d", content, re.MULTILINE))

    if is_yaml:
        all_pass = check_yaml(content)
    elif is_markdown:
        print("  (detected markdown architect design format)")
        all_pass = check_markdown(content)
    else:
        # Fallback: check common minimum
        all_pass = check_markdown(content)

    # WQ-UNI-3495: engineering evidence block validation
    ev_pass = _check_engineering_evidence(content, path)
    all_pass = all_pass and ev_pass

    if all_pass:
        print("Gate PASS: handoff packet complete")
        sys.exit(0)
    else:
        print("Gate FAIL: handoff packet incomplete")
        sys.exit(2)

if __name__ == "__main__":
    main()
