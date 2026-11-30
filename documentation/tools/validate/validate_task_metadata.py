"""Validate task metadata evidence against the handoff evidence schema.

WQ-UNI-3494: Takes a JSON file with {from_stage, to_stage, evidence}
and validates all required fields per the transition schema in
``tools.ticketing.handoff_evidence_schema.EVIDENCE_SCHEMAS``.

Exit codes:
  0 -- complete (all required fields present)
  1 -- missing fields
  2 -- bad types
  3 -- bad values
  4 -- input error (file not found, invalid JSON, missing top-level keys)

Usage:
  python tools/validate/validate_task_metadata.py <json_file>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Ensure the project root is on sys.path so that `from tools.ticketing...`
# resolves regardless of the caller's working directory.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def _load_input(path: str) -> dict[str, Any]:
    """Load and validate the input JSON file structure.

    Returns the parsed dict or exits with code 4 on input error.
    """
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"INPUT_ERROR: file not found: {path}", file=sys.stderr)
        sys.exit(4)
    except OSError as exc:
        print(f"INPUT_ERROR: cannot read file: {path} -- {exc}", file=sys.stderr)
        sys.exit(4)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"INPUT_ERROR: invalid JSON: {exc}", file=sys.stderr)
        sys.exit(4)

    if not isinstance(data, dict):
        print("INPUT_ERROR: top-level JSON must be an object", file=sys.stderr)
        sys.exit(4)

    for key in ("from_stage", "to_stage", "evidence"):
        if key not in data:
            print(f"INPUT_ERROR: missing top-level key: {key!r}", file=sys.stderr)
            sys.exit(4)

    return data


def validate(data: dict[str, Any]) -> int:
    """Validate evidence against the transition schema.

    Returns exit code: 0=pass, 1=missing, 2=bad type, 3=bad value.
    """
    from_stage = data["from_stage"]
    to_stage = data["to_stage"]
    evidence = data["evidence"]

    # Type checks (exit code 2)
    if not isinstance(from_stage, str):
        print(f"BAD_TYPE: from_stage must be a string, got {type(from_stage).__name__}", file=sys.stderr)
        return 2
    if not isinstance(to_stage, str):
        print(f"BAD_TYPE: to_stage must be a string, got {type(to_stage).__name__}", file=sys.stderr)
        return 2
    if not isinstance(evidence, dict):
        print(f"BAD_TYPE: evidence must be an object, got {type(evidence).__name__}", file=sys.stderr)
        return 2

    # Import here so the module can be used for type/value checks without
    # coupling the import to the load phase.
    from tools.ticketing.handoff_evidence_schema import EVIDENCE_SCHEMAS

    schema = EVIDENCE_SCHEMAS.get((from_stage, to_stage))
    if schema is None:
        print(
            f"BAD_VALUE: no schema defined for transition "
            f"{from_stage!r} -> {to_stage!r}",
            file=sys.stderr,
        )
        return 3

    required = schema["required"]

    # Check for missing fields (exit code 1)
    missing = [k for k in required if evidence.get(k) is None]
    if missing:
        for field in missing:
            print(
                f"MISSING: {field} (required for {from_stage}->{to_stage})",
                file=sys.stderr,
            )
        return 1

    # Value checks for specific fields (exit code 3)
    if "tool_uses" in required:
        tool_uses = evidence["tool_uses"]
        if not isinstance(tool_uses, int):
            print(
                f"BAD_TYPE: tool_uses must be int, got {type(tool_uses).__name__}",
                file=sys.stderr,
            )
            return 2
        if tool_uses < 0:
            print(
                f"BAD_VALUE: tool_uses must be >= 0, got {tool_uses}",
                file=sys.stderr,
            )
            return 3

    return 0


def main() -> None:
    if len(sys.argv) != 2:
        print(
            "USAGE: python tools/validate/validate_task_metadata.py <json_file>",
            file=sys.stderr,
        )
        sys.exit(4)

    data = _load_input(sys.argv[1])
    exit_code = validate(data)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
