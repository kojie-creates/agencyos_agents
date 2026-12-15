"""
Sync markdown files from AgencyOS_Agents to the InnerLight Obsidian Vault.

Copies any .md file in AGENCYOS that doesn't already exist in the vault
(or has been modified more recently than the vault copy).

Usage:
    python sync_to_vault.py                          # dry run
    python sync_to_vault.py --apply                  # actually copy
    python sync_to_vault.py --watch                  # watch for changes and auto-sync
    python sync_to_vault.py --watch --interval 30    # poll every 30 seconds

Paths default to sibling folders on Desktop. Override with env vars:
AGENCYOS_ROOT=C:/Users/felix/Desktop/workspace/agencyos_agents/src/data/AgencyOS_Agents_v1/import
VAULT_ROOT=C:/Users/felix/Desktop/InnerLight Vault

"""

import os
import shutil
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

AGENCYOS_ROOT = Path(
    os.environ.get(
        "AGENCYOS_ROOT",
        Path(__file__).resolve().parents[3],  # two levels up from tools/scripts/
    )
)

VAULT_ROOT = Path(
    os.environ.get("VAULT_ROOT", AGENCYOS_ROOT.parent / "InnerLight Vault")
)

EXCLUDE_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".claude",
    ".tmp.driveupload",
}

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------


def should_exclude(path: Path) -> bool:
    return any(part in EXCLUDE_DIRS for part in path.parts)


def find_md_files(root: Path) -> dict[str, Path]:
    """Return {relative_path: absolute_path} for all .md files."""
    files = {}
    for f in root.rglob("*.md"):
        if should_exclude(f.relative_to(root)):
            continue
        rel = str(f.relative_to(root))
        files[rel] = f
    return files


def sync(apply: bool = False) -> list[tuple[str, str]]:
    """Compare Orin → Vault. Return list of files that need copying."""
    orin_files = find_md_files(AGENCYOS_ROOT)
    actions = []

    for rel, src in orin_files.items():
        dst = VAULT_ROOT / rel

        if not dst.exists():
            reason = "new"
        elif src.stat().st_mtime > dst.stat().st_mtime:
            reason = "updated"
        else:
            continue

        actions.append((rel, reason, src, dst))

    if apply:
        for rel, reason, src, dst in actions:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src), str(dst))

    return [(rel, reason) for rel, reason, _, _ in actions]


def watch(interval: int = 10) -> None:
    """Poll for changes and sync automatically."""
    print(f"Watching {AGENCYOS_ROOT}")
    print(f"Syncing to {VAULT_ROOT}")
    print(f"Polling every {interval}s. Ctrl+C to stop.\n")

    while True:
        actions = sync(apply=True)
        if actions:
            for rel, reason in actions:
                print(f"  [{reason}] {rel}")
            print(f"  → {len(actions)} file(s) synced\n")
        time.sleep(interval)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    args = sys.argv[1:]

    if "--watch" in args:
        interval = 10
        if "--interval" in args:
            idx = args.index("--interval")
            interval = int(args[idx + 1])
        watch(interval=interval)
        return

    apply = "--apply" in args
    actions = sync(apply=apply)

    if not actions:
        print("Everything in sync. No files to copy.")
        return

    for rel, reason in actions:
        prefix = "copied" if apply else "would copy"
        print(f"  [{reason}] {prefix}: {rel}")

    print(
        f"\n  {len(actions)} file(s) {'synced' if apply else 'pending (run with --apply to sync)'}."
    )
    print(f"  Source: {AGENCYOS_ROOT}")
    print(f"  Vault:  {VAULT_ROOT}")


if __name__ == "__main__":
    main()
