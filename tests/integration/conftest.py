# ==================================================
# tests/integration/conftest.py
# Setup fixtures for integration testing with Supabase Database Gateway
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock
import asyncio


@pytest.fixture(scope="session")
def mock_database_gateway():
    """
    Session-scoped mock database gateway for integration tests.
    Avoids requiring live DB connection for most tests.
    """
    mock_db = MagicMock()
    
    # Mock fetch_rules to return empty ruleset by default
    async def mock_fetch_rules(service_name):
        return []
    
    # Mock resource_exists to return True (resource exists in state)
    async def mock_resource_exists(resource_id):
        return True
    
    # Mock begin_transaction to return a context manager object
    class MockTransactionContext:
        async def __aenter__(self):
            return self
        
        async def __aexit__(self, exc_type, exc_val, exc_tb):
            pass
        
        def commit(self):
            return True
        
        def rollback(self):
            return True
    
    async def mock_begin_transaction():
        print(">>> [MOCK] Begin transaction (no DB needed)")
        return MockTransactionContext()
    
    async def mock_commit_transaction():
        print(">>> [MOCK] Commit transaction skipped")
        return True
    
    async def mock_rollback_transaction():
        print(">>> [MOCK] Rollback transaction skipped")
        return True
    
    # Mock execute with a simple in-memory dictionary for tracking writes
    class MockDBContext:
        def __init__(self):
            self.calls = []
            
    async def mock_execute(sql, *args):
        result = await mock_db.execute(sql, *args)
        return result
    
    mock_db.fetch_rules = AsyncMock(side_effect=mock_fetch_rules)
    mock_db.resource_exists = AsyncMock(side_effect=mock_resource_exists)
    mock_db.begin_transaction = AsyncMock(side_effect=mock_begin_transaction)
    mock_db.commit_transaction = AsyncMock(side_effect=mock_commit_transaction)
    mock_db.rollback_transaction = AsyncMock(side_effect=mock_rollback_transaction)
    mock_db.execute = mock_execute
    
    yield mock_db


@pytest.fixture(scope="function")
async def state_service_integration(mock_database_gateway):
    """
    Fixture creating StateService with mocked DB for integration tests.
    Allows testing orchestration logic without live DB connection.
    """
    from src.services.StateService import StateService
    
    service = StateService(mock_database_gateway)
    
    # Inject mock validator
    mock_validator = MagicMock()
    async def mock_validate(envelope, payload):
        return MagicMock(is_compliant=True, violations=[], warnings=[])
    mock_validator.validate_message = AsyncMock(side_effect=mock_validate)
    service.inject_validator(mock_validator)
    
    # Inject mock evidence store
    mock_evidence = MagicMock()
    async def mock_store(evidence_data):
        receipt = MagicMock()
        receipt.receipt_uuid = f"receipt-{evidence_data.get('correlation_id', 'test')}"
        return receipt
    mock_evidence.store_evidence = AsyncMock(side_effect=mock_store)
    service.inject_evidence(mock_evidence)
    
    # Mock commit_state to avoid DB calls (already handled by begin_transaction mock)
    async def mock_commit(envelope, new_state, proof_receipt):
        print(">>> [MOCK] Commit state skipped (DB connection not required)")
        return {"status": "COMPLETED", "entity_type": envelope.message_content.get("entity_type", "user")}
    
    service._commit_state = AsyncMock(side_effect=mock_commit)
    
    yield service


# ==================================================
# End of conftest.py - Integration test setup fixtures
# ==================================================
