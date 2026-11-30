-- ==================================================
-- FILE NAME: governance_event_assessments.sql
-- DESCRIPTION: Records the final assessment outcome for a given evidence item against a rule set.
-- This table synthesizes the raw evidence into an actionable, auditable conclusion (PASS/FAIL).
-- ==================================================

CREATE TABLE IF NOT EXISTS governance_event_assessments (
    assessment_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_item_uuid UUID REFERENCES governance_event_items(item_uuid) ON DELETE CASCADE,
    rule_uuid UUID REFERENCES csmm_rules(rule_uuid) ON DELETE SET NULL, -- Which rule was assessed against
    assessment_context VARCHAR(255) NOT NULL, -- Contextual ID (e.g., "UserSession-XYZ")
    score NUMERIC(4, 2) DEFAULT 1.0 CHECK (score BETWEEN 0 AND 1),
    is_compliant BOOLEAN NOT NULL, -- TRUE if the evidence satisfied the rule's requirement
    assessment_details JSONB, -- Detailed PASS/FAIL rationale for auditing
    assessed_by VARCHAR(255) NOT NULL,
    assessment_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE governance_event_assessments IS 'Records the final compliance assessment result linking evidence to rules.';