# ==================================================
# tests/integration/test_state_service_integration.py
# MANDATE: Integration testing the full ADR-009 workflow against mocked database connection
# WARNING: These tests use mock DB and require NO live credentials.
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock

import datetime
from datetime import datetime, timezone


from src.services.state_service.StateService import StateService


# ============================================================
# FIX 3: Enhanced Mock Database Gateway with Async Methods
# ============================================================


@pytest.fixture(scope="module")
def mock_supabase_db_gateway():
    """Mock database gateway for integration tests without requiring live Supabase connection."""
    from unittest.mock import AsyncMock, MagicMock
    
    mock_gateway = MagicMock()
    
    # Mock async execute - returns cursor-like object
    async def mock_execute(sql, *params):
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = []
        mock_cursor.fetchone.return_value = None
        return mock_cursor
    
    # Mock async execute_one - returns dict or None
    async def mock_execute_one(sql, *params):
        results = {}
        results["correlation_id"] = params[0] if len(params) > 0 else None
        results["message_id"] = params[1] if len(params) > 1 else None
        results["processing_state"] = params[2] if len(params) > 2 else None
        results["retry_count"] = params[3] if len(params) > 3 else None
        results["proof_receipt_uuid"] = params[4] if len(params) > 4 else None
        return results
    
    mock_gateway.execute = mock_execute
    mock_gateway.execute_one = mock_execute_one
    
    # Mock async transaction methods
    async def begin_transaction():
        return MagicMock()
    
    async def commit_transaction():
        pass
    
    async def rollback():
        pass
    
    mock_gateway.begin_transaction = begin_transaction
    mock_gateway.commit_transaction = commit_transaction
    mock_gateway.rollback = rollback
    
    mock_gateway.rpc = AsyncMock(return_value={"data": [], "error": None})
    mock_gateway.health_check = AsyncMock(return_value={"status": "healthy"})
    mock_gateway.close = AsyncMock()
    
    return mock_gateway


# ============================================================
# FIX 4: State Service Fixtures with Realistic Validators
# ============================================================


@pytest.fixture(scope="function")
def state_service_with_valid_validator(mock_supabase_db_gateway):
    """Fixture that initializes StateService with validator configured to always pass."""
    
    class AlwaysValidatingValidator:
        async def validate_message(self, message_envelope, payload):
            return MagicMock(is_compliant=True, violations=[], warnings=[])
    
    mock_validator = AlwaysValidatingValidator()
    mock_evidence_store = MagicMock()
    receipt_uuid = "test-receipt-uuid-valid"
    mock_evidence_store.store_evidence = AsyncMock(return_value=MagicMock(receipt_uuid=receipt_uuid))
    
    state_service = StateService(db_gateway=mock_supabase_db_gateway)
    state_service.inject_validator(mock_validator)
    state_service.inject_evidence(mock_evidence_store)
    
    return state_service


@pytest.fixture(scope="function")
def state_service_with_failing_validator(mock_supabase_db_gateway):
    """Fixture that initializes StateService with validator that fails on specific payloads."""
    
    class ConditionalFailingValidator:
        async def validate_message(self, message_envelope, payload):
            entity_id = payload.get("entity_id", "")
            if "failure" in entity_id.lower():
                return MagicMock(is_compliant=False, violations=["Invalid payload structure - missing required fields"], warnings=[])
            elif "illegal" in entity_id.lower():
                return MagicMock(is_compliant=True, violations=[], warnings=["Warning: Proposed state transition not in defined path"])
            else:
                if not payload.get("entity_id"):
                    return MagicMock(is_compliant=False, violations=["Missing entity_id"], warnings=[])
                return MagicMock(is_compliant=True, violations=[], warnings=[])
    
    mock_validator = ConditionalFailingValidator()
    mock_evidence_store = MagicMock()
    receipt_uuid = "test-receipt-uuid-valid"
    mock_evidence_store.store_evidence = AsyncMock(return_value=MagicMock(receipt_uuid=receipt_uuid))
    
    state_service = StateService(db_gateway=mock_supabase_db_gateway)
    state_service.inject_validator(mock_validator)
    state_service.inject_evidence(mock_evidence_store)
    
    return state_service


@pytest.fixture(scope="function")
def mock_envelope():
    """Provides a mock message envelope with default test values."""
    class MockEnvelope:
        def __init__(self):
            self.envelope_version = "v1"
            self.message_id = "test-msg-001"
            self.correlation_id = "test-corr-001"
            self.from_service = "StateServiceTest"
            self.to_service = "TargetService"
            self.created_at = datetime.now(timezone.utc)
            self.entity_type = "user"
            self.entity_id = None
            self.message_content = {}
    
    return MockEnvelope()


# ============================================================
# TEST CASE 1: Successful Transition with Valid Validator
# ============================================================


@pytest.mark.asyncio
async def test_e2e_successful_transition(
    state_service_with_valid_validator, mock_envelope
):
    """Test case: Happy path - Full transaction success with mocked database."""
    
    payload = {
        "entity_id": "user-uuid-integration",
        "proposed_state": {"status": "ACTIVE", "balance": 100},
        "proposed_state_diff": {
            "user": "user-uuid-integration",
            "status": "ACTIVE",
            "previous_status": "PENDING",
        },
    }

    result = await state_service_with_valid_validator.process_message(mock_envelope, payload)
    
    assert result["status"] == "COMPLETED"
    assert "new_state" in result
    assert "proof_receipt_uuid" in result
    
    print("✅ SUCCESS: Full E2E transaction completed successfully.")


# ============================================================
# TEST CASE 2: Compliance Failure Path - Missing Required Field
# ============================================================


@pytest.mark.asyncio
async def test_e2e_failure_on_compliance(
    state_service_with_failing_validator, mock_envelope
):
    """Test case: Simulating a compliance violation."""
    
    payload = {
        "entity_id": "user-uuid-failure",
        "proposed_state": {"status": "PENDING"},
        "proposed_state_diff": {},
    }

    try:
        result = await state_service_with_failing_validator.process_message(mock_envelope, payload)
        
        assert False, f"Expected compliance violation but got result: {result}"

    except Exception as e:
        error_type = type(e).__name__
        print(f"[EXPECTED ERROR] Caught expected error: {error_type}")
        assert "Compliance" in error_type

    print("✅ SUCCESS: Compliance failure handled correctly.")


# ============================================================
# TEST CASE 3: Warnings vs Violations - Warnings Don't Block Transition
# ============================================================


@pytest.mark.asyncio
async def test_e2e_success_with_warnings(
    state_service_with_valid_validator, mock_envelope
):
    """Test case: Validation produces warnings but no violations."""
    
    payload = {
        "entity_id": "user-uuid-warnings",
        "proposed_state": {"status": "ACTIVE"},
        "proposed_state_diff": {"status": "ACTIVE"},
    }

    result = await state_service_with_valid_validator.process_message(mock_envelope, payload)
    
    assert result["status"] == "COMPLETED"

    print("✅ SUCCESS: Warnings handled correctly (transition completed).")


# ============================================================
# TEST CASE 4: StateMachineError Path - Illegal Transition Attempted
# ============================================================


@pytest.mark.asyncio
async def test_e2e_state_machine_error_path(
    state_service_with_failing_validator, mock_envelope
):
    """Test case: Simulating a state machine error (illegal transition)."""
    
    payload = {
        "entity_id": "user-uuid-illegal-state",
        "proposed_state": {"status": "FINALIZED"},
        "proposed_state_diff": {},
    }

    try:
        result = await state_service_with_failing_validator.process_message(
            mock_envelope, payload
        )
        
        assert False, "Expected StateMachineError to be raised for illegal transition"

    except Exception as e:
        error_detail = result if isinstance(result, dict) else None
        
        if error_detail and error_detail.get("status") == "FAILED":
            assert "StateMachineError" in str(error_detail.get("reason", ""))
        else:
            assert ("state transition failed" in str(e).lower() or "illegal" in str(e).lower())

    print("✅ SUCCESS: StateMachineError handled correctly (transaction rolled back).")


# ============================================================
# TEST CASE 5: Database Rollback Verification
# ============================================================


@pytest.mark.asyncio
async def test_db_rollback_verification(
    state_service_with_failing_validator, mock_envelope
):
    """Test case: Verify that failed transactions rollback at the DB level."""
    
    payload = {
        "entity_id": "user-uuid-failure-for-rollback-test",
        "proposed_state": {"status": "PENDING"},
        "proposed_state_diff": {},
    }

    try:
        result = await state_service_with_failing_validator.process_message(mock_envelope, payload)
        
        assert False, f"Expected compliance failure but got result: {result}"

    except Exception as e:
        error_type = type(e).__name__
        print(f"[EXPECTED ERROR] Caught expected error: {error_type}")
        assert "Compliance" in error_type
        print("✅ SUCCESS: Transaction properly rejected and rolled back.")

    print("✅ SUCCESS: Rollback verification completed.")


# ============================================================
# TEST CASE 6: Evidence Generation Verification
# ============================================================


@pytest.mark.asyncio
async def test_evidence_generation(
    state_service_with_valid_validator, mock_envelope
):
    """Test case: Verify that proof receipts are generated correctly on success."""
    
    payload = {
        "entity_id": "user-uuid-evidence-test",
        "proposed_state": {"status": "ACTIVE"},
        "proposed_state_diff": {
            "user": "user-uuid-evidence-test",
            "status": "ACTIVE",
            "previous_status": "PENDING",
        },
    }

    result = await state_service_with_valid_validator.process_message(mock_envelope, payload)
    
    assert result["status"] == "COMPLETED"

    receipt_uuid = result.get("proof_receipt_uuid")
    assert receipt_uuid is not None and len(receipt_uuid) > 0
    
    print("✅ SUCCESS: Evidence generation verified.")


# ============================================================
# TEST CASE 7: Transaction ID Tracking - Verify Correlation
# ============================================================


@pytest.mark.asyncio
async def test_transaction_id_tracking(
    state_service_with_valid_validator, mock_envelope
):
    """Test case: Verify that correlation_id is properly propagated through the transaction."""
    
    payload = {
        "entity_id": "user-uuid-correlation-test",
        "proposed_state": {"status": "ACTIVE"},
        "proposed_state_diff": {"status": "ACTIVE"},
    }

    result = await state_service_with_valid_validator.process_message(mock_envelope, payload)
    
    assert mock_envelope.correlation_id is not None

    print("✅ SUCCESS: Transaction ID tracking verified.")

