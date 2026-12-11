"""WQ-UNI-3111 Step 0 — IP boundary lint (warn-mode).

Scans the repo for `from src.protocols.runtime.event` / `import runtime.event` and the same
for `runtime.prism` in Kojie-owned modules. Emits WARN lines for
non-allowlisted offenders. Exits 0 always (warn-only this pass).

Step 5 will flip exit policy to fail. Allowlist ratchets to empty by then.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ALLOWLIST_PATH = REPO_ROOT / "tools" / "lint" / "ip_boundary_allowlist.txt"

# Niti-owned roots — files inside these are exempt by definition.
NITI_ROOTS = (
    "runtime/event/",
    "runtime/prism/",
)

OFFENDER_PATTERNS = (
    re.compile(r"^\s*from\s+runtime\.event(\.|\s)"),
    re.compile(r"^\s*import\s+runtime\.event(\.|\s|$)"),
    re.compile(r"^\s*from\s+runtime\.prism(\.|\s)"),
    re.compile(r"^\s*import\s+runtime\.prism(\.|\s|$)"),
)


def _load_allowlist() -> set[str]:
    if not ALLOWLIST_PATH.is_file():
        return set()
    out = set()
    for line in ALLOWLIST_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.add(line.replace("\\", "/"))
    return out


def _is_niti_owned(rel_posix: str) -> bool:
    return any(rel_posix.startswith(r) for r in NITI_ROOTS)


def _scan_file(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return False
    for line in text.splitlines():
        for pat in OFFENDER_PATTERNS:
            if pat.match(line):
                return True
    return False


def main() -> int:
    allow = _load_allowlist()
    runtime_dir = REPO_ROOT / "runtime"
    warnings = []
    for path in runtime_dir.rglob("*.py"):
        rel_posix = path.relative_to(REPO_ROOT).as_posix()
        if _is_niti_owned(rel_posix):
            continue
        if rel_posix in allow:
            continue
        if _scan_file(path):
            warnings.append(rel_posix)
    for w in warnings:
        print(
            f"WARN ip_boundary: {w} imports runtime.event or runtime.prism (not allowlisted)"
        )
    if warnings:
        print(
            f"WARN ip_boundary: {len(warnings)} unallowlisted offenders detected (warn-mode; not failing)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
