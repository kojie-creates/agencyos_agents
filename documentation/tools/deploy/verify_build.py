#!/usr/bin/env python3
"""Verify built runpack artifacts are structurally sound.

Usage:
    python tools/deploy/verify_build.py              # verify all runpacks
    python tools/deploy/verify_build.py --pack v1_claude_runpack  # single runpack

Exit codes:
    0 — all runpacks pass verification
    1 — one or more runpacks fail (missing files, empty files, missing runpack dir)
    2 — distributions/runpacks/ does not exist (nothing built yet)
    3 — runpack directory is empty (build may have silently failed)
"""

import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
runpacks_dir = PROJECT_ROOT / "distributions" / "runpacks"

MIN_FILE_SIZE_BYTES = 1
MAX_DIR_SIZE_BYTES = 500_000_000


def get_git_sha() -> str:
    """Return current git commit SHA, or 'unknown'."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            cwd=PROJECT_ROOT,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def verify_runpack(runpack_dir: Path) -> list[str]:
    """Verify a single runpack directory. Returns list of errors (empty = OK)."""
    errors = []
    pkg_name = runpack_dir.name

    files = list(runpack_dir.rglob("*"))
    py_files = [f for f in files if f.is_file() and f.suffix == ".py"]

    if not files:
        errors.append(f"{pkg_name}: directory is empty")
        return errors

    empty_files = [f for f in files if f.is_file() and f.stat().st_size < MIN_FILE_SIZE_BYTES]
    if empty_files:
        for ef in empty_files:
            errors.append(f"{pkg_name}: empty file: {ef.relative_to(runpack_dir)}")

    if not py_files:
        errors.append(f"{pkg_name}: no .py files found — runpack may be incomplete")

    total_size = sum(f.stat().st_size for f in files if f.is_file())
    if total_size > MAX_DIR_SIZE_BYTES:
        errors.append(
            f"{pkg_name}: total size {total_size} exceeds max {MAX_DIR_SIZE_BYTES}"
        )

    return errors


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Verify built runpack artifacts."
    )
    parser.add_argument(
        "--pack",
        type=str,
        default=None,
        help="Verify only the named runpack (e.g., v1_claude_runpack).",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help="Override project root for testing.",
    )
    args = parser.parse_args()

    runpacks_dir = args.project_root / "distributions" / "runpacks"

    if not runpacks_dir.exists():
        print(f"FAIL: {runpacks_dir} does not exist — nothing built yet")
        return 2

    runpacks = sorted(
        d for d in runpacks_dir.iterdir() if d.is_dir()
    )
    if not runpacks:
        print(f"FAIL: {runpacks_dir} exists but is empty — build may have silently failed")
        return 3

    if args.pack:
        target = runpacks_dir / args.pack
        if not target.exists():
            print(f"FAIL: runpack '{args.pack}' not found in {runpacks_dir}")
            return 1
        runpacks = [target]

    all_errors = []
    for rp in runpacks:
        errors = verify_runpack(rp)
        if errors:
            for e in errors:
                print(f"  FAIL: {e}")
            all_errors.extend(errors)
        else:
            file_count = len(list(rp.rglob("*")))
            print(f"  PASS: {rp.name} ({file_count} files)")

    if all_errors:
        print(f"\nFAIL: {len(all_errors)} error(s) across {len(runpacks)} runpack(s)")
        return 1

    sha = get_git_sha()
    print(f"\nPASS: all {len(runpacks)} runpack(s) verified")
    print(f"  commit: {sha}")
    print(f"  build_ok: true")
    return 0


if __name__ == "__main__":
    sys.exit(main())
