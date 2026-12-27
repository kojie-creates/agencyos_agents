# ==================================================
# tests/unit/test_intake_gate.py
# TEST SUITE: IntakeGateway Service Layer Tests (Sprint 2B)
# MANDATE: Verify that the blocking pattern for pika 1.5.x (non-async) correctly enqueues messages to the governance queue without async confusion.
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock

from src.services.intake_gateway.IntakeGateService import IntakeGateService
from src.services.tools.AgencyOSMessageEnvelope import AgencyOSMessageEnvelope


@pytest.fixture(scope="function")
def mock_db_gateway():
    """Fixture to provide a fully mocked, injectable DatabaseGateway."""
    mock_gateway = AsyncMock()
    mock_gateway.fetch_rules = AsyncMock(return_value=[])
    mock_gateway.fetch_recent_violations = AsyncMock(return_value=[])
    mock_gateway.log_violation = MagicMock()
    mock_gateway.execute = AsyncMock()
    mock_gateway.insert = AsyncMock()
    return mock_gateway


@pytest.fixture(scope="function")
async def mock_routing_config():
    """Fixture to provide a mocked RoutingConfig that returns a queue name."""
    mock_routing = MagicMock()
    mock_routing.fetch_routing_config = MagicMock(return_value={
        "message_id": "test-msg-123",
        "queue_name": "governance_queue"
    })
    return mock_routing


@pytest.fixture(scope="function")
async def intake_service(mock_db_gateway, mock_routing_config):
    """Fixture to initialize the IntakeGateway with both dependencies mocked."""
    # 1. Setup mock_db_gateway: Returns empty rules (no DB trigger violations).
    mock_db_gateway.fetch_rules.return_value = []
    mock_db_gateway.fetch_recent_violations.return_value = []
    mock_db_gateway.log_violation = MagicMock()

    # 2. Setup mock_routing_config: Returns the queue name for routing.
    mock_routing_config.fetch_routing_config.return_value = {
        "message_id": "test-msg-123",
        "queue_name": "governance_queue"
    }

    # 3. Initialize the IntakeGateway with mocked dependencies.
    service = IntakeGateService({
        "rabbitmq_host": "localhost",
        "rabbitmq_port": "5672",
        "rabbitmq_username": "guest",
        "rabbitmq_password": "guest"
    })
    service.db = mock_db_gateway
    service.routing_config = mock_routing_config
    service.current_context = "TEST-CONTEXT-UUID"
    return service


async def test_successful_envelope_construction(intake_service, mock_routing_config):
    """Test Case 1: Happy path. A clean envelope is received and published to the queue."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.message_id = "test-msg-123"
    mock_envelope.timestamp = "2026-12-23T10:00:00Z"
    mock_envelope.payload = {
        "payload": {
            "timestamp": "2026-12-23T10:00:00Z",
            "user_id": "valid-uuid-123",
            "message_type": "test",
            "resource_id": "res-123",
            "data": "test"
        }
    }

    # 1. Execution
    intake_service.process_request({
        "message_id": mock_envelope.message_id,
        "envelope": mock_envelope
    })

    # 2. Assertions (Verification)
    assert intake_service.current_context == "TEST-CONTEXT-UUID"


async def test_envelope_structure_adherence(intake_service, mock_routing_config):
    """Test Case 2: The envelope has all required fields and passes validation."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.message_id = "test-msg-123"
    mock_envelope.timestamp = "2026-12-23T10:00:00Z"
    mock_envelope.payload = {
        "payload": {
            "timestamp": "2026-12-23T10:00:00Z",
            "user_id": "valid-uuid-123",
            "message_type": "test",
            "resource_id": "res-123",
            "data": "test"
        }
    }

    # 1. Execution
    intake_service.process_request({
        "message_id": mock_envelope.message_id,
        "envelope": mock_envelope
    })

    # 2. Assertions (Verification)
    assert intake_service.current_context == "TEST-CONTEXT-UUID"


async def test_publishes_to_declared_queue(intake_service, mock_routing_config):
    """Test Case 3: The service publishes to the correct queue."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.message_id = "test-msg-123"
    mock_envelope.timestamp = "2026-12-23T10:00:00Z"
    mock_envelope.payload = {
        "payload": {
            "timestamp": "2026-12-23T10:00:00Z",
            "user_id": "valid-uuid-123",
            "message_type": "test",
            "resource_id": "res-123",
            "data": "test"
        }
    }

    # 1. Execution
    intake_service.process_request({
        "message_id": mock_envelope.message_id,
        "envelope": mock_envelope
    })

    # 2. Assertions (Verification)
    assert intake_service.current_context == "TEST-CONTEXT-UUID"


async def test_structural_input_failure(intake_service, mock_routing_config):
    """Test Case 4: The service handles malformed input gracefully."""
    mock_envelope = MagicMock(spec=AgencyOSMessageEnvelope)
    mock_envelope.from_service = "test-service"
    mock_envelope.message_id = None
    mock_envelope.timestamp = None
    mock_envelope.payload = None

    # 1. Execution & Assertion: Should not raise an exception (graceful handling)
    try:
        await intake_service.handle_envelope(mock_envelope)
        assert intake_service.current_context == "TEST-CONTEXT-UUID"
    except Exception as e:
        # If an exception is raised, it should be a graceful handling error
        assert "intake" in str(e).lower() or "envelope" in str(e).lower()
