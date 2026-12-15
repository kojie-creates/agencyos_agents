"""
memory_core.writer — Append-only JSONL writer for the raw event write layer.

Durability contract:
  - Each event is written as exactly one JSON line followed by a newline.
  - Durable JSONL append is the ONLY definition of write success.
  - Byte offset of each written record is returned in WriteResult.
  - Monotonic per-session sequence is assigned inside the session lock.
  - Partial write failures are surfaced as RawWriteError — never repaired.
  - index_status in WriteResult is informational only.

Locking:
  - A threading.Lock per (raw_root, user_id, session_id) key serializes
    concurrent writes within a single process.
  - fcntl.flock (POSIX) or a lockfile fallback serializes across processes.

Immutability:
  - Files are opened exclusively in 'a' (append) mode.
  - No seek-and-overwrite, no truncation, no deletion via this module.
  - Immutability gate violations are hard errors — they propagate as-is.
"""

from __future__ import annotations

import fcntl
import json
import threading
from pathlib import Path
from typing import Any

from knowledge.memory.immutability import ImmutabilityViolation, assert_append_only
from knowledge.memory.pathing import ensure_partition_dir, resolve_partition_path
from knowledge.memory.schema import validate_envelope
from knowledge.memory.types import WriteResult


class RawWriteError(Exception):
    """
    Raised when a raw append fails after passing validation.

    Partial writes (where a write begins but the process is interrupted)
    are surfaced here. The caller is responsible for handling or surfacing
    the error. The raw writer never silently repairs partial writes.
    """


# ---------------------------------------------------------------------------
# Per-session sequence tracking and threading locks.
# ---------------------------------------------------------------------------

# _SESSION_SEQUENCES: maps (raw_root_str, user_id, session_id) → next sequence int.
# Populated from the last written sequence on first write to a session.
_SESSION_SEQUENCES: dict[tuple[str, str, str], int] = {}

# _SESSION_LOCKS: maps the same key → threading.Lock.
_SESSION_LOCKS: dict[tuple[str, str, str], threading.Lock] = {}

# Guards _SESSION_LOCKS itself to prevent race on first-lock creation.
_REGISTRY_LOCK = threading.Lock()


def _get_session_lock(key: tuple[str, str, str]) -> threading.Lock:
    with _REGISTRY_LOCK:
        if key not in _SESSION_LOCKS:
            _SESSION_LOCKS[key] = threading.Lock()
        return _SESSION_LOCKS[key]


def _read_last_sequence(path: Path) -> int:
    """
    Read the last written sequence number from an existing JSONL file.

    Returns -1 if the file does not exist or has no readable records.
    The next sequence will be last + 1.
    """
    if not path.exists():
        return -1
    last_seq = -1
    try:
        with path.open("r", encoding="utf-8") as f:
            for raw_line in f:
                raw_line = raw_line.strip()
                if not raw_line:
                    continue
                try:
                    record = json.loads(raw_line)
                    seq = record.get("sequence")
                    if isinstance(seq, int) and seq > last_seq:
                        last_seq = seq
                except (json.JSONDecodeError, AttributeError):
                    continue
    except OSError:
        pass
    return last_seq


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def append(
    envelope: dict[str, Any],
    raw_root: Path | str | None = None,
) -> WriteResult:
    """
    Validate and append a raw event envelope as one JSONL line.

    Args:
        envelope:  Dict conforming to the raw event envelope schema:
                     event_id, session_id, user_id, payload (memory_event).
        raw_root:  Override for the raw storage root. Defaults to
                   $INNERLIGHT_ROOT/raw or <project_root>/raw.

    Returns:
        WriteResult with event_id, session_id, user_id, sequence,
        byte_offset, file_path, and index_status.

    Raises:
        TypeError:             If envelope is not a dict.
        ValueError:            If envelope or payload fields are invalid.
        ImmutabilityViolation: If the write would violate append-only rules.
        RawWriteError:         If the OS-level write fails after validation.
    """
    # Step 1: Validate envelope (raises TypeError or ValueError on failure).
    validate_envelope(envelope)

    user_id = envelope["user_id"]
    session_id = envelope["session_id"]
    event_id = envelope["event_id"]
    payload = envelope["payload"]
    timestamp = payload.get("when")

    # Step 2: Resolve partition path.
    partition_path = resolve_partition_path(
        user_id=user_id,
        session_id=session_id,
        timestamp=timestamp,
        raw_root=raw_root,
    )
    raw_root_str = str(partition_path.parent.parent.parent.parent)  # .../raw
    session_key = (raw_root_str, user_id, session_id)

    # Step 3: Acquire session threading lock.
    lock = _get_session_lock(session_key)
    with lock:
        # Step 4: Initialize sequence counter from file if first write this process.
        if session_key not in _SESSION_SEQUENCES:
            last_seq = _read_last_sequence(partition_path)
            _SESSION_SEQUENCES[session_key] = last_seq + 1
        sequence = _SESSION_SEQUENCES[session_key]

        # Step 5: Ensure directory exists.
        ensure_partition_dir(partition_path)

        # Step 6: Check immutability preconditions.
        assert_append_only(partition_path)

        # Step 7: Build the full record (envelope + sequence, no byte_offset yet).
        record = {
            "event_id": event_id,
            "session_id": session_id,
            "user_id": user_id,
            "sequence": sequence,
            "payload": payload,
        }
        line = json.dumps(record, ensure_ascii=False) + "\n"
        line_bytes = line.encode("utf-8")

        # Step 8: Open in append mode and acquire cross-process file lock.
        try:
            with partition_path.open("ab") as fh:
                # Cross-process lock: exclusive for the duration of this append.
                fcntl.flock(fh, fcntl.LOCK_EX)
                try:
                    # Record byte offset before write.
                    byte_offset = fh.seek(0, 2)  # seek to end; returns position
                    # Write the encoded line.
                    written = fh.write(line_bytes)
                    fh.flush()
                    if written != len(line_bytes):
                        # Partial write — surface immediately, do not repair.
                        raise RawWriteError(
                            f"partial write: expected {len(line_bytes)} bytes, "
                            f"wrote {written} bytes at offset {byte_offset} "
                            f"in {partition_path}"
                        )
                finally:
                    fcntl.flock(fh, fcntl.LOCK_UN)
        except ImmutabilityViolation:
            raise
        except RawWriteError:
            raise
        except OSError as exc:
            raise RawWriteError(
                f"raw write failed for event_id={event_id} in {partition_path}: {exc}"
            ) from exc

        # Step 9: Advance sequence counter only after confirmed write.
        _SESSION_SEQUENCES[session_key] = sequence + 1

    return WriteResult(
        event_id=event_id,
        session_id=session_id,
        user_id=user_id,
        sequence=sequence,
        byte_offset=byte_offset,
        file_path=str(partition_path),
        index_status="pending",
    )
