-- WQ-UNI-3379: Risky Action Authority and Override Registry
-- Migration 002: authority_grant table with authority_kind and org_level enums
--
-- Apply via: psql $DATABASE_URL -f 002_authority_registry.sql

-- ---------------------------------------------------------------------------
-- Enum: authority_kind
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE authority_kind AS ENUM (
        'approve',
        'release',
        'override',
        'unblock',
        'accept_risk'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- ---------------------------------------------------------------------------
-- Enum: org_level
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE org_level AS ENUM (
        'self',
        'team',
        'department',
        'tenant'
    );
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- ---------------------------------------------------------------------------
-- Table: authority_grant
-- Maps approve/release/override/unblock/risk-accept authority to
-- action class, data class, workflow, org level, and compliance responsibility.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS authority_grant (
    id                       UUID PRIMARY KEY,
    tenant_id                UUID NOT NULL,
    grantee_operator_id      UUID,
    grantee_role_id          UUID,
    authority_kind           authority_kind NOT NULL,
    action_class             TEXT NOT NULL,
    data_class               TEXT NOT NULL,
    workflow_id              UUID,
    org_level                org_level NOT NULL,
    compliance_responsibility TEXT,
    effective_from           TIMESTAMPTZ NOT NULL,
    effective_until          TIMESTAMPTZ,
    revoked_at               TIMESTAMPTZ,
    revoked_reason           TEXT,

    CONSTRAINT chk_authority_grant_grantee
        CHECK ((grantee_operator_id IS NOT NULL) <> (grantee_role_id IS NOT NULL))
);

-- ---------------------------------------------------------------------------
-- Index: (tenant_id, authority_kind, action_class, data_class)
-- Primary lookup path for resolve_authority() matching.
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_authority_grant_lookup
    ON authority_grant (tenant_id, authority_kind, action_class, data_class);

-- ---------------------------------------------------------------------------
-- Index: tenant-scoped expiry check
-- ---------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_authority_grant_tenant_expiry
    ON authority_grant (tenant_id, effective_until)
    WHERE effective_until IS NOT NULL;
