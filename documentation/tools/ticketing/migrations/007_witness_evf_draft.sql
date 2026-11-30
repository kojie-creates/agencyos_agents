-- WQ-UNI-3198: Witness primitive on event_session.draft_saved
-- Migration 007: append-only ``witness_event_draft`` table holding hash-chained
-- testimony records for successful draft saves. Mirrors 006 (witness_event)
-- but partitioned on a separate chain (chain_id = 'event_draft:<customer_id>').
--
-- Architecture:
--   - One draft chain per customer: ``chain_id = 'event_draft:<customer_id>'``.
--   - sequence_no monotonic per chain_id, starts at 1.
--   - Each row's prior_chain_hash equals the chain_hash of its
--     immediate predecessor; first row = "0"*64 (WITNESS_GENESIS_HASH).
--   - chain_hash is SHA-256 hex digest of canonical-JSON encoding of
--     the eventDraftSavedTestimony payload (sorted keys, no whitespace, UTF-8).
--   - Append-only: trigger blocks UPDATE / DELETE.
--   - Coexists with witness_event for the same customer; the two chains
--     are queried independently.
--
-- Reference: team/handoffs/WQ-UNI-3198_architect_design.md

-- ================================================================
-- UP
-- ================================================================

create table if not exists witness_event_draft (
    id                uuid primary key default gen_random_uuid(),
    chain_id          text not null,
    sequence_no       bigint not null,
    prior_chain_hash  text not null,
    chain_hash        text not null,
    payload           jsonb not null,
    saved_at          timestamptz not null,
    created_at        timestamptz not null default now(),
    constraint witness_event_draft_chain_seq_unique unique (chain_id, sequence_no),
    constraint witness_event_draft_chain_hash_unique unique (chain_hash)
);

create index if not exists witness_event_draft_chain_idx
    on witness_event_draft (chain_id, sequence_no);
create index if not exists witness_event_draft_saved_at_idx
    on witness_event_draft (saved_at);

-- Append-only trigger: reject UPDATE / DELETE on existing rows.
create or replace function witness_event_draft_block_mutation()
returns trigger as $$
begin
    raise exception 'witness_event_draft is append-only; % rejected on row id=%',
        TG_OP, OLD.id
        using hint = 'Witness testimony records must not be mutated. '
                     'Replay corrections via a new row referencing the '
                     'corrupted prior_chain_hash explicitly.';
end;
$$ language plpgsql;

drop trigger if exists witness_event_draft_no_update on witness_event_draft;
create trigger witness_event_draft_no_update
    before update on witness_event_draft
    for each row
    execute function witness_event_draft_block_mutation();

drop trigger if exists witness_event_draft_no_delete on witness_event_draft;
create trigger witness_event_draft_no_delete
    before delete on witness_event_draft
    for each row
    execute function witness_event_draft_block_mutation();
