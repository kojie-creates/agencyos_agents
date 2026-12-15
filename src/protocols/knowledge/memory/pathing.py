"""
memory_core.pathing — Partition path resolver for the raw write layer.

Partition scheme:
    {raw_root}/users/{user_id}/{YYYY-MM}/{session_id}.jsonl

The raw root defaults to:
    $INNERLIGHT_ROOT/raw/
    or, if INNERLIGHT_ROOT is unset:
    <project_root>/raw/

Path components are validated to prevent directory traversal.
Allowed characters in user_id and session_id: alphanumeric, hyphen, underscore, dot.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

# Allowed identifier pattern — no slashes, no special chars.
_SAFE_ID_RE = re.compile(r'^[A-Za-z0-9_\-\.]+$')

# Resolve raw root from env or relative to this file.
def _default_raw_root() -> Path:
    if "INNERLIGHT_ROOT" in os.environ:
        return Path(os.environ["INNERLIGHT_ROOT"]) / "raw"
    # memory_core/ is at project root — go up one level.
    return Path(__file__).resolve().parent.parent / "raw"


def resolve_partition_path(
    user_id: str,
    session_id: str,
    timestamp: str | None = None,
    raw_root: Path | str | None = None,
) -> Path:
    """
    Resolve the JSONL partition file path for a given user and session.

    Args:
        user_id:    User identifier. Must match [A-Za-z0-9_\\-.]+.
        session_id: Session identifier. Must match [A-Za-z0-9_\\-.]+.
        timestamp:  ISO 8601 string used to derive the YYYY-MM partition.
                    Defaults to current UTC time if not provided.
        raw_root:   Override base directory for raw files. Defaults to
                    $INNERLIGHT_ROOT/raw or <project_root>/raw.

    Returns:
        Resolved absolute Path for the partition JSONL file.

    Raises:
        ValueError: If user_id or session_id contain unsafe characters.
    """
    _validate_id("user_id", user_id)
    _validate_id("session_id", session_id)

    if timestamp is not None:
        dt = _parse_iso(timestamp)
    else:
        dt = datetime.now(timezone.utc)

    month_partition = dt.strftime("%Y-%m")

    base = Path(raw_root) if raw_root is not None else _default_raw_root()
    return base / "users" / user_id / month_partition / f"{session_id}.jsonl"


def ensure_partition_dir(path: Path) -> None:
    """
    Create the directory for the given partition path if it does not exist.

    Args:
        path: Partition file path (directory will be created, not the file).
    """
    path.parent.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_id(field: str, value: str) -> None:
    if not value or not _SAFE_ID_RE.match(value):
        raise ValueError(
            f"pathing: '{field}' contains unsafe characters or is empty — "
            f"allowed: [A-Za-z0-9_\\-.], got: {value!r}"
        )


def _parse_iso(ts: str) -> datetime:
    """Parse an ISO 8601 timestamp. Falls back to UTC now on failure."""
    try:
        # Python 3.7+ supports fromisoformat for most ISO 8601 forms.
        # Replace trailing Z for Python < 3.11 compatibility.
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return datetime.now(timezone.utc)
