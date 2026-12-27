-- ==========================================================================
-- Migration: add_department_to_system_actors
-- Purpose: Add 'department' column to the canonical registry of actors.
-- ==========================================================================

ALTER TABLE system_actors 
ADD COLUMN department VARCHAR(255);

-- Add a comment for clarity
COMMENT ON COLUMN system_actors.department IS 'The organizational unit or department the human actor belongs to.';
