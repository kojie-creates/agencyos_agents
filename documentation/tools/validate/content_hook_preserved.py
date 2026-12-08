"""Validate that canonical hooks are preserved exactly in draft posts.

Exit codes:
  0 -- all hooks match exactly
  1 -- one or more hooks do not match
  2 -- input error (file not found, parse failure)

Usage:
  python tools/validate/content_hook_preserved.py <draft_md_file>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# Per WQ-UNI-3225 brief — canonical hooks by post position
CANONICAL_HOOKS = [
    "Assessment without enforcement is paperwork.",
    "August 2, 2026. The EU AI Act starts asking whether your systems can actually enforce governance.",
    "See everything. Block nothing. Flip enforcement when ready.",
    "Governance outside the stack does not hold under pressure.",
]


def parse_hooks(path: str) -> list[str]:
    """Parse draft file and extract Hook values in order."""
    raw = Path(path).read_text(encoding="utf-8")
    sections = re.split(r"\n### Post\b", raw)
    hooks = []
    for section in sections:
        if not section.strip():
            continue
        section = "### Post" + section
        hook_m = re.search(r'^Hook \(exact, do not rephrase\):\s*"(.+)"$', section, re.MULTILINE)
        if hook_m:
            hooks.append(hook_m.group(1).strip())
    return hooks


def validate(hooks: list[str]) -> int:
    """Return 0 if all hooks match canonical, 1 if any mismatch."""
    exit_code = 0
    for i, (actual, expected) in enumerate(zip(hooks, CANONICAL_HOOKS)):
        label = f"Post {i + 1}"
        if actual == expected:
            print(f"OK: {label} hook preserved")
        else:
            print(f"HOOK_MISMATCH: {label}", file=sys.stderr)
            print(f"  Expected: {expected!r}", file=sys.stderr)
            print(f"  Got:      {actual!r}", file=sys.stderr)
            exit_code = 1
    if len(hooks) < len(CANONICAL_HOOKS):
        print(
            f"MISSING_HOOKS: expected {len(CANONICAL_HOOKS)} hooks, found {len(hooks)}",
            file=sys.stderr,
        )
        exit_code = 1
    return exit_code


def main() -> None:
    if len(sys.argv) != 2:
        print("USAGE: python tools/validate/content_hook_preserved.py <draft_md_file>", file=sys.stderr)
        sys.exit(2)
    hooks = parse_hooks(sys.argv[1])
    if not hooks:
        print("PARSE_ERROR: no hooks found in file", file=sys.stderr)
        sys.exit(2)
    sys.exit(validate(hooks))


if __name__ == "__main__":
    main()
