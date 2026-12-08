-- WQ-UNI-3195: Witness primitive on event submit success
-- Migration 006: append-only ``witness_event`` table holding hash-chained
-- testimony records for successful event submits. Anchors competitive
-- moat #3 (tamper-evident audit) on the customer-facing flow.
--
-- Architecture:
--   - One chain per customer: ``chain_id = 'event:<customer_id>'``.
--   - sequence_no monotonic per chain_id, starts at 1.
--   - Each row's prior_chain_hash equals the chain_hash of its
--     immediate predecessor; first row = "0"*64 (WITNESS_GENESIS_HASH).
--   - chain_hash is SHA-256 hex digest of canonical-JSON encoding of
--     the testimony payload (sorted keys, no whitespace, UTF-8).
--   - Append-only: no UPDATE / DELETE in normal flow. Trigger blocks
--     mutations on existing rows.
--
-- Reference: team/handoffs/WQ-UNI-3195_architect_design.md

-- ================================================================
-- UP
-- ================================================================

create table if not exists witness_event (
    id                uuid primary key default gen_random_uuid(),
    chain_id          text not null,
    sequence_no       bigint not null,
    prior_chain_hash  text not null,
    chain_hash        text not null,
    payload           jsonb not null,
    submitted_at      timestamptz not null,
    created_at        timestamptz not null default now(),
    constraint witness_event_chain_seq_unique unique (chain_id, sequence_no),
    constraint witness_event_chain_hash_unique unique (chain_hash)
);

create index if not exists witness_event_chain_idx
    on witness_event (chain_id, sequence_no);
create index if not exists witness_event_submitted_at_idx
    on witness_event (submitted_at);

-- Append-only trigger: reject UPDATE / DELETE on existing rows.
create or replace function witness_event_block_mutation()
returns trigger as $$
begin
    raise exception 'witness_event is append-only; % rejected on row id=%',
        TG_OP, OLD.id
        using hint = 'Witness testimony records must not be mutated. '
                     'Replay corrections via a new row referencing the '
                     'corrupted prior_chain_hash explicitly.';
end;
$$ language plpgsql;

drop trigger if exists witness_event_no_update on witness_event;
create trigger witness_event_no_update
    before update on witness_event
    for each row
    execute function witness_event_block_mutation();

drop trigger if exists witness_event_no_delete on witness_event;
create trigger witness_event_no_delete
    before delete on witness_event
    for each row
    execute function witness_event_block_mutation();

-- ================================================================
-- DOWN
-- ================================================================

drop trigger if exists witness_event_no_update on witness_event;
drop trigger if exists witness_event_no_delete on witness_event;
drop function if exists witness_event_block_mutation();
drop index if exists witness_event_submitted_at_idx;
drop index if exists witness_event_chain_idx;
drop table if exists witness_event;
