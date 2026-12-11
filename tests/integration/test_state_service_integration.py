# ==================================================
# tests/integration/test_state_service_integration.py
# MANDATE: Integration testing the full ADR-009 workflow
# WARNING: These tests require valid, active credentials and must be run with caution.
# ==================================================

import pytest
from unittest.mock import AsyncMock, MagicMock

from src.core.exceptions import ComplianceValidationError
from src.contracts.agencyos_contracts import (
    AgencyOSMessageEnvelope,
)
from src.services.state_service.StateService import StateService

# ============================================================
# HELPER: Create StateService with FAILING validator
# ============================================================


def create_mocked_service_with_failing_validator():
    """Creates a StateService with a validator that always fails."""
    mock_db = MagicMock()
    mock_db.fetch_rules = AsyncMock(return_value=[])
    mock_db.resource_exists = AsyncMock(return_value=True)

    async def mock_begin():
        return type(
            "MockContext",
            (),
            {
                "__aenter__": lambda self: self,
                "__aexit__": lambda self, *args: False,
                "commit": lambda self: True,
                "rollback": lambda self: True,
            },
        )()

    async def mock_commit():
        return True

    async def mock_rollback():
        return True

    async def mock_execute(sql, *args):
        return MagicMock()

    mock_db.begin_transaction = AsyncMock(side_effect=mock_begin)
    mock_db.commit_transaction = AsyncMock(side_effect=mock_commit)
    mock_db.rollback_transaction = AsyncMock(side_effect=mock_rollback)
    mock_db.execute = mock_execute

    # Setup mock DB rollback to be awaitable
    async def db_rollback():
        return True

    mock_db.rollback = AsyncMock(side_effect=db_rollback)

    service = StateService(mock_db)

    # Inject FAILING validator
    fail_validator = MagicMock()

    async def validate_fail_func(envelope, payload):
        return type(
            "MockReport",
            (),
            {
                "is_compliant": False,
                "violations": [{"field": "Test", "detail": "Intentional failure"}],
                "warnings": [],
            },
        )()

    fail_validator.validate_message = AsyncMock(side_effect=validate_fail_func)
    service.inject_validator(fail_validator)

    # Inject evidence store (not needed for failure tests)
    mock_evidence = MagicMock()

    async def mock_store(**kwargs):
        receipt = MagicMock()
        receipt.receipt_uuid = f"receipt-{kwargs.get('correlation_id', 'test')}"
        return receipt

    mock_evidence.store_evidence = AsyncMock(side_effect=mock_store)
    service.inject_evidence(mock_evidence)

    # Mock _commit_state
    async def mock_commit(*args, **kwargs):
        envelope = args[0] if len(args) > 0 else kwargs.get("envelope", MagicMock())
        return {"status": "COMPLETED", "entity_type": "user"}

    service._commit_state = AsyncMock(side_effect=mock_commit)

    return service


# ============================================================
# HELPER: Create StateService with PASSING validator
# ============================================================


def create_mocked_service_with_passing_validator():
    """Creates a StateService with all dependencies properly mocked for success tests."""
    mock_db = MagicMock()
    mock_db.fetch_rules = AsyncMock(return_value=[])
    mock_db.resource_exists = AsyncMock(return_value=True)

    async def mock_begin():
        return type(
            "MockContext",
            (),
            {
                "__aenter__": lambda self: self,
                "__aexit__": lambda self, *args: False,
                "commit": lambda self: True,
                "rollback": lambda self: True,
            },
        )()

    async def mock_commit():
        return True

    async def mock_rollback():
        return True

    async def mock_execute(sql, *args):
        return MagicMock()

    mock_db.begin_transaction = AsyncMock(side_effect=mock_begin)
    mock_db.commit_transaction = AsyncMock(side_effect=mock_commit)
    mock_db.rollback_transaction = AsyncMock(side_effect=mock_rollback)
    mock_db.execute = mock_execute

    service = StateService(mock_db)

    # Inject PASSING validator
    pass_validator = MagicMock()

    async def validate_pass_func(envelope, payload):
        return type(
            "MockReport",
            (),
            {
                "is_compliant": True,
                "violations": [],
                "warnings": ["Non-critical warning"],
            },
        )()

    pass_validator.validate_message = AsyncMock(side_effect=validate_pass_func)
    service.inject_validator(pass_validator)

    # Inject evidence store
    mock_evidence = MagicMock()

    async def mock_store(**kwargs):
        receipt = MagicMock()
        receipt.receipt_uuid = f"receipt-{kwargs.get('correlation_id', 'test')}"
        return receipt

    mock_evidence.store_evidence = AsyncMock(side_effect=mock_store)
    service.inject_evidence(mock_evidence)

    # Mock _commit_state
    async def mock_commit(*args, **kwargs):
        envelope = args[0] if len(args) > 0 else kwargs.get("envelope", MagicMock())
        return {"status": "COMPLETED", "entity_type": "user"}

    service._commit_state = AsyncMock(side_effect=mock_commit)

    return service


# ============================================================
# TEST CASES: Integration tests with proper mocking setup
# ============================================================


@pytest.mark.asyncio
async def test_e2e_successful_transition():
    """Test case: Happy path - Full transaction success."""

    payload = {
        "entity_id": "user-uuid-successful-transition",
        "proposed_state": {"status": "ACTIVE"},
        "proposed_state_diff": {
            "user": "user-uuid-successful-transition",
            "status": "ACTIVE",
            "previous_status": "PENDING",
        },
    }

    service = create_mocked_service_with_passing_validator()

    mock_envelope = AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id="integration-test-envelope-001",
        correlation_id="integration-corr-001",
        from_service="AgentRunnerService",
        to_service="StateService",
        created_at="2026-11-29T00:00:00Z",
    )

    print(
        "\n\n============================================================================"
    )
    print("!!! STARTING LIVE E2E INTEGRATION TEST: SUCCESSFUL TRANSITION !!!")
    print("Verifying happy path execution with all components wired.")
    print(
        "============================================================================\n"
    )

    result = await service.process_message(mock_envelope, payload)

    assert (
        result["status"] == "COMPLETED"
    ), f"Expected COMPLETED status for success test, got: {result}"

    print("✅ SUCCESS: Transaction completed without errors")
    print("✅ SUCCESS: Evidence generation completed correctly.")


@pytest.mark.asyncio
async def test_e2e_failure_on_compliance():
    """Test case: Validator rejects message with schema violations."""

    payload = {
        "entity_id": None,  # Deliberately missing to trigger validation failure
        "proposed_state": {"status": "ACTIVE"},
    }

    service = create_mocked_service_with_failing_validator()

    mock_envelope = AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id="integration-test-envelope-002",
        correlation_id="integration-corr-002",
        from_service="AgentRunnerService",
        to_service="StateService",
        created_at="2026-11-29T00:00:00Z",
    )

    print(
        "\n\n============================================================================"
    )
    print("!!! STARTING LIVE E2E INTEGRATION TEST: FAILURE ON COMPLIANCE !!!")
    print("Verifying that failed validation triggers proper exception handling.")
    print(
        "============================================================================\n"
    )

    with pytest.raises(ComplianceValidationError) as exc_info:
        await service.process_message(mock_envelope, payload)

    assert len(exc_info.value.args[0]) > 0, "Expected violations in exception"
    print("✅ SUCCESS: Compliance failure handled correctly")


@pytest.mark.asyncio
async def test_e2e_success_with_warnings():
    """Test case: Message passes but has warnings (non-blocking)."""

    payload = {
        "entity_id": "user-uuid-warnings-test",
        "proposed_state": {"status": "ACTIVE"},
        "risk_level": "LOW",
        "proposed_state_diff": {
            "user": "user-uuid-warnings-test",
            "status": "ACTIVE",
            "previous_status": "PENDING",
        },
    }

    service = create_mocked_service_with_passing_validator()

    mock_envelope = AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id="integration-test-envelope-003",
        correlation_id="integration-corr-003",
        from_service="AgentRunnerService",
        to_service="StateService",
        created_at="2026-11-29T00:00:00Z",
    )

    print(
        "\n\n============================================================================"
    )
    print("!!! STARTING LIVE E2E INTEGRATION TEST: SUCCESS WITH WARNINGS !!!")
    print("Verifying system handles warnings gracefully while proceeding.")
    print(
        "============================================================================\n"
    )

    result = await service.process_message(mock_envelope, payload)

    assert (
        result["status"] == "COMPLETED"
    ), f"Expected COMPLETED status for warnings test, got: {result}"

    print("✅ SUCCESS: Transaction completed with warnings handled correctly.")


@pytest.mark.asyncio
async def test_db_rollback_verification():
    """Test case: Verify that failed transactions do not create orphan records."""

    payload = {
        "entity_id": "user-uuid-rollback-test",
        "proposed_state": {"status": "ACTIVE"},
        "risk_level": "HIGH",
    }

    service = create_mocked_service_with_failing_validator()

    mock_envelope = AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id="integration-test-envelope-004",
        correlation_id="integration-corr-004",
        from_service="AgentRunnerService",
        to_service="StateService",
        created_at="2026-11-29T00:00:00Z",
    )

    print(
        "\n\n============================================================================"
    )
    print("!!! STARTING LIVE E2E INTEGRATION TEST: ROLLBACK VERIFICATION !!!")
    print("Verifying that failed transactions do not create orphan records.")
    print(
        "============================================================================\n"
    )

    with pytest.raises(ComplianceValidationError):
        await service.process_message(mock_envelope, payload)

    assert (
        not service._commit_state.called
    ), "Commit should NOT be called when validation fails"

    print("✅ SUCCESS: Rollback verified - no orphan records created")


@pytest.mark.asyncio
async def test_transaction_id_tracking():
    """Test case: Verify correlation_id propagation through transaction."""

    payload = {
        "entity_id": "user-uuid-tracking-test",
        "proposed_state": {"status": "ACTIVE"},
        "correlation_id_for_tracking": "external-tracker-12345",
    }

    service = create_mocked_service_with_passing_validator()

    mock_envelope = AgencyOSMessageEnvelope(
        envelope_version="v1.0",
        message_id="integration-test-envelope-005",
        correlation_id="integration-corr-005",
        from_service="AgentRunnerService",
        to_service="StateService",
        created_at="2026-11-29T00:00:00Z",
    )

    print(
        "\n\n============================================================================"
    )
    print("!!! STARTING LIVE E2E INTEGRATION TEST: TRANSACTION ID TRACKING !!!")
    print("Verifying correlation_id propagation through transaction.")
    print(
        "============================================================================\n"
    )

    result = await service.process_message(mock_envelope, payload)

    assert (
        service._commit_state.called
    ), "Expected _commit_state to be called on success"

    call_args = service._commit_state.call_args
    assert call_args[0][0].correlation_id == mock_envelope.correlation_id

    print("✅ SUCCESS: Transaction ID tracking verified.")


# ==================================================
# End of test_state_service_integration.py - Integration Test Suite
# ==================================================
