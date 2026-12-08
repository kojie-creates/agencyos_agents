import unittest
import os
import json

from unittest.mock import patch
from datetime import datetime, timezone
from src.services.intake_gate import IntakeGateService


class TestIntakeGateService(unittest.TestCase):
    """Tests for the IntakeGateService class."""

    def setUp(self):
        """Set up a mock connection parameters dictionary before each test."""

        p = patch("src.services.intake_gate.pika")
        self.mock_pika = p.start()
        self.addCleanup(p.stop)

        e = patch.dict(os.environ)
        e.start()

        self.addCleanup(e.stop)

        os.environ.pop("RABBITMQ_QUEUE", None)

        self.mock_params = {
            "host": "localhost",
            "port": "5672",
            "user": "guest",
            "queue": "test_queue",  # Mocking the queue name for testing purposes
        }
        self.service = IntakeGateService(self.mock_params)

    def _generate_timestamp(self) -> str:
        """
        Generates the current time in strict ISO 8601 format, as required.
        """
        iso_date = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

        return iso_date

    def test_structural_input_failure(self):
        """Test that invalid input correctly triggers a rejection."""
        invalid_data = {"source_context": {"source_ip": "192.168.1.1"}}
        result = self.service.process_request(invalid_data)
        print("Structural Input Failure Test Result:", json.dumps(result, indent=2))

        self.assertEqual(result["status"], "REJECTED")
        self.assertIn("INPUT_FORMAT_ERROR", result["error_code"])

    def test_successful_envelope_construction(self):
        """Test that a valid input results in a correctly structured envelope."""

        valid_data = {
            "raw_input": "This is a perfectly formed message.",
            "source_context": {
                "source_ip": "192.168.1.1",
                "source_system": "ExternalAPI",
            },
        }
        result = self.service.process_request(valid_data)
        print(
            "Successful Envelope Construction Test Result:",
            json.dumps(result, indent=2),
        )
        self.assertIn("message_id", result)
        self.assertIn("correlation_id", result)
        self.assertIn("created_at", result)
        self.assertEqual(result["envelope_version"], "1.0.0")
        self.assertEqual(result["from_service"], "IntakeGate")
        self.assertEqual(result["to_service"], "compliance_engine")
        self.assertIn("message_content", result)
        self.assertEqual(result["status"], "ACCEPTED")
        self.assertEqual(result["message_content"]["validation_status"], "SUCCESS")

    def test_envelope_structure_adherence(self):
        """Test that the constructed envelope adheres to the expected structure."""

        valid_data = {
            "envelope_version": "1.0.0",
            "created_at": self._generate_timestamp(),
            "raw_input": "raw_input_data",
            "source_context": {"source_ip": "1.1.1.1"},
        }
        result = self.service.process_request(valid_data)

        # Verify the structure matches the expected AgencyOSMessageEnvelope fields "envelope_version": "1.0.0",
        self.assertIn("envelope_version", result)
        self.assertIn("created_at", result)
        self.assertIn("from_service", result)
        self.assertIn("message_content", result)
        self.assertIsInstance(result["message_id"], str)
        self.assertIsInstance(result["correlation_id"], str)
        self.assertIsInstance(result["created_at"], str)
        self.assertEqual(result["envelope_version"], "1.0.0")
        self.assertEqual(result["from_service"], "IntakeGate")
        self.assertEqual(result["to_service"], "compliance_engine")

    def test_publishes_to_declared_queue(self):
        """Routing key must equal queue name on the default exchange."""
        self.service.process_request(
            {"raw_input": "x", "source_context": {"source_ip": "1.1.1.1"}}
        )
        ch = self.mock_pika.BlockingConnection.return_value.channel.return_value
        ch.queue_declare.assert_called_once_with(queue="test_queue", durable=True)
        kwargs = ch.basic_publish.call_args.kwargs
        self.assertEqual(kwargs["routing_key"], "test_queue")
        self.assertEqual(kwargs["exchange"], "")


if __name__ == "__main__":
    unittest.main()
