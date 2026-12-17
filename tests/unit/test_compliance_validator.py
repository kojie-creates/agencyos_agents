# ==================================================
# tests/unit/test_compliance_validator.py
# TEST SUITE: ComplianceValidator Service Layer Tests (Sprint 2B)
# MANDATE: Must verify that all governance checks (DB + Python Logic) trigger the correct, non-bypassable failure state.
# ==================================================

import pytest
<<<<<<< HEAD
from unittest.mock import ANY, AsyncMock, MagicMock
=======
from unittest.mock import AsyncMock, MagicMock
>>>>>>> 3c4a0bf (first commit)
from datetime import datetime
from typing import List, Dict, Any

# Assuming these are correctly imported from our services/core directories
# These imports must be mocked extensively during testing to isolate the validator logic.
<<<<<<< HEAD
from src.services.compliance_validator.ComplianceValidator import (
    ComplianceValidationError,
    ComplianceValidator,
)
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope
from src.core.db_gateway import DatabaseGateway

# --- MOCKING INFRASTRUCTURE ---


=======
from src.services.ComplianceValidator import ComplianceValidator 
from src.protocols.governance.schemas.models import AgencyOSMessageEnvelope # Mocked dependency
from core.db_gateway import DatabaseGateway # The Dependency Gateway

# --- MOCKING INFRASTRUCTURE ---

>>>>>>> 3c4a0bf (first commit)
@pytest.fixture(scope="module")
def mock_db_gateway():
    """Fixture to provide a fully mocked, injectable DatabaseGateway."""
    mock_gateway = AsyncMock(spec=DatabaseGateway)
    return mock_gateway


@pytest.fixture(scope="function")
async def validator(mock_db_gateway):
    """Fixture to instantiate the Validator with the mock gateway for each test function."""
<<<<<<< HEAD
    validator_instance = ComplianceValidator(mock_db_gateway)
    # Set a placeholder context ID for predictable testing
    setattr(validator_instance, "current_context", "TEST-CONTEXT-UUID")
    return validator_instance


# --- TEST SUITE: CORE FUNCTIONALITY AND CONTRACT VALIDATION ---


async def test_successful_validation(mock_db_gateway, validator):
    """Test Case 1: The ideal path. Message passes all checks and no violation is logged."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)  # Mock the input envelope
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # 1. Setup Mocks: Ensure no violations are found anywhere.
    mock_db_gateway.fetch_rules.return_value = [
        {"rule_id": "GOV-R001", "description": "Must have user ID"}
    ]
    mock_db_gateway.fetch_recent_violations.return_value = (
        []
    )  # Key: No DB violation found
=======
    validator_instance = ComplianceValidator(mock_gateway)
    # Set a placeholder context ID for predictable testing
    setattr(validator_instance, 'current_context', "TEST-CONTEXT-UUID") 
    return validator_instance

# --- TEST SUITE: CORE FUNCTIONALITY AND CONTRACT VALIDATION ---

async def test_successful_validation(mock_db_gateway, validator):
    """Test Case 1: The ideal path. Message passes all checks and no violation is logged."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope) # Mock the input envelope
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # 1. Setup Mocks: Ensure no violations are found anywhere.
    mock_db_gateway.fetch_rules.return_value = [{"rule_id": "GOV-R001", "description": "Must have user ID"}]
    mock_db_gateway.fetch_recent_violations.return_value = [] # Key: No DB violation found
>>>>>>> 3c4a0bf (first commit)

    # 2. Execution
    report = await validator.validate_message(mock_envelope, mock_payload)

    # 3. Assertions (Verification):
    assert report.is_compliant is True
    assert not report.violations
    # We verify the gateway methods were called correctly but never raised an error.
    mock_db_gateway.log_violation.assert_not_called()


async def test_validation_failure_due_to_missing_user_id(mock_db_gateway, validator):
    """Test Case 2: Failure when the Python logic detects a mandatory missing field."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
<<<<<<< HEAD
    mock_payload = {"source_actor_id": "anonymous", "data": "test"}  # Violates GOV-R001

    # 1. Setup Mocks: Force the validator's Python logic path to trigger a violation.
    mock_db_gateway.fetch_rules.return_value = [
        {"rule_id": "GOV-R001", "description": "Must have user ID"}
    ]

=======
    mock_payload = {"source_actor_id": "anonymous", "data": "test"} # Violates GOV-R001

    # 1. Setup Mocks: Force the validator's Python logic path to trigger a violation.
    mock_db_gateway.fetch_rules.return_value = [{"rule_id": "GOV-R001", "description": "Must have user ID"}]
    
>>>>>>> 3c4a0bf (first commit)
    # 2. Execution & Assertion: Must raise the specific compliance exception.
    with pytest.raises(ComplianceValidationError) as excinfo:
        await validator.validate_message(mock_envelope, mock_payload)

    # 3. Assertions (Verification):
    assert len(excinfo.value.violations) == 1
    violation = excinfo.value.violations[0]
<<<<<<< HEAD
    assert violation["rule_id"] == "GOV-R001"
    assert violation["details"].startswith(
        "Violation detected; state transition MUST FAIL."
    )

    # Verify the gateway was instructed to log this failure in the DB.
    mock_db_gateway.log_violation.assert_called_with(
        rule_id="GOV-R001",
        message_uuid=ANY,  # UUID is hard to mock exactly, so check pattern
        failed_field="source_actor_id",
        actual_value="anonymous",
        expected_condition="Must be a syntactically correct UUID.",
=======
    assert violation['rule_id'] == "GOV-R001"
    assert violation['details'].startswith("Violation detected; state transition MUST FAIL.")

    # Verify the gateway was instructed to log this failure in the DB.
    mock_db_gateway.log_violation.assert_called_with(
        rule_id="GOV-R001", 
        message_uuid=pytest.ANY, # UUID is hard to mock exactly, so check pattern
        failed_field="source_actor_id", 
        actual_value="anonymous", 
        expected_condition="Must be a syntactically correct UUID."
>>>>>>> 3c4a0bf (first commit)
    )


async def test_validation_failure_due_to_db_trigger(mock_db_gateway, validator):
    """Test Case 3: Failure when the database trigger (SQL layer) detects a violation."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # 1. Setup Mocks: Simulate that the DB trigger caught an error first (Priority Check).
<<<<<<< HEAD
    mock_db_gateway.fetch_rules.return_value = [
        {"rule_id": "GOV-R001", "description": "Must have user ID"}
    ]

    # We mock fetch_recent_violations to return a record, forcing the Python logic to trust the DB flag.
    mock_db_gateway.fetch_recent_violations.return_value = [
        {
            "rule_identifier": "ADR-002/MandatoryActorID",
            "timestamp_detected": datetime.now(),
        }
=======
    mock_db_gateway.fetch_rules.return_value = [{"rule_id": "GOV-R001", "description": "Must have user ID"}]
    
    # We mock fetch_recent_violations to return a record, forcing the Python logic to trust the DB flag.
    mock_db_gateway.fetch_recent_violations.return_value = [
        {'rule_identifier': 'ADR-002/MandatoryActorID', 'timestamp_detected': datetime.now()}
>>>>>>> 3c4a0bf (first commit)
    ]

    # 2. Execution & Assertion: The validator must raise an error based on the DB flag, ignoring Python logic for now.
    with pytest.raises(ComplianceValidationError) as excinfo:
        await validator.validate_message(mock_envelope, mock_payload)

    # 3. Assertions (Verification):
    assert len(excinfo.value.violations) == 1
    violation = excinfo.value.violations[0]
<<<<<<< HEAD
    assert "DB Trigger" in violation["details"]


async def test_validation_failure_due_to_gateway_connection_error(
    mock_db_gateway, validator
):
=======
    assert "DB Trigger" in violation['details']


async def test_validation_failure_due_to_gateway_connection_error(mock_db_gateway, validator):
>>>>>>> 3c4a0bf (first commit)
    """Test Case 4: Resilience check. If the DB gateway itself fails, what happens? (Failure Cascade Test)"""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # 1. Setup Mock: Force the dependency call to fail with a connection error.
<<<<<<< HEAD
    mock_db_gateway.fetch_rules.side_effect = ConnectionError(
        "Timeout connecting to Supabase."
    )

    # 2. Execution & Assertion: The validator must catch this and re-raise it as a fatal operational failure,
    # preventing the system from pretending everything is okay.
    with pytest.raises(ConnectionError) as excinfo:
=======
    mock_db_gateway.fetch_rules.side_effect = GatewayConnectionError("Timeout connecting to Supabase.")

    # 2. Execution & Assertion: The validator must catch this and re-raise it as a fatal operational failure, 
    # preventing the system from pretending everything is okay.
    with pytest.raises(GatewayConnectionError) as excinfo:
>>>>>>> 3c4a0bf (first commit)
        await validator.validate_message(mock_envelope, mock_payload)

    # 3. Assertion (Verification):
    assert "Timeout connecting to Supabase" in str(excinfo.value)
<<<<<<< HEAD
=======

>>>>>>> 3c4a0bf (first commit)
