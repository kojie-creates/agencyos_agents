# The machine-sanitized payload must be run sequentially by an external script wrapper (e.g., bash/psql).
# This file contains absolutely no comments or explanatory text.

-- Phase I: Foundation
database/migration_scripts/merged/001_create_state_machine.sql

-- Phase II: Governance Rule Engine Setup
database/migration_scripts/merged/06_create_canonical_rules.sql
database/migration_scripts/merged/08_create_event_domain_configurations.sql
database/migration_scripts/merged/07_create_rule_evidence_links.sql
database/migration_scripts/merged/10_create_governance_assessments.sql
database/migration_scripts/merged/09_create_governance_evidence_core.sql

-- Actor Registry (Manual setup required)
CREATE TABLE IF NOT EXISTS system_actors (
    actor_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id VARCHAR(255) UNIQUE NOT NULL,
    actor_type VARCHAR(50) NOT NULL CHECK (actor_type IN ('SERVICE', 'HUMAN', 'SYSTEM')),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Phase III: Interaction & Audit Layers
database/migration_scripts/merged/03_create_interactions_schema.sql
database/migration_scripts/merged/03_create_violation_logging_table.sql

-- Phase IV: The Contract Law Layer (Enforcement Triggers)
database/migration_scripts/merged/04_1_add_interactions_triggers.sql

-- Phase V: Top-Level State Controls (The Final Gate)
database/migration_scripts/merged/05_add_state_machine_and_evidence_triggers.sql