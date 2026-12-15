"""
Pytest Conftest for MQ Integration Tests
========================================
Provides fixtures and configurations for async testing.
"""

import pytest


@pytest.fixture
def sample_message():
    """Provide a sample message for testing."""
    return {
        "message_id": "MSG-TEST-001",
        "correlation_id": "corr-test-456",
        "from_service": "compliance_engine",
        "to_service": "state_management",
        "payload": {
            "entity_type": "ComplianceRecord",
            "entity_uuid": "uuid-test-123",
            "proposed_state": {"status": "REVIEWED", "score": 85.5},
        }
    }


@pytest.fixture
def mock_validator():
    """Provide a mock validator for testing."""
    from unittest.mock import AsyncMock, MagicMock
    
    mock_validator = AsyncMock()
    mock_report = AsyncMock()
    mock_report.is_compliant = True
    mock_report.violations = []
    mock_validator.validate_message = AsyncMock(return_value=mock_report)
    
    return mock_validator


@pytest.fixture
def mock_evidence_store():
    """Provide a mock evidence store for testing."""
    from unittest.mock import AsyncMock, MagicMock
    
    mock_store = AsyncMock()
    mock_receipt = AsyncMock()
    mock_receipt.receipt_uuid = "receipt-uuid-test"
    mock_receipt.justification = "Test justification"
    mock_store.store_evidence = AsyncMock(return_value=mock_receipt)
    
    return mock_store


@pytest.fixture
def mock_state_service():
    """Provide a mock state service for testing."""
    from unittest.mock import AsyncMock, MagicMock
    
    mock_state = AsyncMock()
    mock_result = {"status": "COMPLETED"}
    mock_state.process_transition = AsyncMock(return_value=mock_result)
    
    return mock_state


@pytest.fixture
def mock_knowledge_linker():
    """Provide a mock knowledge linker for testing."""
    from unittest.mock import AsyncMock, MagicMock
    
    mock_knowledge = AsyncMock()
    mock_knowledge.generate_markdown = AsyncMock(return_value="test markdown")
    mock_knowledge.sync_to_obsidian = AsyncMock(return_value=True)
    
    return mock_knowledge
