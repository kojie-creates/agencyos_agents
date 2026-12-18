"""Resolve committed conflict markers by keeping the HEAD side of each conflict.

Usage: python scripts/resolve_conflicts_head.py <file> [<file> ...]
Rewrites each file in place, keeping lines between '<<<<<<<' and '======='
(dropping the marker lines and everything from '=======' to '>>>>>>>').
"""
import sys

def resolve(path: str) -> int:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines(keepends=True)
    out = []
    state = "normal"  # normal | head | other
    removed = 0
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("<<<<<<<"):
            state = "head"
            removed += 1
        elif stripped.startswith("=======") and state == "head":
            state = "other"
            removed += 1
        elif stripped.startswith(">>>>>>>"):
            state = "normal"
            removed += 1
        elif state == "other":
            removed += 1  # discard non-HEAD side
        else:
            out.append(line)
    if removed:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.writelines(out)
    print(f"{path}: kept HEAD side, removed {removed} marker/other-side lines")
    return removed

if __name__ == "__main__":
    for p in sys.argv[1:]:
        resolve(p)