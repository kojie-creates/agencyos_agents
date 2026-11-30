-- WQ-UNI-147: Action Attribution & Accountability Tracking
-- Migration 004: action_attribution_log table
-- Append-only audit log for event intake actions with RBAC role context.

CREATE TABLE IF NOT EXISTS action_attribution_log (
  id              bigserial primary key,
  action_id       text not null unique,   -- stable UUID per action event
  session_id      text not null,          -- event intake session
  user_id         text,                   -- actor user identifier (nullable for system)
  role            text,                   -- OnboardingRole value at action time
  action_type     text not null,          -- one of the enumerated trackable action types
  field_id        text,                   -- event field involved (if applicable)
  previous_value  text,                   -- JSON snapshot of prior state (if applicable)
  new_value       text,                   -- JSON snapshot of new state (if applicable)
  metadata        jsonb default '{}'::jsonb, -- additional context (jurisdiction, system_id, etc.)
  occurred_at     timestamptz not null,    -- ISO8601 UTC, when the action occurred
  recorded_at     timestamptz default now(), -- when the record was written
  correlation_id  text                    -- groups related actions (e.g., same evaluation run)
);

-- Append-only enforcement: no UPDATE or DELETE allowed on this table
CREATE OR REPLACE FUNCTION disallow_action_attribution_modification()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION 'action_attribution_log is append-only: UPDATE and DELETE are not permitted';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS prevent_action_attribution_update ON action_attribution_log;
CREATE TRIGGER prevent_action_attribution_update
  BEFORE UPDATE ON action_attribution_log
  FOR EACH ROW EXECUTE FUNCTION disallow_action_attribution_modification();

DROP TRIGGER IF EXISTS prevent_action_attribution_delete ON action_attribution_log;
CREATE TRIGGER prevent_action_attribution_delete
  BEFORE DELETE ON action_attribution_log
  FOR EACH ROW EXECUTE FUNCTION disallow_action_attribution_modification();

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS action_attribution_log_session_idx ON action_attribution_log (session_id);
CREATE INDEX IF NOT EXISTS action_attribution_log_user_idx   ON action_attribution_log (user_id);
CREATE INDEX IF NOT EXISTS action_attribution_log_time_idx   ON action_attribution_log (occurred_at);
CREATE INDEX IF NOT EXISTS action_attribution_log_type_idx   ON action_attribution_log (action_type);
