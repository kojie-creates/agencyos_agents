-- ================================================== ----
-- MASTER DEPLOYMENT SCRIPT (MACHINE EXECUTABLE MANIFEST) ----
-- FILE NAME: 000_automated_deployment_list.sql ----
-- DESCRIPTION: A machine-readable, uncommented sequence of SQL includes/commands. ----
-- This file is intended for automated scripting and execution in a psql/SQL client environment. ----
-- DO NOT MODIFY THE STRUCTURE OR ADD COMMENTS. ----
-- ================================================== ----

 database/migration_scripts/001_create_state_machine.sql

-- Phase II: Governance Rule Engine Setup
 database/migration_scripts/06_create_canonical_rules.sql
 database/migration_scripts/08_create_event_domain_configurations.sql
 database/migration_scripts/07_create_rule_evidence_links.sql
 database/migration_scripts/10_create_governance_assessments.sql
 database/migration_scripts/09_create_governance_evidence_core.sql

-- Actor Registry (Manually managed setup in production)
CREATE TABLE IF NOT EXISTS system_actors (
    actor_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id VARCHAR(255) UNIQUE NOT NULL,
    actor_type VARCHAR(50) NOT NULL CHECK (actor_type IN ('SERVICE', 'HUMAN', 'SYSTEM')),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Phase I and II: Foundation Layers
database/migration_scripts/001_create_state_machine.sql

-- Phase III: Interaction & Audit Layers
 database/migration_scripts/03_create_interactions_schema.sql
 database/migration_scripts/03_create_violation_logging_table.sql


-- Phase IV: The Contract Law Layer (Enforcement Triggers)
 database/migration_scripts/04_1_add_interactions_triggers.sql


-- Phase V: Top-Level State Controls (The Final Gate)
 database/migration_scripts/05_add_state_machine_and_evidence_triggers.sql

-- ==================================================
-- END OF DEPLOYMENT SEQUENCE.
-- ===================================================
