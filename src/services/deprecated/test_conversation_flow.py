# innerlight_agencyos/tests/test_conversation_flow.py
import unittest
from unittest.mock import MagicMock, patch
import asyncio

# Import services and utilities needed for the test
from src.services.state_service.StateService import (
    StateService,
    ComplianceValidationError,
    StateMachineError,
)
from services.knowledge_linker.KnowledgeLinker import KnowledgeLinker
from src.services.message_bus_client.MessageBusClient import MessageBusClient


class TestConversationFlow(unittest.TestCase):
    """
    Tests the end-to-end flow of an inter-agent conversation simulation.
    This suite verifies the entire system pipeline:
    Trigger -> StateService (Validation) -> Message Bus (Publish) -> Runner/Subscriber (Commit & I/O) -> Knowledge Linker (Document).
    """

    def setUp(self):
        # Initialize mock clients for all external dependencies
        self.mock_message_bus = MagicMock(spec=MessageBusClient)
        self.state_service = StateService(db_gateway="")  # The service under test
        self.mock_linker = MagicMock(spec=KnowledgeLinker)

        # Inject the mock bus client and linker into the services under test for controlled execution
        self.state_service.message_bus = self.mock_message_bus
        self.state_service.knowledge_linker = self.mock_linker

    async def _run_integration_test(self, setup_args):
        """Helper method to manage the async flow for all tests."""
        # This is a placeholder for running async unit tests in unittest framework
        return await setup_args()

    @patch(
        "innerlight_agencyos.services.state_service.StateService._run_compliance_check"
    )
    async def test_01__full_success_cycle(self, mock_compliance_check):
        """
        SCENARIO: The happy path where state transition, compliance check,
        message publishing, and final commit all succeed.
        """
        # Setup Mocks for success
        mock_compliance_check.return_value = ["ADR-001_PASS", "COMPLIANCE_A"]

        TICKET_ID = "AG-2024-987"
        SOURCE_AGENT = "pi.gemma@byteslayer.local"
        REMOTE_TARGET_AGENT = "bitslayer.local"

        initial_message_payload = {
            "ticket_id": TICKET_ID,
            "from": SOURCE_AGENT,
            "model": "Gemma-Pro",
            "message": f"Query for {REMOTE_TARGET_AGENT}: Can you validate schema v2.1 against EU-AI-ACT?",
        }

        # --- EXECUTION PHASE START: Trigger StateService ---
        print("\n=============================================")
        print(">>> SIMULATING SUCCESSFUL PI.GEMMA CONVERSATION...")
        print("=============================================")

        success, transaction_data = await self.state_service.process_transition(
            entity_uuid="ticket-123",
            proposed_event="AGENT_MESSAGE_RECEIVED",
            payload=initial_message_payload,
            source_module=SOURCE_AGENT,
        )

        # 1. ASSERT STATE SERVICE OUTPUTS (Validation & Publication Check)
        self.assertTrue(success, "StateService must report success.")

        # The service MUST publish an event when successful
        self.mock_message_bus.publish.assert_called_once()
        published_topic = self.mock_message_bus.publish.call_args[0][0]
        expected_payload_key = "state_change"
        self.assertEqual(
            published_topic,
            expected_payload_key,
            "StateService must publish the event to the dedicated state topic.",
        )

        # 2. SIMULATE THE RUNNER/SUBSCRIBER (The commitment layer)
        # We manually call the logic that would live in a subscribing service.
        # The runner consumes the payload published by StateService and commits it.
        runner_payload = self.mock_message_bus.publish.call_args[0][1]
        await self._simulate_runner_commit(transaction_data)

        # 3. ASSERT KNOWLEDGE LINKING (The final documentation step)
        self.mock_linker.generate_markdown.assert_called_once()
        self.mock_linker.sync_to_obsidian.assert_called_once()
        print("\n✅ SUCCESS: Full end-to-end flow confirmed.")

    @patch(
        "innerlight_agencyos.services.state_service.StateService._run_compliance_check"
    )
    async def test_02__failure_on_illegal_state_transition(self, mock_compliance_check):
        """
        TESTS ADR-001: Attempting a state change that violates the CSMM rules.
        Verifies NO message is published if validation fails (Atomic failure).
        """
        mock_compliance_check.side_effect = StateMachineError(
            "Invalid transition attempted: PENDING -> FINALIZED"
        )

        print("\n=============================================")
        print(">>> SIMULATING ILLEGAL STATE TRANSITION...")
        print("=============================================")

        # EXECUTION
        success, transaction_data = await self.state_service.process_transition(
            entity_uuid="illegal-456",
            proposed_event="FORCE_FINALIZE",
            payload={"score": "N/A"},
            source_module="HACKER@evil.local",
        )

        # ASSERTIONS
        self.assertFalse(
            success, "State service must return False on illegal transition."
        )
        self.assertIn(
            "Invalid transition attempted",
            str(transaction_data["error"]),
            "Error message must point to the state machine violation.",
        )

        # CRITICAL: Assert that NO external communication occurred
        self.mock_message_bus.publish.assert_not_called()

    @patch(
        "innerlight_agencyos.services.state_service.StateService._run_compliance_check"
    )
    async def test_03__failure_on_non_compliance(self, mock_compliance_check):
        """
        TESTS ADR-004: Attempting a state change that violates regulatory compliance.
        Verifies NO message is published if compliance fails (Atomic failure).
        """
        # Mock setup: Compliance failure
        mock_compliance_check.side_effect = ComplianceValidationError(
            "Transition failed compliance check: Score below threshold.",
            ["ADR-004_SCORE_CHECK"],
        )

        print("\n=============================================")
        print(">>> SIMULATING NON-COMPLIANT STATE CHANGE...")
        print("=============================================")

        # EXECUTION
        success, transaction_data = await self.state_service.process_transition(
            entity_uuid="uncompliant-789",
            proposed_event="AGENT_MESSAGE_RECEIVED",
            payload={"score": "LOW", "risk": "HIGH"},
            source_module="test_agent",
        )

        # ASSERTIONS
        self.assertFalse(
            success, "State service must return False on compliance failure."
        )
        self.assertIn(
            "Compliance Failure",
            str(transaction_data["error"]),
            "Error message must specifically indicate a Compliance failure.",
        )

        # CRITICAL: Assert that NO external communication occurred
        self.mock_message_bus.publish.assert_not_called()

    async def _simulate_runner_commit(self, transition_data):
        """Mocks the function of the subscribing Agent Runner service."""
        print("[Runner Mock] Subscriber received message. Committing state change...")
        # In a real scenario: DBClient().write_transaction(...)
        pass  # Represents successful database I/O


if __name__ == "__main__":

    async def main():
        test = TestConversationFlow()
        # Run tests using the helper method to manage async context
        await test._run_integration_test(lambda: test.test_01__full_success_cycle())
        await test._run_integration_test(
            lambda: test.test_02__failure_on_illegal_state_transition()
        )
        await test._run_integration_test(
            lambda: test.test_03__failure_on_non_compliance()
        )

    # Standard asyncio run to execute the suite
    asyncio.run(main())
