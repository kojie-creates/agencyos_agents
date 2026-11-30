#!/usr/bin/env python3
"""Detect files written to main repo instead of isolated worktree.

Usage:
    python tools/validate/detect_worktree_path_leak.py <worktree_path> <claimed_files...>

Exit codes:
    0 — no leaks detected
    2 — leaks detected (files in main repo but missing from worktree)

Each leaked file leaks shows the fix command to move it into the worktree.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: detect_worktree_path_leak.py <worktree_path> <claimed_files...>", file=sys.stderr)
        return 1

    worktree_root = Path(sys.argv[1]).resolve()
    claimed_files = sys.argv[2:]

    if not worktree_root.exists():
        print(f"Worktree path does not exist: {worktree_root}", file=sys.stderr)
        return 1

    leaks: list[str] = []

    for path_str in claimed_files:
        # Normalise to relative path (strip repo root prefix if present)
        abs_candidate = Path(path_str)
        if abs_candidate.is_absolute():
            try:
                rel = abs_candidate.relative_to(REPO_ROOT)
            except ValueError:
                rel = abs_candidate
        else:
            rel = Path(path_str)

        main_path = REPO_ROOT / rel
        worktree_path = worktree_root / rel

        in_main = main_path.exists()
        in_worktree = worktree_path.exists()

        if in_main and not in_worktree:
            leaks.append(str(rel))
        elif in_main and in_worktree:
            # Check if content differs
            main_content = main_path.read_bytes()
            wt_content = worktree_path.read_bytes()
            if main_content != wt_content:
                leaks.append(f"{rel} (content differs between worktree and main)")

    if not leaks:
        print("No path leaks detected.")
        return 0

    print(f"ERROR: {len(leaks)} file(s) leaked to main repo (in main but missing/different in worktree):")
    for path in leaks:
        print(f"  {path}")
    print()
    print("Fix: copy each file to worktree and remove from main repo:")
    for path in leaks:
        rel_p = path.split(" ")[0]  # strip annotation
        print(f"  cp \"{REPO_ROOT / rel_p}\" \"{worktree_root / rel_p}\"")
        print(f"  rm \"{REPO_ROOT / rel_p}\"")
    print()
    print("Root cause: agent brief used absolute paths instead of relative paths.")
    print("Briefs MUST use relative paths so Write tool targets the worktree.")

    return 2


if __name__ == "__main__":
    sys.exit(main())
