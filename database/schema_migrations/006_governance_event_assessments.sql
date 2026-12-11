-- ==================================================
-- Migration: governance_event_assessments - Event Assessments Table
-- Phase 2B Supporting Tables
-- ==================================================

-- Create event assessments table
CREATE TABLE IF NOT EXISTS governance_event_assessments (
    assessment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID REFERENCES governance_event_items(event_id) ON DELETE CASCADE,
    
    -- Assessment type
    assessment_type VARCHAR(100) NOT NULL,  -- COMPLIANCE_CHECK, RISK_ASSESSMENT, IMPACT_ANALYSIS, etc.
    
    -- Assessment data
    rule_id UUID REFERENCES csmm_rules(rule_id),  -- Rule being assessed
    assessment_result TEXT,  -- PASS, FAIL, CONDITIONAL_PASS with notes
    confidence_score DECIMAL(3,2) DEFAULT 1.0,  -- Confidence in assessment (0-1 scale)
    
    -- Evidence linkage
    evidence_items JSONB DEFAULT '[]',  -- List of supporting evidence IDs
    
    -- Assessment metadata
    assessed_by VARCHAR(255),  -- User/system that performed assessment
    assessment_method VARCHAR(255),  -- Automated, Manual, Hybrid
    notes TEXT,
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    reviewed_at TIMESTAMP WITH TIME ZONE,
    reviewed_by VARCHAR(255)
);

-- Create indexes for common queries
CREATE INDEX idx_governance_assessments_event ON governance_event_assessments(event_id);
CREATE INDEX idx_governance_assessments_type ON governance_event_assessments(assessment_type);
CREATE INDEX idx_governance_assessments_rule ON governance_event_assessments(rule_id);
CREATE INDEX idx_governance_assessments_result ON governance_event_assessments(assessment_result);

-- Add comments
COMMENT ON TABLE governance_event_assessments IS 'Event assessments with compliance checks and risk analysis';
COMMENT ON COLUMN governance_event_assessments.assessment_type IS 'Type of assessment (COMPLIANCE_CHECK, RISK_ASSESSMENT, etc.)';
COMMENT ON COLUMN governance_event_assessments.assessment_result IS 'Result: PASS, FAIL, or CONDITIONAL_PASS with notes';
COMMENT ON COLUMN governance_event_assessments.confidence_score IS 'Confidence level in the assessment result (0-1 scale)';

