"""
Envelope Schema Validation Layer (Phase 3C)

Provides schema validation for different envelope versions with backward compatibility.
"""

from typing import Dict, List, Tuple, Any
import json


class EnvelopeSchemaV1:
    """
    Version 1 Envelope Schema (Current Default).
    
    Core fields with optional extensibility points.
    """
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        self.optional_fields = [
            "entity_type",
            "entity_id",
            "message_content",
            "payload_type",
            "envelope_version",
            "triggering_correlation_id",
            "timestamp"
        ]
    
    def validate(self, envelope: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate v1 envelope schema.
        
        Args:
            envelope: Message envelope as dictionary
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        errors = []
        
        # Check required fields
        for field in self.required_fields:
            if field not in envelope or envelope[field] is None:
                errors.append(f"Missing required field: {field}")
        
        # Validate optional field types if present
        if "message_content" in envelope and envelope["message_content"] is not None:
            if not isinstance(envelope["message_content"], dict):
                errors.append("'message_content' must be a dictionary")
        
        return len(errors) == 0, errors


class EnvelopeSchemaV2:
    """
    Version 2 Envelope Schema (Future - backward compatible with v1).
    
    Adds optional fields for enhanced tracking without breaking existing integrations.
    """
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        self.optional_fields = [
            # Inherited from v1
            "entity_type", "entity_id", "message_content", "payload_type", 
            "envelope_version", "triggering_correlation_id", "timestamp",
            # New optional fields for v2
            "retry_count", "source_channel", "processing_priority"
        ]
    
    def validate(self, envelope: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate v2 envelope schema.
        
        Args:
            envelope: Message envelope as dictionary
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        # For now, treat v2 as backward compatible with v1
        # This allows gradual migration without breaking existing integrations
        return EnvelopeSchemaV1().validate(envelope)


class EnvelopeValidationError(Exception):
    """Raised when an envelope fails schema validation."""
    
    def __init__(self, version: str, errors: List[str]):
        self.version = version
        self.errors = errors
        super().__init__(f"Envelope {version} validation failed: {', '.join(errors)}")


class EnvelopeSchemaValidator:
    """
    Validates message envelopes against their canonical schema versions.
    
    Supports version evolution while maintaining backward compatibility.
    """
    
    # Version-compatible schemas (add new fields to optional without breaking v1)
    SCHEMA_VERSIONS = {
        "v1": EnvelopeSchemaV1,
        "v2": EnvelopeSchemaV2,
    }
    
    DEFAULT_VERSION = "v1"
    
    def __init__(self):
        self.validators: Dict[str, Any] = {
            "v1": EnvelopeSchemaV1(),
            "v2": EnvelopeSchemaV2(),
        }
    
    def validate(self, envelope: Dict[str, Any], version: str = None) -> Tuple[bool, List[str]]:
        """
        Validate an envelope against its canonical schema.
        
        Args:
            envelope: Message envelope as dictionary
            version: Schema version to validate against (default: DEFAULT_VERSION)
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        if version is None:
            version = self.DEFAULT_VERSION
        
        if version not in self.validators:
            return False, [f"Unknown envelope version: {version}. Available versions: {', '.join(self.SCHEMA_VERSIONS.keys())}"]
        
        validator = self.validators[version]
        is_valid, errors = validator.validate(envelope)
        
        return is_valid, errors
    
    def validate_envelope_metadata(
        self,
        envelope: Dict[str, Any],
        version: str = None
    ) -> Tuple[bool, List[str]]:
        """
        Validate core envelope metadata (always required across all versions).
        
        Args:
            envelope: Message envelope as dictionary
            version: Schema version (optional)
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        # Core required fields across all versions
        core_required = ["from_service", "correlation_id", "message_id"]
        
        missing = [field for field in core_required if field not in envelope]
        
        if missing:
            return False, [f"Missing core envelope fields: {', '.join(missing)}"]
        
        # Type checks
        if not isinstance(envelope["from_service"], str):
            return False, ["'from_service' must be a string"]
        
        if not isinstance(envelope["correlation_id"], str):
            return False, ["'correlation_id' must be a string"]
        
        if not isinstance(envelope["message_id"], str):
            return False, ["'message_id' must be a string"]
        
        return True, []


class EnvelopeSchemaV1:
    """
    Version 1 Envelope Schema (Current Default).
    
    Core fields with optional extensibility points.
    """
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        self.optional_fields = [
            "entity_type",
            "entity_id",
            "message_content",
            "payload_type",
            "envelope_version",
            "triggering_correlation_id",
            "timestamp"
        ]
    
    def validate(self, envelope: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate v1 envelope schema.
        
        Args:
            envelope: Message envelope as dictionary
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        errors = []
        
        # Check required fields
        for field in self.required_fields:
            if field not in envelope or envelope[field] is None:
                errors.append(f"Missing required field: {field}")
        
        # Validate optional field types if present
        if "message_content" in envelope and envelope["message_content"] is not None:
            if not isinstance(envelope["message_content"], dict):
                errors.append("'message_content' must be a dictionary")
        
        return len(errors) == 0, errors


class EnvelopeSchemaV2:
    """
    Version 2 Envelope Schema (Future - backward compatible with v1).
    
    Adds optional fields for enhanced tracking without breaking existing integrations.
    """
    
    def __init__(self):
        self.required_fields = ["from_service", "correlation_id", "message_id"]
        self.optional_fields = [
            # Inherited from v1
            "entity_type", "entity_id", "message_content", "payload_type", 
            "envelope_version", "triggering_correlation_id", "timestamp",
            # New optional fields for v2
            "retry_count", "source_channel", "processing_priority"
        ]
    
    def validate(self, envelope: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """
        Validate v2 envelope schema.
        
        Args:
            envelope: Message envelope as dictionary
        
        Returns:
            Tuple of (is_valid: bool, errors: list)
        """
        # For now, treat v2 as backward compatible with v1
        # This allows gradual migration without breaking existing integrations
        return EnvelopeSchemaV1().validate(envelope)


# Singleton instance for use in StateService and other services
validator = EnvelopeSchemaValidator()

