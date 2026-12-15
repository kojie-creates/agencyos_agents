"""Artifact collector — WQ-UNI-283.

Gathers evidence artifacts from three sources:
  1. Supabase ticket notes with kind in {audit, qa_audit, rtk_audit}
  2. runtime_state/ files (any file present is an artifact)
  3. CI invariant outputs (files in runtime_state/ci/ or runtime_state/invariant/)

Each returned artifact is a dict with keys:
  path        — str  (logical or filesystem path)
  sha256      — str  (hex digest, or "unavailable" if not computable)
  timestamp   — str  (ISO8601 UTC)
  owner       — str
  kind        — str  (note kind or "file")
  source      — str  ("notes" | "runtime_state" | "ci_output")

Graceful degradation:
  - If WQ-UNI-277 (CBOM) artifacts are absent the collector silently returns
    an empty list for that source.
  - If WQ-UNI-207 (Art-12 gap audit) artifacts are absent the collector
    silently omits them.
  - Missing runtime_state/ directory is tolerated.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RUNTIME_STATE_ROOT = _REPO_ROOT / "runtime_state"


def _file_sha256(path: Path) -> str:
    """Return hex SHA-256 of a file, or 'unavailable' on any error."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return "unavailable"


def _file_mtime_iso(path: Path) -> str:
    """Return file modification time as ISO8601 UTC, or epoch on error."""
    try:
        ts = path.stat().st_mtime
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except Exception:
        return datetime.fromtimestamp(0, tz=timezone.utc).isoformat()


def collect_notes(kinds: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    """Return artifacts derived from Supabase ticket notes.

    Queries all tickets for notes whose kind is in *kinds*.
    Defaults to {"audit", "qa_audit", "rtk_audit"}.

    Gracefully returns [] if the ticketing client is unavailable.
    """
    if kinds is None:
        kinds = ("audit", "qa_audit", "rtk_audit")

    # Fast path: skip if Supabase not configured.
    if not os.environ.get("SUPABASE_URL") or not os.environ.get("SUPABASE_SECRET_KEY"):
        return []

    try:
        from tools.ticketing.client import TicketingClient  # type: ignore

        url = os.environ["SUPABASE_URL"]
        key = os.environ["SUPABASE_SECRET_KEY"]
        # Short timeout so dashboard API degrades fast when Supabase is down.
        client = TicketingClient(url, key, timeout=3)
        tickets = client.query_tickets(status="open") or []
        closed = client.query_tickets(status="closed") or []
        all_tickets = list(tickets) + list(closed)
    except Exception:
        return []

    artifacts: list[dict[str, Any]] = []
    for t in all_tickets:
        wq_id = getattr(t, "wq_id", None) or (t.get("wq_id") if isinstance(t, dict) else None)
        if wq_id is None:
            continue
        try:
            bundle = client.get_ticket_full(wq_id)
            notes = bundle.notes or []
        except Exception:
            continue

        for note in notes:
            note_kind = getattr(note, "kind", None) or (note.get("kind") if isinstance(note, dict) else None)
            if note_kind not in kinds:
                continue

            body = getattr(note, "body", "") or (note.get("body", "") if isinstance(note, dict) else "")
            author = getattr(note, "author", "unknown") or (note.get("author", "unknown") if isinstance(note, dict) else "unknown")
            created = getattr(note, "created_at", None) or (note.get("created_at") if isinstance(note, dict) else None)
            note_id = getattr(note, "id", None) or (note.get("id") if isinstance(note, dict) else None)

            if isinstance(created, datetime):
                ts = created.isoformat()
            elif created:
                ts = str(created)
            else:
                ts = datetime.now(timezone.utc).isoformat()

            digest = hashlib.sha256(body.encode("utf-8", errors="replace")).hexdigest()
            artifacts.append({
                "path": f"supabase://notes/{note_id}",
                "sha256": digest,
                "timestamp": ts,
                "owner": author,
                "kind": note_kind,
                "source": "notes",
                "wq_id": wq_id,
            })

    return artifacts


def collect_runtime_state(subdir: str | None = None) -> list[dict[str, Any]]:
    """Return artifacts from runtime_state/ (or a subdirectory).

    Gracefully returns [] if the directory is absent.
    """
    root = _RUNTIME_STATE_ROOT if subdir is None else _RUNTIME_STATE_ROOT / subdir
    if not root.exists():
        return []

    artifacts: list[dict[str, Any]] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        artifacts.append({
            "path": str(path),
            "sha256": _file_sha256(path),
            "timestamp": _file_mtime_iso(path),
            "owner": "system",
            "kind": "file",
            "source": "runtime_state",
        })
    return artifacts


def collect_ci_outputs() -> list[dict[str, Any]]:
    """Return artifacts from CI invariant output directories.

    Looks in runtime_state/ci/ and runtime_state/invariant/.
    Gracefully returns [] if directories are absent.
    """
    artifacts: list[dict[str, Any]] = []
    for subdir in ("ci", "invariant"):
        artifacts.extend(collect_runtime_state(subdir))
    return artifacts


def collect_cbom_artifacts() -> list[dict[str, Any]]:
    """Return CBOM artifacts from WQ-UNI-277 output.

    Gracefully returns [] if CBOM state directory is absent.
    """
    return collect_runtime_state("cbom")


def collect_all(note_kinds: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    """Collect all artifact sources and return a merged list."""
    return (
        collect_notes(note_kinds)
        + collect_runtime_state()
        + collect_cbom_artifacts()
    )
