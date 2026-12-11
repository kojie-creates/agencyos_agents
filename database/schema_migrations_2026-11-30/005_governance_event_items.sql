-- ==================================================
-- Migration: governance_event_items - Governance Events Table
-- Phase 2B Supporting Tables
-- ==================================================

-- Create governance events table
CREATE TABLE IF NOT EXISTS governance_event_items (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    domain_id UUID REFERENCES csmm_event_domains(domain_id),
    event_type VARCHAR(100) NOT NULL,  -- STATE_CHANGE, VALIDATION_COMPLETE, VIOLATION_DETECTED, etc.
    
    -- Event data as JSON (flexible schema for different event types)
    event_payload JSONB NOT NULL,
    
    -- Timestamps
    occurred_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMP WITH TIME ZONE,  -- When Runner Service processes this event
    
    -- Message bus linkage removed - now uses RabbitMQ directly
    message_uuid UUID,  -- Optional link to external message tracking (can be populated by application)
    
    -- Processing metadata
    processing_stage VARCHAR(50),  -- RECEIVED, VALIDATING, COMMITTING, COMPLETED
    stage_timestamp TIMESTAMP WITH TIME ZONE,
    
    -- Tracking
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

COMMENT ON TABLE governance_event_items IS 'Stores all governance events with processing stage tracking. Message Bus writes; RunnerService updates stages.';

-- Indexes
CREATE INDEX idx_governance_event_type ON governance_event_items(event_type);
CREATE INDEX idx_governance_event_processing ON governance_event_items(processing_stage, stage_timestamp);
