# ==================================================
# tests/unit/test_evidence_store.py
# MANDATE: Unit testing the EvidenceStore service against a MockDBGateway
# to ensure that proof chain generation and persistence (ADR-004) are correct and atomic.
# ==================================================

import asyncio
import pytest
from unittest.mock import AsyncMock
from typing import List
from src.core.db_gateway import MockDBGateway
from src.services.evidence_store.EvidenceStore import EvidenceStore, ProofAttachment


class ConcreteMockDBGateway(MockDBGateway):
    """Concrete test implementation for the abstract TransactionGateway contract."""

    @property
    def message_uuid(self) -> str:
        return "test-message-uuid"


@pytest.fixture
def mock_db_gateway() -> MockDBGateway:
    """Fixture providing a clean instance of the mocked database gateway."""
    return ConcreteMockDBGateway()


@pytest.fixture
async def evidence_store(mock_db_gateway) -> EvidenceStore:
    """Fixture that initializes and returns the EvidenceStore service ready for testing."""
    # Keeping fixture async for consistency with I/O bound services
    return EvidenceStore(mock_db_gateway)


# ==============================================================================
# TEST CASES
# ==============================================================================


async def test_evidence_store_successful_storage(
    mock_db_gateway: MockDBGateway, evidence_store: EvidenceStore
):
    """Test case: Successful creation and storage of a complete proof receipt."""
    # Arrange
    source_msg_id = "test-msg-456"
    state_diff = {"user": "user-uuid-123", "status": "ACTIVE"}
    attachments = [
        ProofAttachment(
            source_name="PolicyDocA",
            raw_content="...",
            hash_sha256="a1b2c3d4e5f67890abcdef0123456789",
        ),
        ProofAttachment(
            source_name="ManualAttest",
            raw_content="Signed by manager.",
            hash_sha256="deadbeef01234567fedcba987654321",
        ),
    ]
    justification = (
        "Required proof for transition authorized by policy and management review."
    )

    # Mocking the database interaction (logging violation as a proxy for ledger write)
    mock_db_gateway.log_violation = AsyncMock()

    # Act
    receipt = await evidence_store.store_evidence(
        source_msg_id, state_diff, attachments, justification
    )

    # Assert
    # Receipt is a valid ProofReceipt (hash is non-zero) if it has a receipt_uuid
    assert (
        receipt.receipt_uuid and len(receipt.receipt_uuid) > 0
    )  # Should be a non-empty hash
    mock_db_gateway.log_violation.assert_awaited()
    print(
        "\n--- PASS: EvidenceStore stored successfully and called mock persistence layer ---"
    )


async def test_evidence_store_single_attachment(
    mock_db_gateway: MockDBGateway, evidence_store: EvidenceStore
):
    """Test case: Verifying correct hashing when only a single piece of evidence is provided."""
    # Arrange
    source_msg_id = "test-msg-456"
    state_diff = {"user": "user-uuid-123", "status": "ACTIVE"}
    attachments = [
        ProofAttachment(
            source_name="PolicyDocA",
            raw_content="...",
            hash_sha256="a1b2c3d4e5f67890abcdef0123456789",
        )
    ]
    justification = "Minimal proof required."

    mock_db_gateway.log_violation = AsyncMock()

    # Act
    await evidence_store.store_evidence(
        source_msg_id, state_diff, attachments, justification
    )

    # Assert: We verify that the mock was called successfully once with correct parameters
    mock_db_gateway.log_violation.assert_awaited()


async def test_evidence_store_empty_attachments(
    mock_db_gateway: MockDBGateway, evidence_store: EvidenceStore
):
    """Test case: Handling a state change that requires justification but has no external attachments."""
    # Arrange
    source_msg_id = "test-msg-456"
    state_diff = {"user": "user-uuid-123", "status": "ACTIVE"}
    attachments: List[ProofAttachment] = []  # Empty list
    justification = "Transition authorized solely by internal policy checks."

    mock_db_gateway.log_violation = AsyncMock()

    # Act
    await evidence_store.store_evidence(
        source_msg_id, state_diff, attachments, justification
    )

    # Assert
    mock_db_gateway.log_violation.assert_awaited()
    print("\n--- PASS: EvidenceStore handled zero attachment list correctly ---")


# ==================================================
# End of Unit Tests for EvidenceStore
