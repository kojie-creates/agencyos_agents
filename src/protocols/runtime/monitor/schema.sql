-- MonitorRegistry persistence schema (WQ-UNI-3408)
-- Append-only verification history; inventory supports UPSERT on re-register.

CREATE TABLE IF NOT EXISTS monitor_inventory (
    monitor_id            TEXT PRIMARY KEY,
    target                TEXT NOT NULL,
    owner                 TEXT NOT NULL,
    dual_role_authorized  INTEGER NOT NULL DEFAULT 0,
    registered_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS verification_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id    TEXT NOT NULL REFERENCES monitor_inventory(monitor_id),
    target        TEXT NOT NULL,
    status        TEXT NOT NULL,
    observed_at   TEXT NOT NULL,
    evidence      TEXT NOT NULL DEFAULT '{}',
    notes         TEXT,
    verifier      TEXT NOT NULL,
    recorded_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_vh_monitor_id
    ON verification_history(monitor_id);
