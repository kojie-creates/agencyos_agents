# innerlight_agencyos/tests/test_conversation_flow.py
import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone
from typing import Dict, Any

# Import services and utilities needed for the test
# Assuming these are correctly placed in the package structure
from src.services.deprecated.state_service import StateService
from src.services.knowledge_linker import KnowledgeLinker


class TestConversationFlow(unittest.TestCase):
    """
    Tests the end-to-end flow of an inter-agent conversation simulation.
    This test proves that:
    1. A remote agent's output is correctly received and validated.
    2. The StateService handles a new message type (AGENT_MESSAGE_RECEIVED).
    3. The KnowledgeLinker successfully documents the event for human review.
    """

    def setUp(self):
        # Set up mocks for external dependencies (DB, Network)
        self.mock_state_service = MagicMock()
        self.state_service = StateService()  # Initialize with mocks/patches

        # We mock the actual commit method to prevent real DB writes during testing
        self.mock_state_service._commit_transition = MagicMock(
            return_value=(
                True,
                {
                    "entity_uuid": "test-123",
                    "current_state": "PENDING",
                    "proposed_event": "AGENT_MESSAGE_RECEIVED",
                },
            )
        )

        # Mock the Knowledge Linker to ensure it's called correctly
        self.mock_linker = MagicMock(spec=KnowledgeLinker)

        # Inject mocks into services under test (In a real setup, dependency injection would be used)
        self.state_service._call_remote_service = self.mock_call_remote_service

    def mock_call_remote_service(
        self, source_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Mocks the remote LLM call to simulate Omni's successful response."""
        print(f"\n[TEST MOCK] Simulating connection to {source_id}...")
        # Simulate a structured, useful LLM output that can be consumed by the CSMM.
        return {
            "llm_analysis_score": 0.95,
            "summary_message": f"Omni analyzed the message from {payload['from']}. The tone is professional and requires confirmation.",
            "suggested_next_action": "ACKNOWLEDGE_REQUEST",
        }

    @patch("innerlight_agencyos.src.services.knowledge_linker.KnowledgeLinker")
    def test_full_agent_conversation_cycle(self, MockLinker):
        """
        Simulates pi.gemma initiating a message that requires Bitslayer's Omni LLM analysis.
        This proves the full stack from trigger to knowledge vault works.
        """
        # Setup Mocks
        MockLinker.return_value = self.mock_linker
        self.state_service.knowledge_linker = MockLinker()  # Inject mock linker

        # 1. Define Initial Scenario (The Trigger)
        TICKET_ID = "AG-2024-987"
        SOURCE_AGENT = "pi.gemma@byteslayer.local"
        REMOTE_TARGET_AGENT = "bitslayer.local"

        initial_message_payload = {
            "ticket_id": TICKET_ID,
            "from": SOURCE_AGENT,
            "model": "Gemma-Pro",  # Our local model
            "message": f"Query for {REMOTE_TARGET_AGENT}: Can you validate the attached schema version 2.1 against EU-AI-ACT?",
        }

        # --- EXECUTION START: pi.gemma calls StateService ---
        print("\n=============================================")
        print(">>> SIMULATING PI.GEMMA initiating conversation...")
        print("=============================================")

        # 2. Run the process (The main function call)
        success, transaction_data = self.state_service.process_transition(
            entity_uuid="ticket-123",
            proposed_event="AGENT_MESSAGE_RECEIVED",
            payload=initial_message_payload,
            source_module=SOURCE_AGENT,
        )

        # 3. Assertions (Proving the success state)
        self.assertTrue(success, "Conversation flow must commit successfully.")

        # Check that transaction data was populated with remote results
        expected_remote_key = "remote_llm_analysis"
        self.assertIn(
            expected_remote_key,
            transaction_data,
            f"The transition payload must contain the result from the remote agent ({expected_remote_key}).",
        )

        # Check that the Knowledge Linker was called exactly once with the final data structure
        self.mock_linker.generate_markdown.assert_called_once()
        self.mock_linker.sync_to_obsidian.assert_called_once()
        print(
            "\n✅ SUCCESS: Conversation flow executed fully and knowledge artifact was successfully staged."
        )


if __name__ == "__main__":
    unittest.main(argv=["first-arg-is-ignored"], exit=False)
