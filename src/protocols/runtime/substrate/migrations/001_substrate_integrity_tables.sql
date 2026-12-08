-- WQ-UNI-3062: Substrate Integrity Gate persistence tables
-- Migration 001: substrate_rejections + substrate_integrity_tokens

create table if not exists substrate_rejections (
  rejection_id    text primary key,
  manifest_hash   text not null,
  system_id       text not null,
  schema_id       text not null,
  verdict         text not null,         -- 'block' | 'flag'
  blocked_at      text,                  -- stage name that caused block
  stage_results   jsonb not null,        -- full array of StageResult
  evaluated_at    timestamptz not null,
  created_at      timestamptz default now()
);

create table if not exists substrate_integrity_tokens (
  token_id        text primary key,      -- the integrity_token value (UUIDv4)
  manifest_hash   text not null,
  system_id       text not null,
  verdict         text not null,
  expires_at      timestamptz not null,  -- TTL: 1 hour
  created_at      timestamptz default now()
);

create index if not exists substrate_rejections_manifest_idx
  on substrate_rejections (manifest_hash);

create index if not exists substrate_rejections_system_idx
  on substrate_rejections (system_id);

create index if not exists substrate_integrity_tokens_expires_idx
  on substrate_integrity_tokens (expires_at);
