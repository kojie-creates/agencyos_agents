#!/usr/bin/env python3
"""AGENCYOS pre-lifecycle commit gate (REQ-3430-001/002/003/005).

Invoked by `.git/hooks/pre-commit` shim installed by `install.ps1` /
`install.sh`. Blocks commits that touch gated paths when the cited
WQ-UNI-NNNN ticket has not progressed through the lifecycle far enough
to legitimize implementation work.

Design: knowledge/docs/design/WQ-UNI-3430_pre_lifecycle_gate.md
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]

GATED_PREFIXES = ("runtime/", "dashboard/", "tests/")
NON_GATED_PREFIXES = (
    "docs/",
    "knowledge/",
    "team/handoffs/",
    "team/notes/",
    "context/",
    "distributions/manifests/",
    ".claude/",
)

BYPASS_ENV = "OBEXGATE_BYPASS_LIFECYCLE_GATE"
AUDIT_PATH = REPO_ROOT / "runtime_state" / "lifecycle_bypass_audit.jsonl"

WQ_ID_RE = re.compile(r"WQ-UNI-(\d+)")


def parse_wq_ids(commit_msg: str) -> list[str]:
    """Return deduped, order-preserving list of WQ-UNI-NNNN ids found in msg."""
    seen: list[str] = []
    for m in WQ_ID_RE.finditer(commit_msg or ""):
        wq_id = f"WQ-UNI-{m.group(1)}"
        if wq_id not in seen:
            seen.append(wq_id)
    return seen


def is_gated_path(path: str) -> bool:
    """True if ``path`` falls under any gated prefix (forward-slash normalized)."""
    p = (path or "").replace("\\", "/").lstrip("./")
    return any(p.startswith(prefix) for prefix in GATED_PREFIXES)


def classify_staged_paths(paths: Iterable[str]) -> tuple[list[str], list[str]]:
    """Split staged paths into (gated, non_gated). Returns lists in input order."""
    gated: list[str] = []
    non_gated: list[str] = []
    for raw in paths:
        if not raw:
            continue
        if is_gated_path(raw):
            gated.append(raw)
        else:
            non_gated.append(raw)
    return gated, non_gated


def _read_commit_msg(argv: list[str]) -> str:
    """Read the commit message from the first arg (git hook contract) or
    fall back to .git/COMMIT_EDITMSG.
    """
    msg_path: Path | None = None
    if len(argv) >= 1 and argv[0]:
        candidate = Path(argv[0])
        if not candidate.is_absolute():
            candidate = REPO_ROOT / candidate
        if candidate.exists():
            msg_path = candidate
    if msg_path is None:
        fallback = REPO_ROOT / ".git" / "COMMIT_EDITMSG"
        if fallback.exists():
            msg_path = fallback
    if msg_path is None:
        return ""
    try:
        return msg_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _staged_paths() -> list[str]:
    """Return staged path names via `git diff --cached --name-only`.

    When invoked from inside a git hook, git sets GIT_INDEX_FILE (often
    as a relative path like `.git/index`). Re-spawning git with a
    different cwd than the hook's cwd then races on that relative path.
    Strip git-set env vars so the child git resolves them itself.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        result = subprocess.run(
            ["git", "diff", "--cached", "--name-only"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _is_merge_commit() -> bool:
    """Merge commits are exempt (§3.4). Detect by presence of .git/MERGE_MSG."""
    return (REPO_ROOT / ".git" / "MERGE_MSG").exists()


def _git_user_email() -> str:
    try:
        out = subprocess.run(
            ["git", "config", "user.email"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return out.stdout.strip() or "unknown"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return "unknown"


def bypass_with_audit(
    wq_ids: list[str],
    staged_paths_count: int,
    commit_msg_subject: str,
    audit_path: Path = AUDIT_PATH,
) -> int:
    """Append JSONL audit row and return 0. Returns 1 if write fails (§3.6)."""
    record = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user": _git_user_email(),
        "host": socket.gethostname(),
        "wq_ids": wq_ids,
        "staged_paths_count": staged_paths_count,
        "reason_env": f"{BYPASS_ENV}=1",
        "commit_msg_subject": commit_msg_subject,
    }
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        with audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        sys.stderr.write(
            f"AGENCYOS BYPASS FAILED CLOSED: cannot write audit at {audit_path}: {exc}\n"
        )
        return 1
    sys.stderr.write(
        "WARNING: AGENCYOS lifecycle gate bypassed via "
        f"{BYPASS_ENV}=1. Audit row appended to "
        f"{audit_path.relative_to(REPO_ROOT) if audit_path.is_absolute() and str(audit_path).startswith(str(REPO_ROOT)) else audit_path}\n"
    )
    return 0


def _run_gate_subprocess(wq_id: str) -> int:
    """Invoke `python tools/validate/run_gate.py pre-commit <wq_id>` and
    return its exit code."""
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools" / "validate" / "run_gate.py"),
                "pre-commit",
                wq_id,
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return 20
    if result.stdout:
        sys.stderr.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    return result.returncode


def _print_block(wq_id: str, rc: int, gated: list[str], total_staged: int) -> None:
    stage_hint = {
        10: "ticket NOT FOUND in Supabase",
        11: "stage too early (need engineering | qa | truth-keeper)",
        12: "architect handoff row missing",
        13: "engineering handoff row missing",
        20: "Supabase unreachable (transient)",
    }.get(rc, f"gate returned {rc}")
    sys.stderr.write(
        "\n================ AGENCYOS LIFECYCLE GATE - BLOCKED ================\n"
    )
    sys.stderr.write(f"ticket    : {wq_id}\n")
    sys.stderr.write(f"reason    : {stage_hint}\n")
    sys.stderr.write(f"gated_files ({len(gated)} of {total_staged} staged):\n")
    for g in gated[:10]:
        sys.stderr.write(f"  {g}\n")
    sys.stderr.write("\nRequired before commit:\n")
    sys.stderr.write(
        f"  1. record_handoff(from=product_steward, to=architect, ...) for {wq_id}\n"
    )
    sys.stderr.write(
        "  2. Architect design + record_handoff(from=architect, to=engineering, ...)\n"
    )
    sys.stderr.write(f"  3. update_ticket({wq_id}, stage='engineering')\n")
    sys.stderr.write("\nEmergency bypass (audited):\n")
    sys.stderr.write(f"  $env:{BYPASS_ENV} = '1'; git commit ...\n")
    sys.stderr.write("  -> writes runtime_state/lifecycle_bypass_audit.jsonl\n")
    sys.stderr.write(
        "\nDoc:  knowledge/docs/design/WQ-UNI-3430_pre_lifecycle_gate.md\n"
    )
    sys.stderr.write(
        "====================================================================\n"
    )


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # Merge commits exempt unconditionally.
    if _is_merge_commit():
        return 0

    commit_msg = _read_commit_msg(argv)
    wq_ids = parse_wq_ids(commit_msg)
    staged = _staged_paths()
    gated, _non_gated = classify_staged_paths(staged)

    # Non-ticket maintenance or doc-only commits pass.
    if not gated:
        return 0
    if not wq_ids:
        return 0

    # Bypass (audited).
    if os.environ.get(BYPASS_ENV) == "1":
        subject = (commit_msg.splitlines() or [""])[0]
        return bypass_with_audit(
            wq_ids=wq_ids,
            staged_paths_count=len(staged),
            commit_msg_subject=subject,
            audit_path=AUDIT_PATH,
        )

    # Check each cited ticket; any failure blocks.
    worst_rc = 0
    for wq_id in wq_ids:
        rc = _run_gate_subprocess(wq_id)
        if rc != 0:
            _print_block(wq_id, rc, gated, len(staged))
            worst_rc = max(worst_rc, 1)
    return worst_rc


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
