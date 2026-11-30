-- WQ-UNI-3548-CHILD-09b: Witness primitive for governed-action lifecycle.
-- Migration 015: append-only ``witness_governed_action`` table holding
-- hash-chained testimony records for finalised governed-action decisions.
--
-- Architecture (per WQ-UNI-3553):
--   - One chain per tenant: ``chain_id = 'governed_action:<tenant_id>'``.
--   - sequence_no monotonic per chain_id, starts at 1.
--   - Each row's prior_chain_hash equals the chain_hash of its
--     immediate predecessor; first row = "0"*64 (WITNESS_GENESIS_HASH).
--   - payload jsonb contains ``trace_id`` at the top level, enabling
--     by-trace lookup via ``payload->>'trace_id' = eq.{trace_id}``.
--   - Append-only: no UPDATE / DELETE in normal flow. Trigger blocks
--     mutations on existing rows.
--
-- Reference: team/handoffs/WQ-UNI-3553_architect_design.md §2.2

-- ================================================================
-- UP
-- ================================================================

create table if not exists witness_governed_action (
    id                uuid primary key default gen_random_uuid(),
    chain_id          text not null,
    sequence_no       bigint not null,
    prior_chain_hash  text not null,
    chain_hash        text not null,
    payload           jsonb not null,
    decided_at        timestamptz not null,
    created_at        timestamptz not null default now(),
    constraint witness_ga_chain_seq_unique unique (chain_id, sequence_no),
    constraint witness_ga_chain_hash_unique unique (chain_hash)
);

create index if not exists witness_ga_chain_idx
    on witness_governed_action (chain_id, sequence_no);
create index if not exists witness_ga_decided_at_idx
    on witness_governed_action (decided_at);
create index if not exists witness_ga_trace_idx
    on witness_governed_action ((payload->>'trace_id'));

-- Append-only trigger: reject UPDATE / DELETE on existing rows.
create or replace function witness_governed_action_block_mutation()
returns trigger as $$
begin
    raise exception 'witness_governed_action is append-only; % rejected on row id=%',
        TG_OP, OLD.id
        using hint = 'Governed-action testimony records must not be mutated. '
                     'Replay corrections via a new row referencing the '
                     'corrupted prior_chain_hash explicitly.';
end;
$$ language plpgsql;

drop trigger if exists witness_governed_action_no_update on witness_governed_action;
create trigger witness_governed_action_no_update
    before update on witness_governed_action
    for each row
    execute function witness_governed_action_block_mutation();

drop trigger if exists witness_governed_action_no_delete on witness_governed_action;
create trigger witness_governed_action_no_delete
    before delete on witness_governed_action
    for each row
    execute function witness_governed_action_block_mutation();

-- ================================================================
-- DOWN (manual; production deployments should never run this)
-- ================================================================
-- drop trigger if exists witness_governed_action_no_delete on witness_governed_action;
-- drop trigger if exists witness_governed_action_no_update on witness_governed_action;
-- drop function if exists witness_governed_action_block_mutation();
-- drop index if exists witness_ga_trace_idx;
-- drop index if exists witness_ga_decided_at_idx;
-- drop index if exists witness_ga_chain_idx;
-- drop table if exists witness_governed_action;
