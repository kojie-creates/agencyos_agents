-- Schema migration for agent definitions (ADR-016)
-- Creates the central repository for all active agent identities.

CREATE TABLE IF NOT EXISTS agent_definitions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    agent_id VARCHAR(50) UNIQUE NOT NULL, -- e.g., 'pi.gemma'
    username VARCHAR(100) NOT NULL,       -- Display name for the agent
    service_module VARCHAR(255) NOT NULL,-- The service module responsible (e.g., "src.services.agent_messaging")
    is_active BOOLEAN DEFAULT TRUE,       -- Can this agent be used?
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now()
);

COMMENT ON TABLE agent_definitions IS 'Central registry for all active AI agents in the AgencyOS system.';
COMMENT ON COLUMN agent_definitions.agent_id IS 'Unique identifier (e.g., pi.gemma). Must match configuration keys.';