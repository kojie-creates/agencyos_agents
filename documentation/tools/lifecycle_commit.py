"""
lifecycle_commit.py — Standardised commit message helper for the WQ-UNI lifecycle.

Usage:
    python tools/lifecycle_commit.py --wq-id WQ-UNI-345
    python tools/lifecycle_commit.py --wq-id WQ-UNI-345 --dry-run

The script:
  1. Fetches ticket title and type from Supabase via tools.ticketing.default_client().
  2. Derives the conventional-commit prefix (feat/fix/chore).
  3. Formats the message as: <type>(WQ-UNI-NNN): <title lowercase>
  4. Runs `git commit -m <message>` against already-staged files (does not auto-stage).

Caller is responsible for staging the correct files before invoking without --dry-run.
"""

import argparse
import subprocess
import sys
from typing import Any


def derive_type(ticket_type: str) -> str:
    """Map a ticket type hint to a conventional-commit prefix."""
    mapping = {
        "bug": "fix",
        "fix": "fix",
        "feature": "feat",
        "feat": "feat",
        "chore": "chore",
        "docs": "docs",
        "refactor": "refactor",
        "test": "test",
    }
    return mapping.get((ticket_type or "").lower(), "chore")


def infer_type_from_title(title: str) -> str:
    """Infer a conventional-commit prefix from title keywords. Defaults to 'chore'."""
    if not title:
        return "chore"
    t = title.strip().lower()
    # Order matters: check more specific tokens first.
    if t.startswith("fix") or " fix " in t or "bug" in t or "crash" in t:
        return "fix"
    if t.startswith("feat") or t.startswith("add ") or t.startswith("implement") or "feature" in t:
        return "feat"
    if t.startswith("doc") or "documentation" in t:
        return "docs"
    if t.startswith("refactor"):
        return "refactor"
    if t.startswith("test"):
        return "test"
    return "chore"


def resolve_type(ticket: Any) -> str:
    """Resolve a conventional-commit type from a Ticket dataclass.

    The Ticket dataclass has no `type` field. We look for a hint in
    `metadata` (keys: `type`, `ticket_type`, `commit_type`); failing
    that, infer from the title.
    """
    metadata = getattr(ticket, "metadata", None) or {}
    for key in ("commit_type", "ticket_type", "type"):
        val = metadata.get(key) if isinstance(metadata, dict) else None
        if val:
            return derive_type(str(val))
    return infer_type_from_title(getattr(ticket, "title", "") or "")


def format_message(wq_id: str, title: str, commit_type: str) -> str:
    clean_title = (title or "").strip().lower()
    return f"{commit_type}({wq_id}): {clean_title}"


def fetch_ticket(wq_id: str):
    """Fetch ticket from Supabase. Returns a Ticket dataclass instance."""
    from tools.ticketing import default_client  # noqa: PLC0415

    client = default_client()
    ticket = client.get_ticket(wq_id)
    if ticket is None:
        raise ValueError(f"Ticket {wq_id} not found in Supabase.")
    return ticket


def run_commit(message: str, dry_run: bool) -> int:
    """Run git commit or print the message if dry_run."""
    if dry_run:
        print(message)
        return 0
    result = subprocess.run(
        ["git", "commit", "-m", message],
        capture_output=False,
    )
    return result.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Produce a standardised lifecycle commit for a WQ-UNI ticket."
    )
    parser.add_argument(
        "--wq-id",
        required=True,
        metavar="WQ-UNI-NNN",
        help="Ticket identifier, e.g. WQ-UNI-345",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the commit message without running git commit.",
    )
    args = parser.parse_args(argv)

    ticket = fetch_ticket(args.wq_id)
    title = getattr(ticket, "title", "") or ""

    if not title:
        print(f"ERROR: Ticket {args.wq_id} has no title.", file=sys.stderr)
        return 1

    commit_type = resolve_type(ticket)
    message = format_message(args.wq_id, title, commit_type)
    return run_commit(message, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
