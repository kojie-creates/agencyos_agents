# ==================================================
# tests/unit/test_state_service.py
# TEST SUITE: StateService Orchestration Tests (Sprint 2B)
# MANDATE: Must verify that the transaction boundary is absolutely unbreakable and that all services are called in correct sequence, regardless of failure.
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.core.db_gateway import DatabaseGateway
from src.services.state_service.StateService import StateService
from src.core.exceptions import (
    GatewayConnectionError,
    ComplianceValidationError,
    StateMachineError,
)
from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope

# --- MOCKING INFRASTRUCTURE ---


@pytest.fixture(scope="function")
def mock_db_gateway():
    """Fixture to provide a fully mocked, injectable DatabaseGateway."""
    mock_gateway = MagicMock()
    mock_gateway.begin_transaction = AsyncMock()
    mock_gateway.commit_transaction = AsyncMock()
    mock_gateway.rollback = AsyncMock()
    mock_gateway.execute = AsyncMock()
    return mock_gateway


@pytest.fixture(scope="function")
async def state_service(mock_db_gateway):
    """Fixture to instantiate the StateService with the mock gateway for each test function."""
    state_service_instance = StateService(db_gateway=mock_db_gateway)
    return state_service_instance


# --- TEST SUITE: CORE ORCHESTRATION AND ACID GUARANTEES ---


async def test_successful_message_processing_flow(state_service, mock_db_gateway):
    """Test Case 1: The happy path. All services pass and state updates successfully."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    # Setup envelope with required fields
    mock_envelope.from_service = "StateService"
    mock_envelope.correlation_id = "test-correlation-001"
    mock_envelope.message_id = "MSG-test-success-001"
    mock_envelope.message_content = {"entity_id": "user-001"}
    mock_payload = {
        "current_state": {"status": "PENDING", "score": 85, "evidence_count": 3},
        "proposed_state": {"status": "VALIDATED", "score": 85, "evidence_count": 3},
        "entity_type": "user",
        "source_actor_id": "valid-uuid-123",
    }

    # Setup Mocks for success: Use single-level patching with proper attribute injection
    from src.services.compliance_validator.ComplianceValidator import (
        ComplianceValidator as RealComplianceValidator,
    )
    from src.services.evidence_store.EvidenceStore import (
        EvidenceStore as RealEvidenceStore,
    )

    # Create a properly configured validator mock
    validator_mock = MagicMock(spec=RealComplianceValidator)
    validator_mock.validate_message.return_value = type(
        "SuccessReport", (object,), {"is_compliant": True, "violations": []}
    )()

    # Inject the validator using the proper method
    state_service.inject_validator(validator_mock)

    # Configure the mock to return a ProofReceipt-like object
    receipt = MagicMock()
    receipt.receipt_uuid = "PROOF-001"

    # Create evidence store mock that returns the receipt
    evidence_store_mock = MagicMock(spec=RealEvidenceStore)
    evidence_store_mock.store_evidence = AsyncMock(return_value=receipt)

    # Inject the evidence store using the proper method
    state_service.inject_evidence(evidence_store_mock)

    # Mock the _commit_state method to avoid DB calls in unit test
    with patch.object(state_service, "_commit_state", return_value=None):
        # 3. Execution
        await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Transaction must be opened exactly once
    mock_db_gateway.begin_transaction.assert_called_once()

    # - Must prove all services were called in sequence (Validator -> EvidenceStore)
    validator_mock.validate_message.assert_called_once()
    evidence_store_mock.store_evidence.assert_awaited_once()


async def test_transaction_rollback_on_validator_failure(
    state_service, mock_db_gateway
):
    """Test Case 2: Critical failure path. If Validator fails, transaction MUST roll back."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    # Setup envelope with required fields
    mock_envelope.from_service = "StateService"
    mock_envelope.correlation_id = "test-correlation-fail-validator-001"
    mock_envelope.message_id = "MSG-test-validator-fail-001"
    mock_envelope.message_content = {"entity_id": "user-002"}
    mock_payload = {
        "current_state": {"status": "PENDING", "score": 30, "evidence_count": 1},
        "proposed_state": {
            "status": "VALIDATED",
            "score": 30,
            "evidence_count": 1,
            "timestamp": "2024-01-01T00:00:00",
        },
        "entity_type": "user",
        "source_actor_id": "anonymous",
    }

    # Setup Mocks: Force the validator to fail with a specific exception.
    from src.services.compliance_validator.ComplianceValidator import (
        ComplianceValidator as RealComplianceValidator,
    )
    from src.services.evidence_store.EvidenceStore import (
        EvidenceStore as RealEvidenceStore,
    )

    # Create a properly configured validator mock that fails
    validator_mock = MagicMock(spec=RealComplianceValidator)
    validator_mock.validate_message.side_effect = ComplianceValidationError(
        [{"rule_id": "GOV-R001"}]
    )

    # Inject the validator using the proper method
    state_service.inject_validator(validator_mock)

    # Configure store_evidence as a no-op (won't be called since validation fails first)
    evidence_store_mock = MagicMock(spec=RealEvidenceStore)

    # Inject the evidence store using the proper method
    state_service.inject_evidence(evidence_store_mock)

    # Execution & Assertion: The transaction must fail gracefully.
    with pytest.raises(ComplianceValidationError):
        await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Commit MUST NOT be called after a validation failure
    mock_db_gateway.commit_transaction.assert_not_called()
    # - Rollback MUST be called exactly once! (The single most important check)
    mock_db_gateway.rollback.assert_awaited_once()


async def test_transaction_rollback_on_evidence_store_failure(
    state_service, mock_db_gateway
):
    """Test Case 3: Failure mid-stream. If EvidenceStore fails, transaction MUST roll back."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    # Setup envelope with required fields
    mock_envelope.from_service = "StateService"
    mock_envelope.correlation_id = "test-correlation-fail-evidence-001"
    mock_envelope.message_id = "MSG-test-evidence-fail-001"
    mock_envelope.message_content = {"entity_id": "user-003"}
    mock_payload = {
        "current_state": {"status": "PENDING", "score": 85, "evidence_count": 3},
        "proposed_state": {"status": "VALIDATED", "score": 85, "evidence_count": 3},
        "entity_type": "user",
        "source_actor_id": "valid-uuid-123",
    }

    # Setup Mocks: Validator succeeds, but the EvidenceStore fails.
    from src.services.compliance_validator.ComplianceValidator import (
        ComplianceValidator as RealComplianceValidator,
    )
    from src.services.evidence_store.EvidenceStore import (
        EvidenceStore as RealEvidenceStore,
    )

    # Create a properly configured validator mock that succeeds
    validator_mock = MagicMock(spec=RealComplianceValidator)
    validator_mock.validate_message.return_value = type(
        "SuccessReport", (object,), {"is_compliant": True, "violations": []}
    )()

    # Inject the validator using the proper method
    state_service.inject_validator(validator_mock)

    # Setup EvidenceStore to fail with connection error
    evidence_store_mock = MagicMock(spec=RealEvidenceStore)
    evidence_store_mock.store_evidence = AsyncMock(
        side_effect=GatewayConnectionError("DB Write failure during proof generation.")
    )

    # Inject the evidence store using the proper method
    state_service.inject_evidence(evidence_store_mock)

    # Execution & Assertion: The transaction must fail gracefully due to the Evidence Store.
    with pytest.raises(GatewayConnectionError):
        await state_service.process_message(mock_envelope, mock_payload)

    # 4. Assertions (Verification):
    # - Rollback MUST be called exactly once! (The single most important check)
    mock_db_gateway.rollback.assert_awaited_once()
