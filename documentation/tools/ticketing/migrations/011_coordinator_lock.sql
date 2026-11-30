-- WQ-UNI-3444: advisory coordinator lock columns.

alter table tickets
  add column if not exists active_coordinator text,
  add column if not exists coordinator_lock_expires_at timestamptz;

create index if not exists tickets_coordinator_lock_idx
  on tickets (active_coordinator, coordinator_lock_expires_at);
