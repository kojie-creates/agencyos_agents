"""Worktree acquisition/release seam for WQ-PIPE-04.

Seam contract (architect review, locked):
    worktree.acquire(wq_id) -> Path
    worktree.release(wq_id, verdict) -> None

Consumed by:
    runner.py  — calls acquire() on first in_progress and release() on terminal.
"""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_WORKTREE_BASE = Path(".claude/worktrees")


def _wq_branch(wq_id: str) -> str:
    """Normalize *wq_id* into a branch name (e.g. ``WQ-PIPE-04`` -> ``wq-pipe-04``).

    Strips the leading ``wq-`` prefix from the lowered id so the
    ``wq-`` in the branch name isn't doubled.
    """
    lowered = wq_id.lower()
    stem = lowered[3:] if lowered.startswith("wq-") else lowered
    return "wq-" + stem


def _wq_path(wq_id: str) -> Path:
    """Return the worktree path for *wq_id* under ``.claude/worktrees/``."""
    stem = wq_id.lower()
    if stem.startswith("wq-"):
        stem = stem[3:]
    return _WORKTREE_BASE / ("wq-" + stem)


def _git(*args: str) -> str:
    """Run a git command from the current working directory.

    Returns
    -------
    str
        Stripped stdout.

    Raises
    ------
    RuntimeError
        If git exits with a non-zero return code.
    """
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        cwd=str(Path.cwd()),
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def acquire(wq_id: str) -> Path:
    """Acquire a worktree-isolated workspace for *wq_id*.

    Creates ``.claude/worktrees/wq-<lower-id>`` with a new branch named
    ``wq-<lower-id>`` branched from the current HEAD.

    Returns
    -------
    Path
        Resolved path to the isolated worktree.

    Raises
    ------
    FileExistsError
        If a worktree for this ``wq_id`` already exists.
    """
    worktree_path = _wq_path(wq_id)
    if worktree_path.exists():
        raise FileExistsError(
            f"Worktree already exists for {wq_id}: {worktree_path}"
        )

    branch = _wq_branch(wq_id)
    _git("worktree", "add", str(worktree_path), "-b", branch)

    resolved = worktree_path.resolve()
    logger.info("Acquired worktree %s for %s on branch %s", resolved, wq_id, branch)
    return resolved


def release(wq_id: str, verdict: Any) -> None:
    """Release the worktree for *wq_id* after the iteration completes.

    Verdict behaviour
    -----------------
    ``truth_cleared``
        Fast-forward merge the worktree branch into the current branch,
        then remove the worktree.
    ``fail`` or ``blocked``
        Preserve the worktree branch for inspection; only remove the
        worktree directory.

    If no worktree exists for *wq_id*, this is a no-op.
    """
    worktree_path = _wq_path(wq_id)
    if not worktree_path.exists():
        logger.info("No worktree to release for %s", wq_id)
        return

    branch = _wq_branch(wq_id)

    if verdict == "truth_cleared":
        _git("merge", "--ff-only", branch)
        logger.info("Fast-forward merged branch %s into current branch", branch)
    elif verdict in ("fail", "blocked"):
        logger.info("Preserving branch %s for inspection (verdict=%s)", branch, verdict)

    _git("worktree", "remove", str(worktree_path))
    logger.info("Removed worktree %s for %s (verdict=%s)", worktree_path, wq_id, verdict)
