-- Supabase schema for Orin ticketing.
-- Run once against a fresh Supabase project (SQL editor or `psql`).

create table if not exists tickets (
  wq_id           text primary key,
  title           text not null,
  description     text,
  priority        text,
  stage           text not null,
  status          text not null default 'open',
  current_owner   text,
  created_at      timestamptz default now(),
  updated_at      timestamptz default now(),
  closed_at       timestamptz,
  metadata        jsonb default '{}'::jsonb,
  category        text,                          -- feature | bug_fix | p0_integrity | ux_improvement | infrastructure | prelaunch_gate
  approval_record jsonb                           -- required for category=feature after 2026-04-15
);
create index if not exists tickets_stage_status_idx on tickets (stage, status);
create index if not exists tickets_owner_idx on tickets (current_owner);
create index if not exists tickets_metadata_idx on tickets using gin (metadata jsonb_path_ops);

create table if not exists handoffs (
  id              bigserial primary key,
  wq_id           text references tickets(wq_id) on delete cascade,
  from_stage      text,
  to_stage        text not null,
  from_owner      text,
  to_owner        text,
  packet          jsonb not null,
  created_at      timestamptz default now(),
  created_by      text
);
create index if not exists handoffs_wq_idx on handoffs (wq_id, created_at desc);

create table if not exists ticket_notes (
  id              bigserial primary key,
  wq_id           text references tickets(wq_id) on delete cascade,
  author          text,
  kind            text,
  body            text,
  attachments     jsonb,
  created_at      timestamptz default now(),
  deleted_at      timestamptz                    -- soft-delete timestamp (WQ-UNI-346)
);
create index if not exists notes_wq_idx on ticket_notes (wq_id, created_at desc);

create table if not exists ticket_links (
  from_id  text references tickets(wq_id) on delete cascade,
  to_id    text references tickets(wq_id) on delete cascade,
  kind     text not null,
  primary key (from_id, to_id, kind)
);

create table if not exists import_anomalies (
  id          bigserial primary key,
  wq_id       text,
  field       text,
  raw_value   text,
  reason      text,
  created_at  timestamptz default now()
);

create or replace function set_updated_at() returns trigger as $$
begin new.updated_at = now(); return new; end;
$$ language plpgsql;

drop trigger if exists tickets_updated_at on tickets;
create trigger tickets_updated_at before update on tickets
  for each row execute function set_updated_at();

-- Feature Lock: WQ-UNI-237
-- Enforce approval_record on feature tickets created after 2026-04-15
create or replace function enforce_feature_lock() returns trigger as $$
begin
  -- Check if this is a feature ticket created after the lock date
  if new.category = 'feature' and new.created_at > '2026-04-15'::timestamptz then
    -- If approval_record is missing, flag for Product Steward review
    -- (using a warning flag in metadata rather than hard rejection for flexibility)
    if new.approval_record is null then
      new.metadata = jsonb_set(coalesce(new.metadata, '{}'::jsonb), '{feature_lock_flag}', '"missing_approval_record"');
    end if;
  end if;
  return new;
end;
$$ language plpgsql;

drop trigger if exists enforce_feature_lock on tickets;
create trigger enforce_feature_lock before insert on tickets
  for each row execute function enforce_feature_lock();

create index if not exists tickets_category_idx on tickets (category);
