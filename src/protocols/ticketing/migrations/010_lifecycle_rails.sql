-- Lifecycle rails: make full lifecycle and no-sprawl defaults explicit.

alter table tickets
  add column if not exists lifecycle_mode text not null default 'full',
  add column if not exists split_allowed boolean not null default false,
  add column if not exists split_approved_by text,
  add column if not exists closure_requires_qa boolean not null default true,
  add column if not exists closure_requires_rtk boolean not null default true;

create index if not exists tickets_lifecycle_mode_idx on tickets (lifecycle_mode);
create index if not exists tickets_split_allowed_idx on tickets (split_allowed);

create or replace function enforce_ticket_split_approval() returns trigger as $$
begin
  if new.split_allowed = true and coalesce(new.split_approved_by, '') = '' then
    raise exception 'split_allowed requires split_approved_by for ticket %', new.wq_id;
  end if;
  return new;
end;
$$ language plpgsql;

drop trigger if exists enforce_ticket_split_approval on tickets;
create trigger enforce_ticket_split_approval before insert or update on tickets
  for each row execute function enforce_ticket_split_approval();
