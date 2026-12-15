import uuid
import pytest
from unittest.mock import MagicMock, patch
from pydantic import ValidationError

# Assume the service file is in src/services
from innerlight_agencyos.src.services.state_service import (
    StateService,
    TransitionInput,
)


@pytest.fixture(scope="module")
def state_service() -> StateService:
    """Fixture to instantiate the StateService for testing."""
    return StateService()

# =====================================================================
# 1. Test TransitionInput Schema Validation (The "ValidationError" test)
# =====================================================================

def test_transition_input_valid():
    """Tests that a perfectly formed transition request passes Pydantic validation."""
    valid_uuid = uuid.uuid4()
    data = {
        "entity_type": "ComplianceRecord",
        "entity_uuid": valid_uuid,
        "source_module": "compliance_engine",
        "current_state": "DRAFT",
        "proposed_event": "INITIATED",
        "payload": {"user_id": "test-user-123"}
    }
    # Assert that Pydantic successfully models the data without error.
    try:
        input_data = TransitionInput(**data)
        assert input_data.entity_uuid == valid_uuid
    except ValidationError as e:
        pytest.fail(f"Validation failed unexpectedly for valid data: {e}")

def test_transition_input_invalid_field():
    """Tests that missing or incorrect fields cause Pydantic to raise a predictable ValidationError."""
    # Missing entity_type field
    data = {
        "entity_uuid": uuid.uuid4(),
        "source_module": "compliance_engine",
        "current_state": "DRAFT",
        "proposed_event": "INITIATED",
    }
    with pytest.raises(ValidationError) as excinfo:
        TransitionInput(**data)
    # Assert that the expected field is mentioned in the error details.
    assert "entity_type" in str(excinfo.value)

def test_transition_input_invalid_uuid():
    """Tests validation failure when UUID format is wrong."""
    data = {
        "entity_type": "ComplianceRecord",
        "entity_uuid": "this-is-not-a-uuid", # Invalid type here
        "source_module": "compliance_engine",
        "current_state": "DRAFT",
        "proposed_event": "INITIATED",
    }
    with pytest.raises(ValidationError) as excinfo:
        TransitionInput(**data)
    assert "uuid" in str(excinfo.value)

# =====================================================================
# 2. Test StateService::validate_transition (Business Logic Validation)
# =====================================================================

def test_validate_transition_success(state_service):
    """Tests a valid transition that should pass CSMM rules."""
    valid_uuid = uuid.uuid4()
    input_data = TransitionInput(
        entity_type="ComplianceRecord",
        entity_uuid=valid_uuid,
        source_module="compliance_engine",
        current_state="DRAFT",
        proposed_event="VALIDATED"
    )
    # This tests the core logic path (mocking out print statements for clarity)
    assert state_service.validate_transition(input_data) == True

def test_validate_transition_failure_archived_state(state_service):
    """Tests a known illegal transition from an ARCHIVED state."""
    valid_uuid = uuid.uuid4()
    # Attempting to modify an archived record without using 'RESTORE' event
    input_data = TransitionInput(
        entity_type="ComplianceRecord",
        entity_uuid=valid_uuid,
        source_module="compliance_engine",
        current_state="ARCHIVED",
        proposed_event="DELETE"  # This should fail the internal check
    )
    # We expect this to return False due to the internal business rule logic
    assert state_service.validate_transition(input_data) == False

# =====================================================================
# 3. Test StateService::commit_transition (Database Persistence & Resilience)
# =====================================================================

@pytest.mark.mocked # Using a marker to indicate tests requiring mocking
def test_commit_transition_success(state_service, mocker):
    """Tests successful commit after validation."""
    valid_uuid = uuid.uuid4()
    input_data = TransitionInput(
        entity_type="ComplianceRecord",
        entity_uuid=valid_uuid,
        source_module="compliance_engine",
        current_state="DRAFT",
        proposed_event="VALIDATED"
    )

    # Mock the entire commit process to simulate a successful transaction
    mocker.patch("innerlight_agencyos.src.services.state_service.supabase_client")
    mock_client = MagicMock()
    mock_client.table.return_value.insert.return_value.execute.return_value = True
    mock_client.table.return_value.update.return_value.eq.return_value.execute.return_value = True
    state_service.supabase_client = mock_client

    result = state_service.commit_transition(input_data)
    assert result == True

@pytest.mark.mocked
def test_commit_transition_fatal_error_handling(state_service, mocker):
    """Tests that a non-transient (FATAL) database error immediately fails the commit."""
    valid_uuid = uuid.uuid4()
    input_data = TransitionInput(
        entity_type="ComplianceRecord",
        entity_uuid=valid_uuid,
        source_module="compliance_engine",
        current_state="DRAFT",
        proposed_event="VALIDATED"
    )

    # Mock the commit process to simulate a fatal error (e.g., bad schema type casting)
    mocker.patch("innerlight_agencyos.src.services.state_service.supabase_client")
    mock_client = MagicMock()
    # Simulate calling .insert(), which raises an exception that is NOT transient
    mock_client.table.return_value.insert.side_effect = Exception("FATAL: Schema mismatch in column 'payload'")
    state_service.supabase_client = mock_client

    result = state_service.commit_transition(input_data)
    assert result == False

@pytest.mark.mocked
def test_commit_transition_transient_error_recovery(state_service, mocker):
    """Tests that the service retries and eventually succeeds after a transient error."""
    valid_uuid = uuid.uuid4()
    input_data = TransitionInput(
        entity_type="ComplianceRecord",
        entity_uuid=valid_uuid,
        source_module="compliance_engine",
        current_state="DRAFT",
        proposed_event="VALIDATED"
    )

    # Mock the commit process to fail twice with a transient error, then succeed on the third attempt.
    mocker.patch("innerlight_agencyos.src.services.state_service.supabase_client")
    mock_client = MagicMock()
    
    # Setup side effects: Exception (transient) -> Exception (transient) -> Success (True/None)
    mock_client.table.return_value.insert.side_effect = [
        Exception("Transient network error"), # Attempt 1 Fail
        Exception("Deadlock detected"),      # Attempt 2 Fail
        None                                 # Attempt 3 Success
    ]

    state_service.supabase_client = mock_client
    result = state_service.commit_transition(input_data)
    assert result == True