"""
runtime/secrets/tests/test_revocation.py -- WQ-335

Unit tests for RevocationPublisher.
"""

import pytest
from datetime import datetime, timezone

from src.protocols.runtime.secrets_management.revocation_publisher import RevocationPublisher
from src.protocols.runtime.secrets_management.key_schema import RevocationEvent, KeyState


class TestRevocationPublisher:
    """Tests for the revocation fan-out publisher."""

    def setup_method(self):
        self.publisher = RevocationPublisher()

    def test_publish_creates_event_with_unique_propagation_id(self):
        event1 = self.publisher.publish("key-001", "admin", "test revocation")
        event2 = self.publisher.publish("key-001", "admin", "test revocation")

        assert event1.key_id == "key-001"
        assert event2.key_id == "key-001"
        assert event1.propagation_id != event2.propagation_id

    def test_subscriber_receives_event(self):
        received = []

        def handler(event: RevocationEvent) -> None:
            received.append(event)

        self.publisher.subscribe(handler)
        self.publisher.publish("key-001", "admin", "compromised")

        assert len(received) == 1
        assert received[0].key_id == "key-001"
        assert received[0].reason == "compromised"

    def test_multiple_subscribers_all_receive_event(self):
        received1 = []
        received2 = []

        self.publisher.subscribe(lambda e: received1.append(e))
        self.publisher.subscribe(lambda e: received2.append(e))

        self.publisher.publish("key-001", "admin", "rotation")

        assert len(received1) == 1
        assert len(received2) == 1

    def test_revoke_checks_state_before_publishing(self):
        def fake_state_getter(key_id):
            return KeyState.REVOKED

        with pytest.raises(ValueError, match="already in terminal state"):
            self.publisher.revoke("key-001", "admin", "test", state_getter=fake_state_getter)