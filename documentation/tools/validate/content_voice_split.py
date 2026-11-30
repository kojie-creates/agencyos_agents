"""Validate Kojie/Amelie voice split matches expected counts.

Exit codes:
  0 -- voice split matches
  1 -- voice split mismatch
  2 -- input error (file not found, parse failure, bad args)

Usage:
  python tools/validate/content_voice_split.py <draft_md_file> --kojie <n> --amelie <n>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


def parse_authors(path: str) -> list[str]:
    """Parse draft file and return ordered list of author names."""
    raw = Path(path).read_text(encoding="utf-8")
    sections = re.split(r"\n### Post\b", raw)
    authors = []
    for section in sections:
        if not section.strip():
            continue
        section = "### Post" + section
        author_m = re.search(r"^Author:\s*(.+)$", section, re.MULTILINE)
        if author_m:
            authors.append(author_m.group(1).strip())
    return authors


def validate(authors: list[str], expected_kojie: int, expected_amelie: int) -> int:
    """Return 0 if split matches, 1 if mismatch."""
    kojie_count = sum(1 for a in authors if a.lower() == "kojie")
    amelie_count = sum(1 for a in authors if a.lower() == "amelie")
    exit_code = 0
    if kojie_count != expected_kojie:
        print(
            f"VOICE_MISMATCH: expected {expected_kojie} Kojie posts, found {kojie_count}",
            file=sys.stderr,
        )
        exit_code = 1
    else:
        print(f"OK: Kojie posts = {kojie_count} (expected {expected_kojie})")
    if amelie_count != expected_amelie:
        print(
            f"VOICE_MISMATCH: expected {expected_amelie} Amelie posts, found {amelie_count}",
            file=sys.stderr,
        )
        exit_code = 1
    else:
        print(f"OK: Amelie posts = {amelie_count} (expected {expected_amelie})")
    # Also check ordering — Kojie (a), Amelie (b), Kojie (c), Amelie (d)
    expected_order = ["Kojie", "Amelie", "Kojie", "Amelie"]
    for i, (actual, expected) in enumerate(zip(authors, expected_order)):
        if actual.lower() != expected.lower():
            print(
                f"ORDER_MISMATCH: post {i + 1} — expected {expected}, got {actual}",
                file=sys.stderr,
            )
            exit_code = 1
    return exit_code


def main() -> None:
    args = sys.argv[1:]
    if len(args) < 5:
        print(
            "USAGE: python tools/validate/content_voice_split.py <draft_md_file> --kojie <n> --amelie <n>",
            file=sys.stderr,
        )
        sys.exit(2)
    path = args[0]
    expected_kojie = None
    expected_amelie = None
    i = 1
    while i < len(args):
        if args[i] == "--kojie":
            expected_kojie = int(args[i + 1]); i += 2
        elif args[i] == "--amelie":
            expected_amelie = int(args[i + 1]); i += 2
        else:
            i += 1
    if expected_kojie is None or expected_amelie is None:
        print("ERROR: --kojie and --amelie are both required", file=sys.stderr)
        sys.exit(2)
    authors = parse_authors(path)
    if not authors:
        print("PARSE_ERROR: no posts found in file", file=sys.stderr)
        sys.exit(2)
    sys.exit(validate(authors, expected_kojie, expected_amelie))


if __name__ == "__main__":
    main()
