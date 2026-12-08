"""
memory_core.reader -- Read path for raw event access and session reconstruction.

Read contract:
  - All reads flow through the index as locator only:
      index -> file -> byte offset -> decode.
  - The index is never authoritative. The raw file at the returned offset
    is the source of truth.
  - Corruption detected during read is surfaced immediately.
    It is never repaired or silently dropped.
  - Read operations never mutate raw files.

Session reconstruction contract:
  - Events are returned in ascending sequence order as recorded by the writer.
  - Sequence gaps are detected and surfaced as CorruptionError detail entries.
  - A missing or inaccessible partition file is a RawReadError (propagates).
  - A parse failure at a known offset is a corruption condition (surfaced in result).
  - event_id and session_id mismatches between index and raw record are corruption.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from knowledge.memory.indexer import _default_index_db_path, _get_connection


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


class RawReadError(Exception):
    """
    Raised when a raw event cannot be read from its recorded file + offset.

    Covers: file not found, seek failure, OS read error.
    Never silently suppressed -- always propagates to the caller.
    """


class CorruptionError(Exception):
    """
    Raised when corruption is detected during a single-event read.

    Covers: JSON parse failure at a known offset, event_id mismatch
    between index and raw record.

    In session reconstruction, individual corruption conditions are captured
    in SessionReconstructionResult.corruption_details rather than raised.
    """


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionReconstructionResult:
    """
    Result of a full session reconstruction.

    Attributes:
        session_id:          Session reconstructed.
        events:              Decoded event records in ascending sequence order.
                             May be partial if corruption was detected.
        event_count:         Number of events in the events list.
        corrupt:             True if any corruption condition was detected.
        corruption_details:  Non-empty when corrupt=True. Each entry is a
                             human-readable description of one corruption.
    """

    session_id: str
    events: list
    event_count: int
    corrupt: bool
    corruption_details: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _read_record_at(file_path, byte_offset):
    """
    Read and decode one JSON record from file_path at byte_offset.

    Returns the parsed dict.

    Raises:
        RawReadError:    If the file cannot be opened or the seek/read fails.
        CorruptionError: If the line at byte_offset is not valid JSON or is empty.
    """
    path = Path(file_path)
    if not path.exists():
        raise RawReadError(
            "reader: partition file not found: {}".format(file_path)
        )

    try:
        with path.open("rb") as fh:
            fh.seek(byte_offset)
            raw_line = fh.readline()
    except OSError as exc:
        raise RawReadError(
            "reader: failed to read {} at offset {}: {}".format(file_path, byte_offset, exc)
        ) from exc

    stripped = raw_line.strip()
    if not stripped:
        raise CorruptionError(
            "reader: empty or whitespace-only line at offset {} in {}".format(
                byte_offset, file_path
            )
        )

    try:
        return json.loads(stripped)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CorruptionError(
            "reader: JSON parse failure at offset {} in {}: {}".format(
                byte_offset, file_path, exc
            )
        ) from exc


def _query_session_index(session_id, db_path):
    """
    Return all index records for session_id ordered by sequence ascending.

    Returns list of (file_path, byte_offset, sequence) tuples.
    Returns empty list if session is not indexed.
    """
    if not db_path.exists():
        return []

    conn = _get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT file_path, byte_offset, sequence
            FROM raw_event_index
            WHERE session_id = ?
            ORDER BY sequence ASC
            """,
            (session_id,),
        ).fetchall()
    finally:
        conn.close()

    return [
        (row["file_path"], row["byte_offset"], row["sequence"])
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def read_event(event_id, index_db_path=None):
    """
    Read a single raw event record by event_id.

    Uses the index to locate the file and byte offset, then reads and decodes
    the raw record directly. The index is used only as a locator.

    Args:
        event_id:       UUID4 string to locate.
        index_db_path:  Override for the index DB path. Defaults to
                        $INNERLIGHT_ROOT/index/raw_event_index.db.

    Returns:
        The raw event record dict.

    Raises:
        KeyError:        If event_id is not found in the index.
        RawReadError:    If the partition file cannot be read.
        CorruptionError: If the record at the indexed offset is corrupt or
                         the event_id does not match the raw record.
    """
    from knowledge.memory.indexer import locate_event  # local import avoids circular

    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()
    location = locate_event(event_id, db_path)

    if location is None:
        raise KeyError("reader: event_id not found in index: {}".format(event_id))

    file_path, byte_offset = location
    record = _read_record_at(file_path, byte_offset)

    # Verify event_id matches -- index may be stale or point to wrong offset.
    if record.get("event_id") != event_id:
        raise CorruptionError(
            "reader: event_id mismatch at {}:{} -- "
            "index references {!r}, raw record has {!r}".format(
                file_path, byte_offset, event_id, record.get("event_id")
            )
        )

    return record


def read_session(session_id, index_db_path=None):
    """
    Reconstruct a full session from raw events using the index as locator.

    Events are returned in ascending sequence order. Corruption conditions
    (parse failures, sequence gaps, session_id mismatches, sequence mismatches)
    are detected and recorded in the result -- they are never silently dropped.

    Args:
        session_id:     Session to reconstruct.
        index_db_path:  Override for the index DB path. Defaults to
                        $INNERLIGHT_ROOT/index/raw_event_index.db.

    Returns:
        SessionReconstructionResult. If corrupt=True, corruption_details is
        non-empty and events contains all records that decoded successfully.
        Callers must check corrupt before treating events as a complete session.

    Raises:
        RawReadError: If a partition file at a known index location cannot be
                      opened or read. This is an infrastructure failure and
                      always propagates.

    Note:
        Individual CorruptionError conditions are captured in the result
        rather than raised, so the caller receives all available events
        alongside an explicit account of each failure.
    """
    db_path = Path(index_db_path) if index_db_path is not None else _default_index_db_path()
    index_rows = _query_session_index(session_id, db_path)

    events = []
    corruption_details = []
    expected_sequence = 0

    for file_path, byte_offset, sequence in index_rows:
        # Detect sequence gap.
        if sequence != expected_sequence:
            corruption_details.append(
                "reader: sequence gap in session {!r} -- "
                "expected {}, got {} "
                "(file: {}, offset: {})".format(
                    session_id, expected_sequence, sequence, file_path, byte_offset
                )
            )
            # Resume checking from just after this sequence.
            expected_sequence = sequence + 1
        else:
            expected_sequence += 1

        # Read raw record at indexed offset.
        # RawReadError propagates -- infrastructure failure, not data corruption.
        try:
            record = _read_record_at(file_path, byte_offset)
        except CorruptionError as exc:
            corruption_details.append(str(exc))
            continue

        # Verify session_id consistency.
        if record.get("session_id") != session_id:
            corruption_details.append(
                "reader: session_id mismatch at {}:{} -- "
                "index references {!r}, raw record has {!r}".format(
                    file_path, byte_offset, session_id, record.get("session_id")
                )
            )
            continue

        # Verify sequence consistency between index and raw record.
        if record.get("sequence") != sequence:
            corruption_details.append(
                "reader: sequence mismatch at {}:{} -- "
                "index has {}, raw record has {!r}".format(
                    file_path, byte_offset, sequence, record.get("sequence")
                )
            )
            continue

        events.append(record)

    return SessionReconstructionResult(
        session_id=session_id,
        events=events,
        event_count=len(events),
        corrupt=bool(corruption_details),
        corruption_details=corruption_details,
    )
