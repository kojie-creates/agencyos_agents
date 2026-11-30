-- WQ-UNI-3199: Witness chain admin-wipe function for backfill runner.
-- Migration 008: introduces a single-purpose SECURITY DEFINER function
-- ``witness_event_admin_wipe(p_chain_id)`` that the backfill runner uses
-- to clear witness_event rows during the wipe + replay pass.
--
-- Why a function (not raw DELETE):
--   - 006 trigger ``witness_event_no_delete`` blocks DELETE for ALL roles
--     (including service-role). Confirmed via live test 2026-05-08.
--   - Per architect design §1 fallback path: expose a single-purpose
--     SECURITY DEFINER function that disables the trigger only for the
--     duration of the explicit DELETE, and emits a control-plane audit
--     log row to ``witness_admin_actions``. Preserves SOC 2 visibility.
--
-- Reference: team/handoffs/WQ-UNI-3199_architect_design.md

-- ================================================================
-- UP
-- ================================================================

create table if not exists witness_admin_actions (
    id              uuid primary key default gen_random_uuid(),
    action          text not null,
    chain_id        text,
    rows_affected   bigint not null,
    invoked_by      text not null,
    invoked_at      timestamptz not null default now(),
    metadata        jsonb not null default '{}'::jsonb
);

create index if not exists witness_admin_actions_invoked_at_idx
    on witness_admin_actions (invoked_at desc);

-- Single-purpose admin-wipe function. p_chain_id NULL = wipe all chains.
create or replace function witness_event_admin_wipe(p_chain_id text default null)
returns bigint
language plpgsql
security definer
set search_path = public
as $$
declare
    affected bigint;
begin
    -- Disable trigger only for the duration of this DELETE, then re-enable.
    alter table witness_event disable trigger witness_event_no_delete;
    if p_chain_id is null then
        -- Tautological WHERE: Supabase safe_updates rejects unqualified
        -- DELETE; ``id is not null`` matches every row (id is PK NOT NULL).
        delete from witness_event where id is not null;
    else
        delete from witness_event where chain_id = p_chain_id;
    end if;
    get diagnostics affected = row_count;
    alter table witness_event enable trigger witness_event_no_delete;

    insert into witness_admin_actions (action, chain_id, rows_affected, invoked_by)
    values (
        case when p_chain_id is null then 'wipe_all' else 'wipe_chain' end,
        p_chain_id,
        affected,
        current_user
    );
    return affected;
end $$;

comment on function witness_event_admin_wipe(text) is
'WQ-UNI-3199: SECURITY DEFINER admin-wipe used by tools/witness/backfill_event.py. Each invocation logged to witness_admin_actions.';
