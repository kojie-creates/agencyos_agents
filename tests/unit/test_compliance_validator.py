# =============================================================
# tests/unit/test_compliance_validator.py
# Purpose: Unit tests to verify the foundational governance rules implemented in ComplianceValidator.
# Strategy: Use mock payloads and mock database interactions (MockDatabaseGateway) 
# to test the validator logic without needing a live MQ or DB connection.
# =============================================================

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import datetime
import uuid
from src.services.ComplianceValidator import ComplianceValidator, ValidationReport
from src.core.exceptions import ComplianceValidationError


@pytest.fixture(scope="function")
def mock_db_gateway():
    """Fixture providing a mocked database gateway dependency."""
    mock_db = MagicMock()
    mock_db.fetch_rules = AsyncMock(return_value=[])
    mock_db.resource_exists = AsyncMock(return_value=True)  # Resource exists by default
    return mock_db


@pytest.fixture(scope="function")
async def validator(mock_db_gateway):
    """Fixture to instantiate the Validator service with a mocked DB."""
    validator_service = ComplianceValidator(mock_db_gateway)
    return validator_service


def create_test_envelope(from_service="StateService"):
    """Helper to create a valid AgencyOSMessageEnvelope for tests."""
    from src.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
    
    return AgencyOSMessageEnvelope(
        envelope_version="1.0.0",
        message_id=str(uuid.uuid4()),
        correlation_id=str(uuid.uuid4()),
        created_at=datetime.datetime.now().isoformat(),
        from_service=from_service,
        to_service="Validator",
    )


@pytest.mark.asyncio
async def test_successful_validation(validator: ComplianceValidator, mock_db_gateway):
    """Tests a message payload that passes ALL foundational rules."""
    
    mock_envelope = create_test_envelope()
    # Payload must pass all 4 checks: Source, Time, Schema, Resource ID.
    mock_payload = {
        "payload": {"entity_type": "user", "entity_id": "user-123"},
        "timestamp": datetime.datetime.now().isoformat(),
        "resource_id": "user-123",
        "source_actor_id": str(uuid.uuid4())
    }

    # Execution
    report = await validator.validate_message(mock_envelope, mock_payload)

    # Assertions
    assert report.is_compliant == True
    assert len(report.violations) == 0


@pytest.mark.asyncio
async def test_failure_schema_integrity(validator: ComplianceValidator):
    """Tests schema violation - missing 'payload' field."""
    
    mock_envelope = create_test_envelope()
    # Missing payload block - should raise ComplianceValidationError
    mock_payload = {"some_key": "value"}

    with pytest.raises(ComplianceValidationError) as exc_info:
        await validator.validate_message(mock_envelope, mock_payload)
    
    assert len(exc_info.value.args[0]) >= 1


@pytest.mark.asyncio  
async def test_failure_source_authority(validator: ComplianceValidator, mock_db_gateway):
    """Tests source authority violation - unauthorized sender."""
    
    # Setup DB to return an empty ruleset for unauthorized service
    mock_db_gateway.fetch_rules = AsyncMock(return_value=[])
    
    mock_envelope = create_test_envelope("UntrustedService")  # Not in whitelist
    
    mock_payload = {
        "payload": {"entity_type": "user"},
        "timestamp": datetime.datetime.now().isoformat(),
        "resource_id": "user-123",
        "source_actor_id": str(uuid.uuid4())
    }

    with pytest.raises(ComplianceValidationError) as exc_info:
        await validator.validate_message(mock_envelope, mock_payload)
    
    assert len(exc_info.value.args[0]) >= 1


@pytest.mark.asyncio  
async def test_failure_temporal_consistency(validator: ComplianceValidator):
    """Tests temporal consistency - timestamp outside acceptable window."""
    
    mock_envelope = create_test_envelope()
    # Payload with old timestamp (older than 10 minutes)
    old_time = datetime.datetime.now() - datetime.timedelta(minutes=20)
    mock_payload = {
        "payload": {"entity_type": "user"},
        "timestamp": old_time.isoformat(),
        "resource_id": "user-123",
        "source_actor_id": str(uuid.uuid4())
    }

    with pytest.raises(ComplianceValidationError) as exc_info:
        await validator.validate_message(mock_envelope, mock_payload)
    
    assert len(exc_info.value.args[0]) >= 1


@pytest.mark.asyncio  
async def test_failure_state_pre_requisites(validator: ComplianceValidator):
    """Tests state pre-requisite - resource ID doesn't exist."""
    
    # Setup DB mock to return False for resource existence check
    validator.db.resource_exists = AsyncMock(return_value=False)
        
    mock_envelope = create_test_envelope()
    mock_payload = {
        "payload": {"entity_type": "user"},
        "timestamp": datetime.datetime.now().isoformat(),
        "resource_id": "non-existent-uuid-123",  # Won't exist in DB
        "source_actor_id": str(uuid.uuid4())
    }

    with pytest.raises(ComplianceValidationError) as exc_info:
        await validator.validate_message(mock_envelope, mock_payload)
    
    assert len(exc_info.value.args[0]) >= 1


# ==================================================
# End of test_compliance_validator.py - ADR-006 Tests
# ==================================================
