"""
Integration Tests: Idempotency Tracking (Phase 3A)

Tests idempotency key validation and state checks before processing.
"""

import pytest
from unittest.mock import Mock, AsyncMock


@pytest.mark.asyncio
async def test_idempotency_already_completed(mock_db_gateway, mock_validator, mock_evidence_store):
    """TEST CASE 1: Message already completed - should skip reprocessing."""
    from src.services.state_service.StateService import StateService
    
    mock_db_gateway.begin_transaction = AsyncMock(return_value="txn-001")
    mock_db_gateway.execute_one = AsyncMock(return_value={
        "processing_state": "completed",
        "retry_count": 0,
        "correlation_id": "corr-001",
        "message_id": "msg-001"
    })
    
    service = StateService(mock_db_gateway)
    service.validator = mock_validator
    service.evidence_store = mock_evidence_store
    
    message_envelope = Mock()
    message_envelope.from_service = "state-service"
    message_envelope.correlation_id = "corr-001"
    message_envelope.message_id = "msg-001"
    message_envelope.entity_type = "user"
    message_envelope.entity_id = "user:alice"
    
    raw_payload = {
        "current_state": {"status": "pending"},
        "proposed_state": {"status": "active"},
        "entity_type": "user",
        "entity_id": "user:alice"
    }

    result = await service.process_message(message_envelope, raw_payload)
    
    assert result["status"] == "ALREADY_COMPLETED"
    print("PASS: TC1 - Message already completed, skipped reprocessing")


@pytest.mark.asyncio
async def test_idempotency_already_processing(mock_db_gateway, mock_validator, mock_evidence_store):
    """TEST CASE 2: Message currently being processed - should prevent duplicate."""
    from src.services.state_service.StateService import StateService
    
    mock_db_gateway.begin_transaction = AsyncMock(return_value="txn-002")
    mock_db_gateway.execute_one = AsyncMock(return_value={
        "processing_state": "pending",
        "retry_count": 0,
        "correlation_id": "corr-002",
        "message_id": "msg-002"
    })
    
    service = StateService(mock_db_gateway)
    service.validator = mock_validator
    service.evidence_store = mock_evidence_store
    
    message_envelope = Mock()
    message_envelope.from_service = "state-service"
    message_envelope.correlation_id = "corr-002"
    message_envelope.message_id = "msg-002"
    message_envelope.entity_type = "user"
    message_envelope.entity_id = "user:bob"
    
    raw_payload = {
        "current_state": {"status": "pending"},
        "proposed_state": {"status": "active"},
        "entity_type": "user",
        "entity_id": "user:bob"
    }

    from src.core.exceptions import StateMachineError
    
    with pytest.raises(StateMachineError, match="already being processed"):
        await service.process_message(message_envelope, raw_payload)
    
    print("PASS: TC2 - Message already processing, prevented duplicate")


@pytest.mark.asyncio
async def test_idempotency_new_message(mock_db_gateway, mock_validator, mock_evidence_store):
    """TEST CASE 3: New message - should proceed with normal processing."""
    from src.services.state_service.StateService import StateService
    
    mock_db_gateway.begin_transaction = AsyncMock(return_value="txn-003")
    mock_db_gateway.execute_one = AsyncMock(return_value=None)
    mock_db_gateway.commit_transaction = AsyncMock(return_value=True)
    
    service = StateService(mock_db_gateway)
    service.validator = mock_validator
    service.evidence_store = mock_evidence_store
    
    message_envelope = Mock()
    message_envelope.from_service = "state-service"
    message_envelope.correlation_id = "corr-003"
    message_envelope.message_id = "msg-003"
    message_envelope.entity_type = "user"
    message_envelope.entity_id = "user:charlie"
    message_envelope.message_content = {"entity_id": "user:charlie"}
    
    raw_payload = {
        "current_state": {"status": "pending"},
        "proposed_state": {"status": "active"},
        "entity_type": "user",
        "entity_id": "user:charlie"
    }

    result = await service.process_message(message_envelope, raw_payload)
    
    assert result["status"] == "COMPLETED"
    print("PASS: TC3 - New message processed successfully")


if __name__ == "__main__":
    import asyncio
    
    async def run_tests():
        await test_idempotency_already_completed()
        await test_idempotency_already_processing()
        await test_idempotency_new_message()
    
    asyncio.run(run_tests())
