# ==================================================
# tests/unit/test_state_service.py
# TEST SUITE: StateService Orchestration Tests (Sprint 2B)
# MANDATE: Must verify that the transaction boundary is absolutely unbreakable and that all services are called in correct sequence, regardless of failure.
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
<<<<<<< HEAD
from src.core.db_gateway import DatabaseGateway
from src.services.state_service.StateService import (
    StateService,
)  # Assuming this structure
from src.core.exceptions import (
    GatewayConnectionError,
    ComplianceValidationError,
    StateMachineError,
)
=======
from core.db_gateway import DatabaseGateway 
from src.services.StateService import StateService # Assuming this structure
from src.core.exceptions import GatewayConnectionError, ComplianceValidationError, StateMachineError
>>>>>>> 3c4a0bf (first commit)
from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope

# --- MOCKING INFRASTRUCTURE ---

<<<<<<< HEAD

=======
>>>>>>> 3c4a0bf (first commit)
@pytest.fixture(scope="module")
def mock_db_gateway():
    """Fixture to provide a fully mocked, injectable DatabaseGateway."""
    mock_gateway = AsyncMock(spec=DatabaseGateway)
    return mock_gateway


@pytest.fixture(scope="function")
async def state_service(mock_db_gateway):
    """Fixture to instantiate the StateService with the mock gateway for each test function."""
    state_service_instance = StateService(db_gateway=mock_db_gateway)
    return state_service_instance

<<<<<<< HEAD

=======
>>>>>>> 3c4a0bf (first commit)
# --- TEST SUITE: CORE ORCHESTRATION AND ACID GUARANTEES ---


async def test_successful_message_processing_flow(state_service, mock_db_gateway):
    """Test Case 1: The happy path. All services pass and state updates successfully."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # Setup Mocks for success:
    # 1. Validator passes (no error raised)
<<<<<<< HEAD
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message.return_value = type(
            "SuccessReport", (object,), {"is_compliant": True, "violations": []}
        )()

        # 2. EvidenceStore succeeds
        from src.services.evidence_store.EvidenceStore import (
            EvidenceStore,
        )  # Assume the service exists for mocking

        MockEvidenceStore = AsyncMock(spec=EvidenceStore)
        MockEvidenceStore.generate_proof.return_value = "PROOF-UUID-ABC"
        state_service.__init__.__globals__["EvidenceStore"] = MockEvidenceStore
=======
    with patch('src.services.ComplianceValidator', spec=True) as MockValidator:
        MockValidator.return_value.validate_message.return_value = type('SuccessReport', (object,), {'is_compliant': True, 'violations': []})()
        
        # 2. EvidenceStore succeeds
        from src.services import EvidenceStore # Assume the service exists for mocking
        MockEvidenceStore = AsyncMock(spec=EvidenceStore)
        MockEvidenceStore.generate_proof.return_value = "PROOF-UUID-ABC"
        state_service.__init__.__globals__['EvidenceStore'] = MockEvidenceStore
>>>>>>> 3c4a0bf (first commit)

    # 3. Execution
    await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Must prove the transaction was opened and closed correctly
    mock_db_gateway.begin_transaction.assert_called_once()
    mock_db_gateway.commit_transaction.assert_called_once()
<<<<<<< HEAD
    mock_db_gateway.rollback.assert_not_called()  # Crucial check!

    # - Must prove all services were called in sequence (Validator -> EvidenceStore -> CMSM Write)
    MockValidator.return_value.validate_message.assert_awaited_once()
    MockEvidenceStore.generate_proof.return_value = (
        "PROOF-UUID-ABC"  # Resetting the mock return value for clarity
    )
=======
    mock_db_gateway.rollback.assert_not_called() # Crucial check!

    # - Must prove all services were called in sequence (Validator -> EvidenceStore -> CMSM Write)
    MockValidator.return_value.validate_message.assert_awaited_once()
    MockEvidenceStore.generate_proof.return_value = "PROOF-UUID-ABC" # Resetting the mock return value for clarity
>>>>>>> 3c4a0bf (first commit)
    # We assume a call to StateService's internal method to commit state:
    mock_db_gateway.save_state.assert_called_once()


<<<<<<< HEAD
async def test_transaction_rollback_on_validator_failure(
    state_service, mock_db_gateway
):
=======
async def test_transaction_rollback_on_validator_failure(state_service, mock_db_gateway):
>>>>>>> 3c4a0bf (first commit)
    """Test Case 2: Critical failure path. If Validator fails, transaction MUST roll back."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_payload = {"source_actor_id": "anonymous", "data": "test"}

    # Setup Mocks: Force the validator to fail with a specific exception.
<<<<<<< HEAD
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message.side_effect = (
            ComplianceValidationError([{"rule_id": "GOV-R001"}])
        )
=======
    with patch('src.services.ComplianceValidator', spec=True) as MockValidator:
        MockValidator.return_value.validate_message.side_effect = ComplianceValidationError([{'rule_id': 'GOV-R001'}])
>>>>>>> 3c4a0bf (first commit)

    # Execution & Assertion: The transaction must fail gracefully.
    with pytest.raises(ComplianceValidationError):
        await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Commit MUST NOT be called.
    mock_db_gateway.commit_transaction.assert_not_called()
    # - Rollback MUST be called exactly once! (The single most important check)
    mock_db_gateway.rollback.assert_awaited_once()


<<<<<<< HEAD
async def test_transaction_rollback_on_evidence_store_failure(
    state_service, mock_db_gateway
):
=======
async def test_transaction_rollback_on_evidence_store_failure(state_service, mock_db_gateway):
>>>>>>> 3c4a0bf (first commit)
    """Test Case 3: Failure mid-stream. If EvidenceStore fails, transaction MUST roll back."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}

    # Setup Mocks: Validator succeeds, but the EvidenceStore fails.
<<<<<<< HEAD
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message.return_value = type(
            "SuccessReport", (object,), {"is_compliant": True, "violations": []}
        )()

    # 2. Setup Mocks: Force the EvidenceStore call to fail with a connection error.
    from src.services.evidence_store.EvidenceStore import (
        EvidenceStore,
    )  # Assume the service exists for mocking

    MockEvidenceStore = AsyncMock(spec=EvidenceStore)
    MockEvidenceStore.generate_proof.side_effect = GatewayConnectionError(
        "DB Write failure during proof generation."
    )
    state_service.__init__.__globals__["EvidenceStore"] = MockEvidenceStore
=======
    with patch('src.services.ComplianceValidator', spec=True) as MockValidator:
        MockValidator.return_value.validate_message.return_value = type('SuccessReport', (object,), {'is_compliant': True, 'violations': []})()

    # 2. Setup Mocks: Force the EvidenceStore call to fail with a connection error.
    from src.services import EvidenceStore # Assume the service exists for mocking
    MockEvidenceStore = AsyncMock(spec=EvidenceStore)
    MockEvidenceStore.generate_proof.side_effect = GatewayConnectionError("DB Write failure during proof generation.")
    state_service.__init__.__globals__['EvidenceStore'] = MockEvidenceStore

>>>>>>> 3c4a0bf (first commit)

    # Execution & Assertion: The transaction must fail gracefully due to the Evidence Store.
    with pytest.raises(GatewayConnectionError):
        await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Commit MUST NOT be called.
    mock_db_gateway.commit_transaction.assert_not_called()
    # - Rollback MUST be called exactly once!
<<<<<<< HEAD
    mock_db_gateway.rollback.assert_awaited_once()
=======
    mock_db_gateway.rollback.assert_awaited_once()
>>>>>>> 3c4a0bf (first commit)
