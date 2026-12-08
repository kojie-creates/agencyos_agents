-- WQ-UNI-3112: Handoff Enforcement for Ticket Closure
-- Migration 005: DB trigger that prevents setting status='closed' when no
-- handoff row exists for the ticket. Defense-in-depth layer covering
-- direct REST API / SQL paths that bypass the TicketingClient.
--
-- REQ-3112-005: Trigger rejects UPDATE without handoff
-- REQ-3112-006: Trigger accepts status='closed' when handoff exists
-- REQ-3112-010: Migration is reversible (down-migration below)

-- ================================================================
-- UP
-- ================================================================

create or replace function enforce_handoff_before_close()
returns trigger as $$
begin
  if NEW.status = 'closed' and (OLD.status IS DISTINCT FROM 'closed') then
    if not exists (select 1 from handoffs where wq_id = NEW.wq_id) then
      raise exception 'Cannot close ticket %: no handoff rows exist in handoffs table.', NEW.wq_id
        using hint = 'Insert a handoff row before setting status to closed.';
    end if;
  end if;
  return NEW;
end;
$$ language plpgsql;

drop trigger if exists enforce_handoff_before_close on tickets;
create trigger enforce_handoff_before_close
  before update on tickets
  for each row
  when (NEW.status IS DISTINCT FROM OLD.status)
  execute function enforce_handoff_before_close();

-- ================================================================
-- DOWN
-- ================================================================

drop trigger if exists enforce_handoff_before_close on tickets;
drop function if exists enforce_handoff_before_close();
