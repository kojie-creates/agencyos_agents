-- WQ-UNI-3464: per-tenant NIST AI RMF profiles
CREATE TABLE IF NOT EXISTS nist_ai_rmf_profiles (
    profile_id      text PRIMARY KEY,
    tenant_id       text NOT NULL,
    profile_type    text NOT NULL CHECK (profile_type IN ('CURRENT', 'TARGET')),
    payload         jsonb NOT NULL,
    author          text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_nist_ai_rmf_profiles_tenant_type
    ON nist_ai_rmf_profiles (tenant_id, profile_type);

CREATE UNIQUE INDEX IF NOT EXISTS uq_nist_ai_rmf_profiles_tenant_type
    ON nist_ai_rmf_profiles (tenant_id, profile_type);
