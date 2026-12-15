"""
InnerLight — Persistent Context (Tier 4)

Semantic continuity layer. Stores and retrieves durable semantic facts across sessions.

Introduced by WQ-046. This module is the sole owner of persistent_context.md and
persistent_context_meta.json. Do not read or write these files from any other module.

Write semantics (v2 — WQ-075):
    Supersession-aware. When a fact is written with a topic_key that matches an
    existing active fact, the prior fact is marked superseded (status, superseded_at)
    and the new fact is appended with a supersedes pointer.
    Facts written with topic_key=None follow the v1 append-only path unchanged.
    Superseded facts remain in the file — no deletion, full history preserved.

Dedup:
    fact_id = sha256(normalized text).
    Normalization: trim whitespace, lowercase, collapse multiple spaces to one.
    Duplicate fact_ids are silently skipped.

File locations (path resolution mirrors Tier 3 in memory_store.py):
    $INNERLIGHT_ROOT/runtime_state/memory/persistent_context.md     (if env var set)
    <project_root>/runtime_state/memory/persistent_context.md        (fallback)

    $INNERLIGHT_ROOT/runtime_state/memory/persistent_context_meta.json
    <project_root>/runtime_state/memory/persistent_context_meta.json

Authority: context/schemas/memory_tier_definitions.md — Tier 4 definition.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Path resolution — mirrors Tier 3 (memory_store.py) pattern.
# ---------------------------------------------------------------------------
_RUNTIME_STATE: Path = (
    Path(os.environ["INNERLIGHT_ROOT"]) / "runtime_state" / "memory"
    if "INNERLIGHT_ROOT" in os.environ
    else Path(__file__).resolve().parents[2] / "runtime_state" / "memory"
)

_CONTEXT_FILE: Path = _RUNTIME_STATE / "persistent_context.md"
_META_FILE: Path = _RUNTIME_STATE / "persistent_context_meta.json"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    """Normalize fact text for stable dedup hashing.

    Rules (locked by WQ-046):
        - trim whitespace
        - lowercase
        - collapse multiple spaces to one
    """
    text = text.strip()
    text = text.lower()
    text = re.sub(r" +", " ", text)
    return text


def _fact_id(text: str) -> str:
    """sha256 of normalized fact text — stable fact identity."""
    return hashlib.sha256(_normalize(text).encode()).hexdigest()


def _parse_blocks() -> list[dict[str, Any]]:
    """Parse persistent_context.md into a list of fact dicts.

    Each block has the format (v2 — WQ-075):
        ---
        fact_id: <hash>
        topic_key: <string | null>
        extracted_at: <ISO 8601>
        source_session: <session_id>
        supersedes: <prior_fact_id | null>
        status: active | superseded
        superseded_at: <ISO 8601 | null>
        ---
        <human-readable fact text>

    v1 blocks (without topic_key/status/supersedes/superseded_at) are parsed
    with defaults: topic_key=None, status="active", supersedes=None, superseded_at=None.

    Returns list of dicts with all fields. Malformed blocks are skipped silently.
    """
    if not _CONTEXT_FILE.exists():
        return []

    try:
        content = _CONTEXT_FILE.read_text(encoding="utf-8")
    except Exception as exc:
        logger.warning(
            "persistent_context read failed: %s — returning empty facts", exc
        )
        return []

    blocks: list[dict[str, Any]] = []
    # Split on YAML frontmatter delimiters (lines containing only ---)
    raw_parts = re.split(r"(?m)^---\s*$", content)
    # raw_parts: ["", "fact_id: ...\n...", "fact text\n", "fact_id: ...\n...", ...]
    # Blocks come in pairs: (frontmatter, content) starting at index 1
    i = 1
    while i + 1 < len(raw_parts):
        frontmatter = raw_parts[i]
        fact_text = raw_parts[i + 1].strip()
        i += 2
        if not frontmatter.strip() or not fact_text:
            continue
        meta: dict[str, Any] = {}
        for line in frontmatter.strip().splitlines():
            if ":" in line:
                key, _, val = line.partition(":")
                meta[key.strip()] = val.strip()
        if not meta.get("fact_id"):
            continue
        # WQ-075 — Parse v2 fields with v1-compatible defaults.
        _topic_key_raw = meta.get("topic_key", "")
        _topic_key = (
            _topic_key_raw if _topic_key_raw and _topic_key_raw != "null" else None
        )
        _supersedes_raw = meta.get("supersedes", "")
        _supersedes = (
            _supersedes_raw if _supersedes_raw and _supersedes_raw != "null" else None
        )
        _superseded_at_raw = meta.get("superseded_at", "")
        _superseded_at = (
            _superseded_at_raw
            if _superseded_at_raw and _superseded_at_raw != "null"
            else None
        )
        blocks.append(
            {
                "fact_id": meta.get("fact_id", ""),
                "topic_key": _topic_key,
                "extracted_at": meta.get("extracted_at", ""),
                "source_session": meta.get("source_session", ""),
                "supersedes": _supersedes,
                "status": meta.get("status", "active"),
                "superseded_at": _superseded_at,
                "text": fact_text,
            }
        )
    return blocks


def _existing_fact_ids() -> set[str]:
    """Return the set of all fact_ids currently in persistent_context.md."""
    return {b["fact_id"] for b in _parse_blocks()}


def _find_active_by_topic_key(topic_key: str) -> dict[str, Any] | None:
    """Find the active fact block with the given topic_key, if any (WQ-075)."""
    if not topic_key:
        return None
    for block in _parse_blocks():
        if block.get("topic_key") == topic_key and block.get("status") == "active":
            return block
    return None


def _mark_superseded(fact_id: str) -> None:
    """Mark an existing fact block as superseded in-place (WQ-075).

    Rewrites persistent_context.md, changing only the status and superseded_at
    fields for the matching fact_id. All other content preserved exactly.
    Fail-safe: exceptions are suppressed.
    """
    try:
        if not _CONTEXT_FILE.exists():
            return
        content = _CONTEXT_FILE.read_text(encoding="utf-8")
        now = datetime.now(timezone.utc).isoformat()

        # Find and update the block matching this fact_id.
        # Strategy: split on frontmatter delimiters, find the block,
        # update status and superseded_at fields in the frontmatter.
        lines = content.splitlines(keepends=True)
        updated_lines: list[str] = []
        in_target_frontmatter = False
        found_target = False

        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            if stripped == "---":
                # Could be start or end of frontmatter
                if not in_target_frontmatter and not found_target:
                    # Look ahead for fact_id match
                    lookahead = []
                    j = i + 1
                    while j < len(lines) and lines[j].strip() != "---":
                        lookahead.append(lines[j])
                        j += 1
                    fm_text = "".join(lookahead)
                    if f"fact_id: {fact_id}" in fm_text:
                        in_target_frontmatter = True
                        found_target = True
                        updated_lines.append(line)
                        i += 1
                        continue

                if in_target_frontmatter:
                    # End of target frontmatter
                    in_target_frontmatter = False
                    updated_lines.append(line)
                    i += 1
                    continue

            if in_target_frontmatter:
                if stripped.startswith("status:"):
                    updated_lines.append("status: superseded\n")
                elif stripped.startswith("superseded_at:"):
                    updated_lines.append(f"superseded_at: {now}\n")
                else:
                    updated_lines.append(line)
            else:
                updated_lines.append(line)

            i += 1

        if found_target:
            _CONTEXT_FILE.write_text("".join(updated_lines), encoding="utf-8")
    except Exception as exc:
        logger.warning(
            "persistent_context supersession write failed: %s — prior fact remains active",
            exc,
        )


def _append_block(
    text: str,
    fid: str,
    source_session: str,
    *,
    topic_key: str | None = None,
    supersedes: str | None = None,
) -> None:
    """Append a single fact block to persistent_context.md (v2 — WQ-075)."""
    _CONTEXT_FILE.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    block = (
        "---\n"
        f"fact_id: {fid}\n"
        f"topic_key: {topic_key or 'null'}\n"
        f"extracted_at: {now}\n"
        f"source_session: {source_session}\n"
        f"supersedes: {supersedes or 'null'}\n"
        "status: active\n"
        "superseded_at: null\n"
        "---\n"
        f"{text}\n"
    )
    with _CONTEXT_FILE.open("a", encoding="utf-8") as f:
        f.write(block)


def _load_meta() -> dict[str, Any]:
    """Load persistent context metadata from disk. Returns {} on any failure."""
    if not _META_FILE.exists():
        return {}
    try:
        return json.loads(_META_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning(
            "persistent_context_meta read failed: %s — returning empty metadata", exc
        )
        return {}


def _save_meta(data: dict[str, Any]) -> None:
    """Persist metadata to disk. Failure is non-fatal."""
    try:
        _META_FILE.parent.mkdir(parents=True, exist_ok=True)
        _META_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning(
            "persistent_context_meta write failed: %s — session tracking lost", exc
        )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def write_fact(
    text: str,
    source_session: str,
    *,
    topic_key: str | None = None,
) -> bool:
    """Write a new semantic fact to persistent_context.md.

    v2 (WQ-075): When topic_key is provided and an active fact with the same
    topic_key exists, the prior fact is marked superseded and the new fact is
    appended with a supersedes pointer.  When topic_key is None, the v1
    append-only path is used unchanged.

    Args:
        text:           Human-readable fact text.
        source_session: Session ID for provenance tracking.
        topic_key:      Optional semantic key for supersession. When provided,
                        replaces the active fact with the same key.

    Returns:
        True if the fact was written (new).
        False if it was a duplicate and was silently skipped.
    """
    if not text or not text.strip():
        return False

    fid = _fact_id(text)
    if fid in _existing_fact_ids():
        return False

    # WQ-075 — Supersession: replace prior active fact with same topic_key.
    supersedes: str | None = None
    if topic_key:
        prior = _find_active_by_topic_key(topic_key)
        if prior:
            supersedes = prior["fact_id"]
            _mark_superseded(prior["fact_id"])

    _append_block(
        text.strip(), fid, source_session, topic_key=topic_key, supersedes=supersedes
    )

    meta = _load_meta()
    meta["last_extraction_at"] = datetime.now(timezone.utc).isoformat()
    meta["last_extracted_session"] = source_session
    _save_meta(meta)

    return True


def read_facts(max_n: int = 10, *, include_superseded: bool = False) -> list[str]:
    """Return up to max_n most recent fact texts for session-start injection.

    v2 (WQ-075): By default returns only active facts. Set include_superseded=True
    to include superseded facts (useful for /debug or history inspection).

    Returns the last max_n facts in insertion order (oldest to newest within
    the cap). Provides recency bias while respecting the injection cap.

    This is the only path for persistent context injection into the model.
    Do not read persistent_context.md directly from injection paths.

    Args:
        max_n:               Maximum number of facts to return. Default 10 (v1 cap).
        include_superseded:  When True, include superseded facts. Default False.

    Returns:
        List of human-readable fact strings. Empty list if no facts exist.
    """
    blocks = _parse_blocks()
    if not include_superseded:
        blocks = [b for b in blocks if b.get("status") == "active"]
    recent = blocks[-max_n:] if len(blocks) > max_n else blocks
    return [b["text"] for b in recent]


def was_session_extracted(session_id: str) -> bool:
    """Check whether extraction has already been run for the given session.

    Prevents double-extraction of the same session via last_extracted_session
    tracking in persistent_context_meta.json.

    Args:
        session_id: The session ID to check.

    Returns:
        True if this session has already been extracted; False otherwise.
    """
    meta = _load_meta()
    return meta.get("last_extracted_session") == session_id


def mark_session_extracted(session_id: str) -> None:
    """Mark a session as evaluated for extraction without requiring a fact write.

    Used by session-end extraction (WQ-073) when the extraction pipeline runs
    but produces no new facts. Prevents re-triggering extraction for the same
    session on repeated close signals.

    Idempotent: safe to call multiple times for the same session_id.
    Fail safe: all exceptions are suppressed.
    """
    try:
        meta = _load_meta()
        meta["last_extracted_session"] = session_id
        if "last_extraction_at" not in meta:
            meta["last_extraction_at"] = datetime.now(timezone.utc).isoformat()
        _save_meta(meta)
    except Exception as exc:
        logger.warning(
            "mark_session_extracted failed: %s — duplicate extraction possible", exc
        )


def get_metadata() -> dict[str, Any]:
    """Return persistent context metadata for the /debug surface.

    Returns:
        Dict with:
            fact_count:         Number of facts currently in persistent_context.md.
            last_extraction_at: ISO 8601 timestamp of last write, or None.

    Note: This is the only persistent context surface exposed via /debug.
    No fact content is exposed through this function.
    """
    blocks = _parse_blocks()
    meta = _load_meta()
    return {
        "fact_count": len(blocks),
        "last_extraction_at": meta.get("last_extraction_at") or None,
    }
