database/migration_scripts/001_create_state_machine.sql
database/migration_scripts/06_create_canonical_rules.sql
database/migration_scripts/08_create_event_domain_configurations.sql
database/migration_scripts/07_create_rule_evidence_links.sql
database/migration_scripts/10_create_governance_assessments.sql
database/migration_scripts/09_create_governance_evidence_core.sql
database/migration_scripts/001_create_state_machine.sql
database/migration_scripts/03_create_interactions_schema.sql
database/migration_scripts/03_create_violation_logging_table.sql
database/migration_scripts/04_1_add_interactions_triggers.sql
database/migration_scripts/05_add_state_machine_and_evidence_triggers.sql

CREATE TABLE IF NOT EXISTS system_actors (
    actor_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id VARCHAR(255) UNIQUE NOT NULL,
    actor_type VARCHAR(50) NOT NULL CHECK (actor_type IN ('SERVICE', 'HUMAN', 'SYSTEM')),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
