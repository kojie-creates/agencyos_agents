"""
Pytest fixtures for AgencyOS testing (Phase 1-3)
"""

import pytest
from unittest.mock import Mock, AsyncMock, MagicMock


@pytest.fixture
def mock_db_gateway():
    """Create a mock database gateway with async methods."""
    mock = Mock()
    mock.begin_transaction = AsyncMock(return_value="txn-001")
    mock.commit_transaction = AsyncMock(return_value=True)
    mock.rollback = AsyncMock(return_value=True)
    mock.execute_one = AsyncMock(return_value=None)
    mock.execute = AsyncMock(return_value=1)
    
    return mock


@pytest.fixture
def mock_validator():
    """Create a mock compliance validator."""
    mock = Mock()
    mock.validate_message = AsyncMock(return_value=MagicMock(
        is_compliant=True,
        violations=[]
    ))
    return mock


@pytest.fixture
def mock_evidence_store():
    """Create a mock evidence store."""
    from unittest.mock import MagicMock
    
    mock = Mock()
    mock.store_evidence = AsyncMock(return_value=MagicMock(
        receipt_uuid="proof-uuid-001"
    ))
    return mock
