-- WQ-UNI-3195: Witness primitive on EVF submit success
-- Migration 006: append-only ``witness_evf`` table holding hash-chained
-- testimony records for successful EVF submits. Anchors competitive
-- moat #3 (tamper-evident audit) on the customer-facing flow.
--
-- Architecture:
--   - One chain per customer: ``chain_id = 'evf:<customer_id>'``.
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

create table if not exists witness_evf (
    id                uuid primary key default gen_random_uuid(),
    chain_id          text not null,
    sequence_no       bigint not null,
    prior_chain_hash  text not null,
    chain_hash        text not null,
    payload           jsonb not null,
    submitted_at      timestamptz not null,
    created_at        timestamptz not null default now(),
    constraint witness_evf_chain_seq_unique unique (chain_id, sequence_no),
    constraint witness_evf_chain_hash_unique unique (chain_hash)
);

create index if not exists witness_evf_chain_idx
    on witness_evf (chain_id, sequence_no);
create index if not exists witness_evf_submitted_at_idx
    on witness_evf (submitted_at);

-- Append-only trigger: reject UPDATE / DELETE on existing rows.
create or replace function witness_evf_block_mutation()
returns trigger as $$
begin
    raise exception 'witness_evf is append-only; % rejected on row id=%',
        TG_OP, OLD.id
        using hint = 'Witness testimony records must not be mutated. '
                     'Replay corrections via a new row referencing the '
                     'corrupted prior_chain_hash explicitly.';
end;
$$ language plpgsql;

drop trigger if exists witness_evf_no_update on witness_evf;
create trigger witness_evf_no_update
    before update on witness_evf
    for each row
    execute function witness_evf_block_mutation();

drop trigger if exists witness_evf_no_delete on witness_evf;
create trigger witness_evf_no_delete
    before delete on witness_evf
    for each row
    execute function witness_evf_block_mutation();

-- ================================================================
-- DOWN
-- ================================================================

drop trigger if exists witness_evf_no_update on witness_evf;
drop trigger if exists witness_evf_no_delete on witness_evf;
drop function if exists witness_evf_block_mutation();
drop index if exists witness_evf_submitted_at_idx;
drop index if exists witness_evf_chain_idx;
drop table if exists witness_evf;
