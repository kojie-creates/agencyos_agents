-- ==================================================
-- Migration: csmm_event_domains - Event Categorization Table
-- Phase 2B Supporting Tables
-- ==================================================

-- Create event domain categorization table
CREATE TABLE IF NOT EXISTS csmm_event_domains (
    domain_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    domain_code VARCHAR(50) NOT NULL UNIQUE,
    domain_name VARCHAR(255) NOT NULL,
    parent_domain_id UUID REFERENCES csmm_event_domains(domain_id),  -- Hierarchical support
    description TEXT,
    category VARCHAR(100),
    severity_level SMALLINT CHECK (severity_level >= 1 AND severity_level <= 4),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Create indexes for common queries
CREATE INDEX idx_csmm_event_domains_code ON csmm_event_domains(domain_code);
CREATE INDEX idx_csmm_event_domains_category ON csmm_event_domains(category);
CREATE INDEX idx_csmm_event_domains_parent ON csmm_event_domains(parent_domain_id);
CREATE INDEX idx_csmm_event_domains_active ON csmm_event_domains(is_active);

-- Add comments
COMMENT ON TABLE csmm_event_domains IS 'Event categorization domains for event classification';
COMMENT ON COLUMN csmm_event_domains.domain_code IS 'Short code (e.g., STATE_CHANGE, VALIDATION_RESULT)';
COMMENT ON COLUMN csmm_event_domains.parent_domain_id IS 'Supports hierarchical domain structure';

