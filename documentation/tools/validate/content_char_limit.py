"""Validate post char counts against platform limits.

Exit codes:
  0 -- all posts within limits
  1 -- one or more posts exceed limit
  2 -- input error (file not found, parse failure)

Usage:
  python tools/validate/content_char_limit.py <draft_md_file>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

PLATFORM_LIMITS = {
    "LI": 1300,
    "LinkedIn": 1300,
    "X": 280,
    "Twitter": 280,
    "Twitter/X": 280,
    "Bluesky": 300,
}


def parse_posts(path: str) -> list[dict]:
    """Parse draft file into list of post dicts with platform, body, declared_char_count."""
    raw = Path(path).read_text(encoding="utf-8")
    # Split on ### Post markers
    sections = re.split(r"\n### Post\b", raw)
    posts = []
    for section in sections:
        if not section.strip():
            continue
        # Reconstruct the marker for consistent parsing
        section = "### Post" + section
        platform_m = re.search(r"^Platform:\s*(.+)$", section, re.MULTILINE)
        char_m = re.search(r"^Char count:\s*(\d+)\s*/\s*(\d+)", section, re.MULTILINE)
        body_m = re.search(r"^Body:\s*\|?\s*\n(.*?)(?=\n(?:CTA|Hashtags)|\n---|\Z)", section, re.DOTALL | re.MULTILINE)
        if not platform_m:
            continue
        platform = platform_m.group(1).strip()
        declared_count = int(char_m.group(1)) if char_m else None
        limit = PLATFORM_LIMITS.get(platform)
        if limit is None:
            print(f"UNKNOWN_PLATFORM: {platform!r}", file=sys.stderr)
            return []
        body_raw = body_m.group(1) if body_m else ""
        # Dedent: strip per-line indentation (markdown formatting)
        body = "\n".join(line.lstrip() for line in body_raw.split("\n")).strip()
        actual_chars = len(body)
        posts.append({
            "platform": platform,
            "declared_count": declared_count,
            "actual_chars": actual_chars,
            "limit": limit,
        })
    return posts


def validate(posts: list[dict]) -> int:
    """Return 0 if all within limits, 1 if any exceed."""
    exit_code = 0
    for i, p in enumerate(posts):
        label = f"Post {i + 1} ({p['platform']})"
        if p["actual_chars"] > p["limit"]:
            print(
                f"OVER_LIMIT: {label} — {p['actual_chars']} chars > {p['limit']} limit",
                file=sys.stderr,
            )
            exit_code = 1
        else:
            print(f"OK: {label} — {p['actual_chars']}/{p['limit']} chars")
        if p["declared_count"] is not None and p["declared_count"] != p["actual_chars"]:
            print(
                f"MISMATCH: {label} — declared {p['declared_count']} != actual {p['actual_chars']}",
                file=sys.stderr,
            )
            exit_code = 1
    return exit_code


def main() -> None:
    if len(sys.argv) != 2:
        print("USAGE: python tools/validate/content_char_limit.py <draft_md_file>", file=sys.stderr)
        sys.exit(2)
    posts = parse_posts(sys.argv[1])
    if not posts:
        print("PARSE_ERROR: no posts found in file", file=sys.stderr)
        sys.exit(2)
    sys.exit(validate(posts))


if __name__ == "__main__":
    main()
