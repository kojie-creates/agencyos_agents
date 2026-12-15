"""
memory_core.types — WriteResult contract for the raw write layer.

WriteResult is the only return type from a successful append.
index_status is informational only — it does not affect write success semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


# Informational index status values.
# "pending"   — index update not yet attempted or in progress.
# "indexed"   — index update completed synchronously.
# "skipped"   — index update was not attempted (no indexer configured).
# "failed"    — index update failed; raw write still succeeded.
IndexStatus = Literal["pending", "indexed", "skipped", "failed"]


@dataclass(frozen=True)
class WriteResult:
    """
    Returned by writer.append() on successful raw event write.

    Attributes:
        event_id:      UUID4 string identifying this event record.
        session_id:    Session the event belongs to.
        user_id:       User the event belongs to.
        sequence:      Monotonic, zero-based per-session write sequence number.
                       Assigned inside the session lock.
        byte_offset:   Byte position in the JSONL file where this record begins.
        file_path:     Absolute path to the partition file written.
        index_status:  Informational only. Does not affect write success.
    """

    event_id: str
    session_id: str
    user_id: str
    sequence: int
    byte_offset: int
    file_path: str
    index_status: IndexStatus = "pending"
