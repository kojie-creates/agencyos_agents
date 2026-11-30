-- ==================================================
-- FILE NAME: csmm_event_domains.sql
-- DESCRIPTION: Defines the scope and configuration for core event types (EVENT domains).
-- Used to classify incoming data streams and enforce domain-specific contracts.
-- ==================================================

CREATE TABLE IF NOT EXISTS csmm_event_domains (
    domain_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    domain_name VARCHAR(100) UNIQUE NOT NULL, -- e.g., 'FINANCIAL', 'LOGISTICS', 'HR'
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    schema_version VARCHAR(50) DEFAULT 'v1.0',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE csmm_event_domains IS 'The master configuration table for all recognized event domains within AgencyOS.';