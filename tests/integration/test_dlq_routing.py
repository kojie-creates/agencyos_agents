"""
Integration Tests: Dead Letter Queue Routing (Phase 3B)

Tests DLQ routing after max retries exceeded.
"""

import pytest
from unittest.mock import Mock, AsyncMock


@pytest.mark.asyncio
async def test_dlq_routing_after_max_retries(mock_db_gateway, mock_validator, mock_evidence_store):
    """TEST CASE 1: Message routed to DLQ after exceeding max retries."""
    from src.services.state_service.StateService import StateService
    
    mock_db_gateway.begin_transaction = AsyncMock(return_value="txn-004")
    mock_db_gateway.execute_one = AsyncMock(return_value={
        "processing_state": "rejected",
        "retry_count": 3,
        "correlation_id": "corr-004",
        "message_id": "msg-004"
    })
    
    service = StateService(mock_db_gateway)
    service.validator = mock_validator
    service.evidence_store = mock_evidence_store
    
    message_envelope = Mock()
    message_envelope.from_service = "state-service"
    message_envelope.correlation_id = "corr-004"
    message_envelope.message_id = "msg-004"
    message_envelope.entity_type = "user"
    message_envelope.entity_id = "user:diana"
    
    raw_payload = {
        "current_state": {"status": "pending"},
        "proposed_state": {"status": "active"},
        "entity_type": "user",
        "entity_id": "user:diana"
    }

    from src.core.exceptions import StateMachineError
    
    with pytest.raises(StateMachineError, match="routed to DLQ"):
        await service.process_message(message_envelope, raw_payload)

    print("PASS: TC1 - Message routed to DLQ after max retries (3)")


@pytest.mark.asyncio
async def test_dlq_routing_with_retry_count(mock_db_gateway, mock_validator, mock_evidence_store):
    """TEST CASE 2: Verify retry count is tracked and can be retried."""
    from src.services.state_service.StateService import StateService
    
    mock_db_gateway.begin_transaction = AsyncMock(return_value="txn-005")
    mock_db_gateway.execute_one = AsyncMock(return_value={
        "processing_state": "rejected",
        "retry_count": 2,
        "correlation_id": "corr-005",
        "message_id": "msg-005"
    })
    
    service = StateService(mock_db_gateway)
    service.validator = mock_validator
    service.evidence_store = mock_evidence_store
    
    message_envelope = Mock()
    message_envelope.from_service = "state-service"
    message_envelope.correlation_id = "corr-005"
    message_envelope.message_id = "msg-005"
    message_envelope.entity_type = "user"
    message_envelope.entity_id = "user:edward"
    
    raw_payload = {
        "current_state": {"status": "pending"},
        "proposed_state": {"status": "active"},
        "entity_type": "user",
        "entity_id": "user:edward"
    }

    # Should return can_retry state, allowing another attempt
    idempotency_status = await service._check_processing_state(
        message_envelope,
        "corr-005:msg-005",
        "state-service"
    )
    
    assert idempotency_status == "can_retry"
    print("PASS: TC2 - Message at retry 2 can still be retried")


if __name__ == "__main__":
    import asyncio
    
    async def run_tests():
        await test_dlq_routing_after_max_retries()
        await test_dlq_routing_with_retry_count()
    
    asyncio.run(run_tests())
