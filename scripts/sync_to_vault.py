"""
Sync markdown files from AgencyOS_Agents to the InnerLight Obsidian Vault.

Copies any .md file in AGENCYOS that doesn't already exist in the vault
(or has been modified more recently than the vault copy).

Usage:
    python sync_to_vault.py                          # dry run
    python sync_to_vault.py --apply                  # actually copy
    python sync_to_vault.py --whats-new              # review vault changes since last review

Paths default to sibling folders on Desktop. Override with env vars:
AGENCYOS_ROOT=C:/Users/felix/Desktop/workspace/agencyos_agents/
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
        Path(__file__).resolve().parents[1],  # one level up from scripts/
    )
)

VAULT_ROOT = Path(
    os.environ.get(
        "VAULT_ROOT", Path(__file__).resolve().parents[3] / "InnerLight Vault"
    )
)

CHECKPOINT_FILE = Path(__file__).resolve().parent / "whats_new_checkpoint.txt"
 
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


def whats_new() -> None:
    """Print vault .md files added or changed since the last review."""
    cutoff = 0.0
    if CHECKPOINT_FILE.exists():
        cutoff = float(CHECKPOINT_FILE.read_text().strip())

    entries = [
        str(f.relative_to(VAULT_ROOT))
        for f in VAULT_ROOT.rglob("*.md")
        if f.stat().st_mtime > cutoff and not should_exclude(f.relative_to(VAULT_ROOT))
    ]

    if entries:
        print(f"{len(entries)} new/changed file(s) in the vault:")
        for rel in entries:
            print(f"  {rel}")
    else:
        print("Nothing new in the vault since the last review.")

    CHECKPOINT_FILE.write_text(str(time.time()))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    args = sys.argv[1:]

    if "--whats-new" in args:
        whats_new()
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
