"""
Vocabulary Firewall Scanner — WQ-UNI-350.

Scans the repository for banned vocabulary terms sourced from the
dispatch-layer derivation record (project_dispatch_layer_derivation.md).

Usage:
    python tools/firewall_scan.py [--path <scope>] [--terms <override-file>]

Exit codes:
    0 — PASS (no violations found)
    1 — violations found (printed as path:line:term, one per line)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Iterator

# ---------------------------------------------------------------------------
# Default banned terms sourced from vocabulary firewall section of
# knowledge/wiki/raw/memory_snapshot_2026-04-20/project_dispatch_layer_derivation.md
# ---------------------------------------------------------------------------

DEFAULT_BANNED_TERMS: list[str] = [
    "Ontology Manager",
    "Persistent Constraint Store",
    "admission layer",
    "admission gate",
    "deterministic execution boundary",
    "reduces what the system is allowed to become",
    "upstream formation and persistence",
]

# Excluded directory/file patterns
EXCLUDED_DIRS: set[str] = {".git", "__pycache__"}
EXCLUDED_SUFFIXES: set[str] = {".pyc"}

# Binary file suffixes to skip
BINARY_SUFFIXES: set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf",
    ".zip", ".tar", ".gz", ".whl", ".egg", ".db",
    ".sqlite", ".sqlite3", ".lock", ".bin",
}


def load_terms_from_file(path: Path) -> list[str]:
    """Load banned terms from a JSON or plain-text override file."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        data = json.loads(text)
        if isinstance(data, list):
            return [str(t) for t in data]
        raise ValueError(f"JSON terms file must be a list, got: {type(data)}")
    # Plain text: one term per non-empty line
    return [line.strip() for line in text.splitlines() if line.strip()]


def _is_excluded(file_path: Path, root: Path) -> bool:
    """Return True if a file should be skipped."""
    if file_path.suffix in BINARY_SUFFIXES:
        return True
    if file_path.suffix in EXCLUDED_SUFFIXES:
        return True
    try:
        relative = file_path.relative_to(root)
    except ValueError:
        return False
    for part in relative.parts:
        if part in EXCLUDED_DIRS:
            return True
    return False


def iter_files(root: Path) -> Iterator[Path]:
    """Yield all candidate files under root, respecting exclusions."""
    for path in root.rglob("*"):
        if path.is_file() and not _is_excluded(path, root):
            yield path


def scan_file(file_path: Path, patterns: list[tuple[str, re.Pattern]]) -> list[tuple[int, str]]:
    """
    Scan a single file for banned term violations.

    Returns a list of (line_number, term) tuples for each violation.
    """
    try:
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    violations: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for term, pattern in patterns:
            if pattern.search(line):
                violations.append((lineno, term))
    return violations


def build_patterns(terms: list[str]) -> list[tuple[str, re.Pattern]]:
    """Compile case-insensitive regex patterns for each banned term."""
    return [(term, re.compile(re.escape(term), re.IGNORECASE)) for term in terms]


def scan(root: Path, terms: list[str]) -> list[str]:
    """
    Scan root directory for banned terms.

    Returns a list of violation strings formatted as path:line:term.
    """
    patterns = build_patterns(terms)
    violations: list[str] = []

    for file_path in sorted(iter_files(root)):
        file_violations = scan_file(file_path, patterns)
        for lineno, term in file_violations:
            try:
                rel = file_path.relative_to(root)
            except ValueError:
                rel = file_path
            violations.append(f"{rel}:{lineno}:{term}")

    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scan repository for banned vocabulary terms (vocabulary firewall)."
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=Path("."),
        help="Root path to scan (default: current directory).",
    )
    parser.add_argument(
        "--terms",
        type=Path,
        default=None,
        help="Override banned terms file (JSON list or plain text, one term per line).",
    )
    args = parser.parse_args(argv)

    root = args.path.resolve()
    if not root.exists():
        print(f"ERROR: path does not exist: {root}", file=sys.stderr)
        return 2

    if args.terms:
        terms = load_terms_from_file(args.terms)
    else:
        terms = DEFAULT_BANNED_TERMS

    violations = scan(root, terms)

    if violations:
        for v in violations:
            print(v)
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
