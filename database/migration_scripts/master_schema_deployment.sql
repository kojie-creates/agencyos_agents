-- ==================================================
-- MASTER DEPLOYMENT SCRIPT (FINAL VERSION)
-- FILE NAME: master_schema_deployment.sql
-- DESCRIPTION: THIS MUST BE RUN IN ORDER. This script contains the complete,
-- dependency-aware sequence of all DDL and Trigger definitions for AgencyOS.
-- Running any part out of order will cause failure.
-- ==================================================

-- === PHASE I: FOUNDATION (The Core Identity) ===
-- Establishes the central source of truth for entity state changes.
 database/migration_scripts/001_create_state_machine.sql


-- === PHASE II: ACCOUNTABILITY & AUDIT STRUCTURES ===
-- Creates the mandatory tables to track all failures and define who can act in the system.

-- 2. The central log for ALL detected governance violations (The Audit Log).
database/migration_scripts/03_create_violation_logging_table.sql

-- 3. The canonical registry of all authorized actors (Users & Services). Enforces source accountability.
CREATE TABLE IF NOT EXISTS system_actors (
    actor_uuid UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id VARCHAR(255) UNIQUE NOT NULL, -- Example: 'StateService', 'User_123'
    actor_type VARCHAR(50) NOT NULL CHECK (actor_type IN ('SERVICE', 'HUMAN', 'SYSTEM')),
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
COMMENT ON TABLE system_actors IS 'The canonical registry of all authorized actors.';


-- === PHASE III: INTERACTION & EVIDENCE LAYERS (The Data Containers) ===
-- We must build the physical containers before we can enforce rules on them.

-- 4. Creates the storage table for all service interactions (The primary audit trail).
 database/migration_scripts/03_create_interactions_schema.sql

-- 5. Creates the mandatory evidence store (ProofReceipts) and links it to state transitions.
 database/migration_scripts/02_create_actors_and_evidence_store.sql


-- === PHASE IV: CONTRACT LAW - THE TRIGGER LAYER (Enforcing Rules) ===
-- Triggers attach passive, non-negotiable governance laws to the tables.

-- 6. Interacts with interaction_log (The first service point of failure enforcement).
 database/migration_scripts/04_1_add_interactions_triggers.sql


-- === PHASE V: TOP-LEVEL CONTRACTS & FINALIZATION ===
-- The last triggers that monitor the highest level business logic flow.

-- 7. Final trigger on the state machine itself (Structural safety net).
 database/migration_scripts/05_add_state_machine_and_evidence_triggers.sql


-- ==================================================
-- END OF DEPLOYMENT SCRIPT. SYSTEM SCHEMA IS NOW LOCKED DOWN.
-- ==================================================
