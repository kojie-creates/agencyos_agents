#!/usr/bin/env python3
"""Closure-time gate: verify all evidence required for ticket closure.

WQ-UNI-3479: Blocks closure when required evidence is missing.
Runner MUST call this before closing any ticket.

Checks:
  1. COMMIT:    git log main..HEAD --grep="<wq_id>" returns >=1 commit
  2. QA:        Supabase note with kind in qa_validation_complete/qa_report/qa_signoff
  3. RTK:       Supabase note with kind in truth_validation_complete or rtk_audit(truth_cleared)
  4. HANDOFFS:  lifecycle_full.py passes (all 6 edges exist)
  5. NOTES:     ps_handoff + engineering_approval_requested + qa_promotion_attestation exist
  6. ARTIFACTS: team/handoffs/<wq_id>_* files exist for architect_design, engineering, qa, truth

Usage:
    python tools/validate/closure_gate.py --wq-id WQ-UNI-NNNN
    python tools/validate/closure_gate.py --wq-id WQ-UNI-NNNN --skip-commit  (for test/CI)

Exit codes:
    0  — all checks pass, ticket is closeable
    1  — one or more checks failed
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]

REQUIRED_HANDOFF_FILES = (
    "_architect_design.md",
    "_engineering_to_qa.md",
    "_qa_to_truth_keeper.md",
    "_truth_keeper_validation.md",
)

REQUIRED_NOTE_KINDS = (
    "ps_handoff",
    "engineering_approval_requested",
    "qa_promotion_attestation",
)

QA_NOTE_KINDS = frozenset({"qa_validation_complete", "qa_report", "qa_signoff"})

RTK_NOTE_KINDS = frozenset({"truth_validation_complete", "rtk_audit"})


# ---------------------------------------------------------------------------
# Individual checks — each returns (bool, message)
# ---------------------------------------------------------------------------


def _check_commit(wq_id: str) -> tuple[bool, str]:
    """Verify at least one commit on current branch references wq_id."""
    try:
        result = subprocess.run(
            ["git", "log", "--oneline", "main..HEAD", f"--grep={wq_id}"],
            capture_output=True,
            text=True,
            timeout=15,
            cwd=REPO_ROOT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False, f"COMMIT FAIL: cannot run git log for {wq_id}"
    commits = [l for l in result.stdout.splitlines() if l.strip()]
    if commits:
        return True, f"COMMIT PASS: {len(commits)} commit(s) reference {wq_id}"
    return False, f"COMMIT FAIL: no commits on main..HEAD reference {wq_id}"


def _check_qa_note(wq_id: str, client: object) -> tuple[bool, str]:
    """Verify a QA validation note exists."""
    try:
        notes = client.list_notes(wq_id)
    except Exception as exc:
        return False, f"QA FAIL: cannot list notes: {exc}"
    for n in notes:
        if n.kind in QA_NOTE_KINDS:
            return True, f"QA PASS: {n.kind} note found"
        if n.kind == "qa" and "QA GATE PASS" in (n.body or ""):
            return True, "QA PASS: legacy qa note with QA GATE PASS"
    return False, "QA FAIL: no qa_validation_complete, qa_report, or qa_signoff note"


def _check_rtk_note(wq_id: str, client: object) -> tuple[bool, str]:
    """Verify a Runtime Truth Keeper validation note exists."""
    try:
        notes = client.list_notes(wq_id)
    except Exception as exc:
        return False, f"RTK FAIL: cannot list notes: {exc}"
    for n in notes:
        if n.kind in RTK_NOTE_KINDS:
            if n.kind == "rtk_audit" and "truth_cleared" not in (n.body or ""):
                continue
            return True, f"RTK PASS: {n.kind} note found"
    return False, "RTK FAIL: no truth_validation_complete or rtk_audit(truth_cleared) note"


def _check_handoffs(wq_id: str, client: object) -> tuple[bool, str]:
    """Verify all 6 required handoff edges exist via lifecycle_full."""
    try:
        from tools.validate.lifecycle_full import check_ticket
        rc = check_ticket(wq_id, client_factory=lambda: client)
        if rc == 0:
            return True, f"HANDOFFS PASS: all 6 lifecycle edges for {wq_id}"
        from tools.validate.lifecycle_full import _explain
        return False, _explain(rc, wq_id)
    except Exception as exc:
        return False, f"HANDOFFS FAIL: {exc}"


def _check_handoff_count(
    wq_id: str, client: object, minimum: int = 6
) -> tuple[bool, str]:
    """Verify handoff row count meets minimum.

    WQ-UNI-3414: integrates count-based handoff persistence check into
    the closure path. Uses the passed-in client (testable) and also
    delegates to handoff_persistence_gate.gate() for the canonical
    CLI path. Minimum defaults to 6 (full lifecycle: 6 stage transitions).
    """
    handoffs = client.list_handoffs(wq_id)
    count = len(handoffs)
    if count < minimum:
        return False, (
            f"HANDOFF_COUNT FAIL: {count} handoff(s); "
            f"minimum required is {minimum}"
        )
    # Also invoke canonical gate for side-effect (diagnostic output, CLI compat)
    try:
        from tools.validate.handoff_persistence_gate import gate as hp_gate
        hp_gate(wq_id, minimum=minimum)
    except Exception:
        pass
    return True, f"HANDOFF_COUNT PASS: {count} handoff(s) (>= {minimum})"


def _check_required_notes(wq_id: str, client: object) -> tuple[bool, str]:
    """Verify required note kinds exist for the lifecycle trail."""
    try:
        notes = client.list_notes(wq_id)
    except Exception as exc:
        return False, f"NOTES FAIL: cannot list notes: {exc}"
    existing = {n.kind for n in notes}
    missing = [k for k in REQUIRED_NOTE_KINDS if k not in existing]
    # ps_handoff is also checked as ps_routing (alternate name)
    if "ps_handoff" in missing and "ps_routing" in existing:
        missing.remove("ps_handoff")
    if missing:
        return False, f"NOTES FAIL: missing required notes: {missing}"
    return True, f"NOTES PASS: all {len(REQUIRED_NOTE_KINDS)} required note kinds present"


def _check_artifacts(wq_id: str) -> tuple[bool, str]:
    """Verify local handoff artifacts exist for each lifecycle stage."""
    handoff_dir = REPO_ROOT / "team" / "handoffs"
    if not handoff_dir.exists():
        return False, "ARTIFACTS FAIL: team/handoffs/ directory not found"
    missing: list[str] = []
    for suffix in REQUIRED_HANDOFF_FILES:
        if not (handoff_dir / f"{wq_id}{suffix}").exists():
            missing.append(f"{wq_id}{suffix}")
    if missing:
        return False, f"ARTIFACTS FAIL: missing {len(missing)} file(s): {missing}"
    return True, f"ARTIFACTS PASS: all {len(REQUIRED_HANDOFF_FILES)} handoff artifacts present"


# ---------------------------------------------------------------------------
# Main gate function
# ---------------------------------------------------------------------------


def check(
    wq_id: str,
    *,
    client_factory: Callable[[], object] | None = None,
    skip_commit: bool = False,
) -> tuple[bool, list[str]]:
    """Run all closure checks. Returns (passed, messages)."""
    if client_factory is None:
        from tools.ticketing import default_client
        client_factory = default_client

    try:
        client = client_factory()
    except Exception as exc:
        return False, [f"FATAL: cannot create ticketing client: {exc}"]

    ticket = None
    try:
        ticket = client.get_ticket(wq_id)
    except Exception:
        pass
    if ticket is None:
        return False, [f"FATAL: ticket {wq_id} not found"]

    checks: list[tuple[str, Callable[[], tuple[bool, str]]]] = [
        ("COMMIT", lambda: _check_commit(wq_id)),
        ("QA", lambda: _check_qa_note(wq_id, client)),
        ("RTK", lambda: _check_rtk_note(wq_id, client)),
        ("HANDOFFS", lambda: _check_handoffs(wq_id, client)),
        ("HANDOFF_COUNT", lambda: _check_handoff_count(wq_id, client)),
        ("NOTES", lambda: _check_required_notes(wq_id, client)),
        ("ARTIFACTS", lambda: _check_artifacts(wq_id)),
    ]

    if skip_commit:
        checks = checks[1:]  # drop COMMIT

    messages: list[str] = []
    all_pass = True
    for label, fn in checks:
        ok, msg = fn()
        messages.append(msg)
        if not ok:
            all_pass = False

    return all_pass, messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wq-id", required=True, help="Ticket id, e.g. WQ-UNI-3479")
    parser.add_argument(
        "--skip-commit",
        action="store_true",
        help="Skip commit check (for test/CI environments)",
    )
    args = parser.parse_args(argv)

    passed, messages = check(args.wq_id, skip_commit=args.skip_commit)

    for msg in messages:
        print(f"  {msg}")

    if passed:
        print(f"[closure-gate] PASS: {args.wq_id} is closeable")
        return 0
    else:
        print(f"[closure-gate] FAIL: {args.wq_id} is NOT closeable")
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
