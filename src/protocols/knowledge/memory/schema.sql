-- memory_core/schema.sql — SQLite schema for the raw event index.
--
-- This index is derived and rebuildable from raw JSONL files.
-- It is NEVER a source of truth. Raw write success does not depend on index state.
-- The index can be deleted and fully rebuilt at any time via indexer.rebuild_index().
--
-- Columns:
--   event_id     — UUID4, primary key. Matches envelope field.
--   session_id   — Session the event belongs to.
--   user_id      — User the event belongs to.
--   timestamp    — ISO 8601 string from payload.when. Nullable (older records may omit).
--   sequence     — Monotonic per-session write sequence. Assigned by writer.
--   file_path    — Absolute path to the partition JSONL file containing this event.
--   byte_offset  — Byte position in file_path where this event's JSON line begins.

CREATE TABLE IF NOT EXISTS raw_event_index (
    event_id    TEXT    NOT NULL PRIMARY KEY,
    session_id  TEXT    NOT NULL,
    user_id     TEXT    NOT NULL,
    timestamp   TEXT,
    sequence    INTEGER NOT NULL,
    file_path   TEXT    NOT NULL,
    byte_offset INTEGER NOT NULL
);

-- Lookup by session (primary read pattern: reconstruct a session).
CREATE INDEX IF NOT EXISTS idx_raw_session
    ON raw_event_index (session_id);

-- Lookup by user (all events for a user across sessions).
CREATE INDEX IF NOT EXISTS idx_raw_user
    ON raw_event_index (user_id);

-- Lookup by timestamp range.
CREATE INDEX IF NOT EXISTS idx_raw_timestamp
    ON raw_event_index (timestamp);

-- Composite: session ordered by sequence (session reconstruction pattern).
CREATE INDEX IF NOT EXISTS idx_raw_session_sequence
    ON raw_event_index (session_id, sequence);
