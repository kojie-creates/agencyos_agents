"""
Integration Tests: Canonical Envelope Versioning (Phase 3C)

Tests envelope schema validation, version compatibility, and migration readiness.
"""

import pytest


@pytest.mark.asyncio
async def test_envelope_schema_v1_validation():
    """TEST CASE 1: V1 envelope with required fields validates successfully."""
    from src.services.state_service.StateService import EnvelopeSchemaV1
    
    # Valid v1 envelope with only required fields
    envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-001",
        "message_id": "msg-001"
    }
    
    is_valid, errors = EnvelopeSchemaV1().validate(envelope)
    
    assert is_valid == True
    assert len(errors) == 0
    print("PASS: TC1 - Valid v1 envelope with required fields only")


@pytest.mark.asyncio
async def test_envelope_schema_v1_missing_required_field():
    """TEST CASE 2: V1 envelope missing required field fails validation."""
    from src.services.state_service.StateService import EnvelopeSchemaV1
    
    # Invalid v1 envelope missing correlation_id
    envelope = {
        "from_service": "state-service",
        "message_id": "msg-001"
    }
    
    is_valid, errors = EnvelopeSchemaV1().validate(envelope)
    
    assert is_valid == False
    error_messages = [str(e) for e in errors]
    assert any("Missing required field: correlation_id" in str(e) for e in errors)
    print("PASS: TC2 - Missing required field detected")


@pytest.mark.asyncio
async def test_envelope_schema_v1_with_optional_fields():
    """TEST CASE 3: V1 envelope with optional fields validates successfully."""
    from src.services.state_service.StateService import EnvelopeSchemaV1
    
    # Valid v1 envelope with all optional fields
    envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-002",
        "message_id": "msg-002",
        "entity_type": "user",
        "entity_id": "user:alice",
        "message_content": {"status": "active"},
        "payload_type": "state_transition",
        "envelope_version": "v1",
        "timestamp": "2026-12-10T19:01:19Z"
    }
    
    is_valid, errors = EnvelopeSchemaV1().validate(envelope)
    
    assert is_valid == True
    assert len(errors) == 0
    print("PASS: TC3 - Valid v1 envelope with optional fields")


@pytest.mark.asyncio
async def test_envelope_schema_v2_backward_compatible():
    """TEST CASE 4: V2 envelope is backward compatible with v1 validation."""
    from src.services.state_service.StateService import EnvelopeSchemaV2
    
    # V1 envelope structure (no v2-specific fields)
    envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-003",
        "message_id": "msg-003"
    }
    
    is_valid, errors = EnvelopeSchemaV2().validate(envelope)
    
    assert is_valid == True
    # v2 accepts v1 structures for backward compatibility
    assert len(errors) == 0
    print("PASS: TC4 - V2 schema accepts v1 envelope structures (backward compatible)")


@pytest.mark.asyncio
async def test_envelope_validator_core_metadata():
    """TEST CASE 5: Core metadata validation works across all versions."""
    from src.services.state_service.StateService import EnvelopeSchemaValidator
    
    validator = EnvelopeSchemaValidator()
    
    # Valid envelope metadata
    valid_envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-004",
        "message_id": "msg-004"
    }
    
    is_valid, errors = validator.validate_envelope_metadata(valid_envelope)
    
    assert is_valid == True
    assert len(errors) == 0
    print("PASS: TC5 - Core metadata validation successful")


@pytest.mark.asyncio
async def test_envelope_validator_invalid_core_field_type():
    """TEST CASE 6: Invalid type for core field fails validation."""
    from src.services.state_service.StateService import EnvelopeSchemaValidator
    
    validator = EnvelopeSchemaValidator()
    
    # Correlation ID as integer (invalid)
    invalid_envelope = {
        "from_service": "state-service",
        "correlation_id": 12345,  # Should be string
        "message_id": "msg-005"
    }
    
    is_valid, errors = validator.validate_envelope_metadata(invalid_envelope)
    
    assert is_valid == False
    error_messages = [str(e) for e in errors]
    assert any("'correlation_id' must be a string" in str(e) for e in errors)
    print("PASS: TC6 - Invalid type detection for core field")


@pytest.mark.asyncio
async def test_envelope_validator_unknown_version():
    """TEST CASE 7: Unknown envelope version is rejected."""
    from src.services.state_service.StateService import EnvelopeSchemaValidator
    
    validator = EnvelopeSchemaValidator()
    
    # Valid structure but unknown version
    invalid_envelope = {
        "from_service": "state-service",
        "correlation_id": "corr-006",
        "message_id": "msg-006"
    }
    
    is_valid, errors = validator.validate(invalid_envelope, version="v99")
    
    assert is_valid == False
    error_messages = [str(e) for e in errors]
    assert any("Unknown envelope version: v99" in str(e) for e in errors)
    print("PASS: TC7 - Unknown envelope version rejected")


if __name__ == "__main__":
    import asyncio
    
    async def run_tests():
        await test_envelope_schema_v1_validation()
        await test_envelope_schema_v1_missing_required_field()
        await test_envelope_schema_v1_with_optional_fields()
        await test_envelope_schema_v2_backward_compatible()
        await test_envelope_validator_core_metadata()
        await test_envelope_validator_invalid_core_field_type()
        await test_envelope_validator_unknown_version()
    
    asyncio.run(run_tests())
