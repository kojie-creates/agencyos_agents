-- WQ-UNI-3206: Reflect artefact persistence
-- Migration 009: append-only ``reflect_artefacts`` table holding all
-- Reflect output artefacts (drift signals, trust scores, incident
-- retrospectives, policy feedback, model refresh events, intelligence
-- patterns) for dashboard consumption and operator review.
--
-- Architecture:
--   - Single generic table with artefact_type discriminator.
--   - agent_id enables per-agent queries (most common access pattern).
--   - payload is free-form JSONB for artefact-type-specific fields.
--   - Append-only: no UPDATE / DELETE in normal flow.
--
-- ================================================================
-- UP
-- ================================================================

create table if not exists reflect_artefacts (
    id                uuid primary key default gen_random_uuid(),
    artefact_type     text not null,
    agent_id          text not null default '',
    payload           jsonb not null,
    detected_at       timestamptz not null,
    created_at        timestamptz not null default now()
);

-- Index for per-agent queries (most common access pattern).
create index if not exists idx_reflect_artefacts_agent
    on reflect_artefacts (agent_id, detected_at desc);

-- Index for artefact-type scoped queries (dashboard filters).
create index if not exists idx_reflect_artefacts_type
    on reflect_artefacts (artefact_type, detected_at desc);

-- ================================================================
-- DOWN
-- ================================================================

drop table if exists reflect_artefacts;
