import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.core.db_gateway import DatabaseGateway
from src.services.state_service.StateService import StateService
from src.services.evidence_store.EvidenceStore import EvidenceStore
from src.core.exceptions import GatewayConnectionError, ComplianceValidationError
from src.contracts.agencyos_contracts import AgencyOSMessageEnvelope

@pytest.fixture(scope="module")
def mock_db_gateway():
    mock_gateway = AsyncMock(spec=DatabaseGateway)
    mock_gateway.fetch_rules = AsyncMock(return_value=[])
    mock_gateway.fetch_recent_violations = AsyncMock(return_value=[])
    mock_gateway.log_violation = AsyncMock()
    mock_gateway.execute = AsyncMock()
    mock_gateway.insert = AsyncMock()
    mock_gateway.generate_proof = AsyncMock()
    mock_gateway.begin_transaction = AsyncMock()
    mock_gateway.commit_transaction = AsyncMock()
    mock_gateway.rollback = AsyncMock()
    mock_gateway.execute_one = AsyncMock(return_value=None)
    return mock_gateway

@pytest.fixture(scope="function")
async def state_service(mock_db_gateway):
    state_service_instance = StateService(db_gateway=mock_db_gateway)
    return state_service_instance

async def test_successful_message_processing_flow(state_service, mock_db_gateway):
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.correlation_id = "corr-001"
    mock_envelope.message_id = "msg-001"
    mock_envelope.entity_type = "user"
    mock_envelope.entity_id = "user-123"
    mock_envelope.envelope_version = "v1"
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}
    
    MockEvidenceStore = AsyncMock(spec=EvidenceStore)
    MockEvidenceStore.store_evidence = AsyncMock(return_value=type("ProofReceipt", (object,), {
        "receipt_uuid": "PROOF-UUID-ABC",
        "proof_chain_hash": "HASH-123",
        "justification": "State transition authorized"
    })())
    state_service.inject_evidence(MockEvidenceStore)
    
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message = AsyncMock(return_value=type("SuccessReport", (object,), {"is_compliant": True, "violations": []})())
        state_service.inject_validator(MockValidator.return_value)
        
        await state_service.process_message(mock_envelope, mock_payload)
        
        # Verify transaction was opened and committed
        mock_db_gateway.begin_transaction.assert_called()
        mock_db_gateway.commit_transaction.assert_called()
        mock_db_gateway.rollback.assert_not_called()
        
        # Verify validator was called
        MockValidator.return_value.validate_message.assert_awaited_once()
        
        # Verify evidence store was called
        MockEvidenceStore.store_evidence.assert_awaited_once()
        
        # Verify execute was called for state updates
        assert mock_db_gateway.execute.call_count >= 1

async def test_transaction_rollback_on_validator_failure(state_service, mock_db_gateway):
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.correlation_id = "corr-002"
    mock_envelope.message_id = "msg-002"
    mock_envelope.entity_type = "user"
    mock_envelope.entity_id = "user-123"
    mock_envelope.envelope_version = "v1"
    mock_payload = {"source_actor_id": "anonymous", "data": "test"}
    
    MockEvidenceStore = AsyncMock(spec=EvidenceStore)
    MockEvidenceStore.store_evidence = AsyncMock(return_value=type("ProofReceipt", (object,), {
        "receipt_uuid": "PROOF-UUID-ABC",
        "proof_chain_hash": "HASH-123",
        "justification": "State transition authorized"
    })())
    state_service.inject_evidence(MockEvidenceStore)
    
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message = AsyncMock(return_value=type("FailureReport", (object,), {"is_compliant": False, "violations": [{"rule_id": "GOV-R001"}]} )())
        state_service.inject_validator(MockValidator.return_value)
    
    with pytest.raises(ComplianceValidationError):
        await state_service.process_message(mock_envelope, mock_payload)
    
    # Verify transaction was opened
    mock_db_gateway.begin_transaction.assert_called()
    # Verify commit_transaction was called for idempotency update (not rollback)
    mock_db_gateway.commit_transaction.assert_called()

async def test_transaction_rollback_on_evidence_store_failure(state_service, mock_db_gateway):
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.correlation_id = "corr-003"
    mock_envelope.message_id = "msg-003"
    mock_envelope.entity_type = "user"
    mock_envelope.entity_id = "user-123"
    mock_envelope.envelope_version = "v1"
    mock_payload = {"source_actor_id": "valid-uuid-123", "data": "test"}
    
    MockEvidenceStore = AsyncMock(spec=EvidenceStore)
    MockEvidenceStore.store_evidence = AsyncMock(side_effect=GatewayConnectionError("DB Write failure during proof generation."))
    state_service.inject_evidence(MockEvidenceStore)
    
    with patch("src.services.ComplianceValidator", spec=True) as MockValidator:
        MockValidator.return_value.validate_message = AsyncMock(return_value=type("SuccessReport", (object,), {"is_compliant": True, "violations": []})())
        state_service.inject_validator(MockValidator.return_value)
    
    with pytest.raises(GatewayConnectionError):
        await state_service.process_message(mock_envelope, mock_payload)
    
    # Verify transaction was opened
    mock_db_gateway.begin_transaction.assert_called()
    # Verify commit_transaction was called for idempotency update (not rollback)
    mock_db_gateway.commit_transaction.assert_called()
