"""
Migration 003: Add Envelope Versioning and Schema Validation

This migration adds envelope version tracking to support schema evolution while
maintaining backward compatibility with existing messages.

Schema Changes:
- Adds `envelope_version` column to interaction_log (VARCHAR(20), DEFAULT 'v1')
- Adds `schema_validated` column to interaction_log (BOOLEAN, DEFAULT TRUE)
- Adds index on (correlation_id, envelope_version) for version-aware lookups
"""

# Schema Definition
migration_sql = """
-- Add envelope_version column with default value v1
ALTER TABLE interaction_log ADD COLUMN IF NOT EXISTS envelope_version VARCHAR(20) DEFAULT 'v1';

-- Add schema_validated flag (always true for v1 messages)
ALTER TABLE interaction_log ADD COLUMN IF NOT EXISTS schema_validated BOOLEAN DEFAULT TRUE;

-- Create index for version-aware processing
CREATE INDEX IF NOT EXISTS idx_interaction_log_correlation_version 
ON interaction_log(correlation_id, envelope_version);
"""


def get_schema_for_version(version: str) -> dict:
    """
    Returns the canonical schema for a given envelope version.
    
    Args:
        version: Envelope version string (e.g., 'v1', 'v2')
    
    Returns:
        Dict containing all required fields for that version
    """
    schemas = {
        "v1": {
            "required": ["from_service", "correlation_id", "message_id"],
            "optional": ["entity_type", "entity_id", "message_content", "payload_type"],
            "description": "Core envelope with minimal required fields",
        },
    }
    return schemas.get(version, schemas["v1"])


def validate_envelope_schema(envelope: dict, version: str) -> tuple[bool, list]:
    """
    Validates an envelope against its version's schema.
    
    Args:
        envelope: The message envelope as a dictionary
        version: The expected envelope version
    
    Returns:
        Tuple of (is_valid: bool, errors: list)
    """
    version_schema = get_schema_for_version(version)
    required_fields = version_schema.get("required", [])
    
    missing_fields = [field for field in required_fields if field not in envelope]
    
    if missing_fields:
        return False, [f"Missing required fields: {', '.join(missing_fields)}"]
    
    # Optional fields that must be valid types if present
    optional_fields = version_schema.get("optional", [])
    for field in optional_fields:
        if field in envelope:
            if field == "message_content" and not isinstance(envelope[field], dict):
                return False, [f"Field '{field}' must be a dictionary"]
    
    return True, []


# Migration completion marker
migration_complete = True
