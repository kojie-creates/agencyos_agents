"""
Tests for WQ-UNI-154 — Support Escalation & Billing Trigger Engine.

Tests cover:
  - Escalation evaluation logic
  - Billing trigger conditions
  - Tier-based escalation rules
  - No-escalation when under threshold
  - Escalation retrieval
"""

import dataclasses
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from src.protocols.runtime.onboarding.tier_access import AccessTier
from src.protocols.runtime.onboarding.support_usage import (
    ThresholdViolationKind,
    UsageThresholdResult,
)
from typing import Optional

from src.protocols.runtime.onboarding.support_escalation import (
    EscalationEvent,
    SupportEscalationEngine,
)


class TestEscalationEvent(unittest.TestCase):
    """Tests for EscalationEvent dataclass."""

    def test_escalation_event_is_frozen(self) -> None:
        """EscalationEvent must be frozen (immutable)."""
        event = EscalationEvent(
            event_id="test-id",
            user_id="user-123",
            reason="Test escalation",
            tier=AccessTier.STANDARD,
            billing_triggered=True,
            escalated_at="2026-04-14T12:00:00Z",
        )
        with self.assertRaises(dataclasses.FrozenInstanceError):
            event.user_id = "user-456"

    def test_escalation_event_creation(self) -> None:
        """Test creating a valid EscalationEvent."""
        event = EscalationEvent(
            event_id="evt-001",
            user_id="user-123",
            reason="Threshold exceeded",
            tier=AccessTier.PROFESSIONAL,
            billing_triggered=True,
            escalated_at="2026-04-14T12:00:00Z",
        )
        self.assertEqual(event.event_id, "evt-001")
        self.assertEqual(event.user_id, "user-123")
        self.assertEqual(event.reason, "Threshold exceeded")
        self.assertEqual(event.tier, AccessTier.PROFESSIONAL)
        self.assertTrue(event.billing_triggered)
        self.assertEqual(event.escalated_at, "2026-04-14T12:00:00Z")

    def test_escalation_event_to_dict(self) -> None:
        """Test EscalationEvent.to_dict() serialization."""
        event = EscalationEvent(
            event_id="evt-002",
            user_id="user-456",
            reason="Billing trigger",
            tier=AccessTier.ENTERPRISE,
            billing_triggered=False,
            escalated_at="2026-04-14T13:00:00Z",
        )
        result = event.to_dict()
        self.assertEqual(result["event_id"], "evt-002")
        self.assertEqual(result["user_id"], "user-456")
        self.assertEqual(result["reason"], "Billing trigger")
        self.assertEqual(result["tier"], "enterprise")
        self.assertFalse(result["billing_triggered"])

    def test_escalation_event_empty_reason_raises(self) -> None:
        """EscalationEvent with empty reason should raise ValueError."""
        with self.assertRaises(ValueError) as ctx:
            EscalationEvent(
                event_id="evt-003",
                user_id="user-789",
                reason="",
                tier=AccessTier.FREE,
                billing_triggered=False,
                escalated_at="2026-04-14T14:00:00Z",
            )
        self.assertIn("reason", str(ctx.exception))

    def test_escalation_event_whitespace_reason_raises(self) -> None:
        """EscalationEvent with whitespace-only reason should raise."""
        with self.assertRaises(ValueError):
            EscalationEvent(
                event_id="evt-004",
                user_id="user-789",
                reason="   ",
                tier=AccessTier.FREE,
                billing_triggered=False,
                escalated_at="2026-04-14T14:00:00Z",
            )


class TestSupportEscalationEngine(unittest.TestCase):
    """Tests for SupportEscalationEngine."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.engine = SupportEscalationEngine()

    def _create_usage_result(
        self,
        user_id: str,
        exceeded: bool,
        current: int = 150,
        limit: int = 100,
        violation_kind: Optional[ThresholdViolationKind] = None,
    ) -> UsageThresholdResult:
        """Helper to create UsageThresholdResult for testing."""
        return UsageThresholdResult(
            evaluation_id="eval-001",
            user_id=user_id,
            threshold_name="api_calls_daily",
            current_usage=current,
            threshold_limit=limit,
            exceeded=exceeded,
            violation_kind=violation_kind,
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    # -------------------------------------------------------------------------
    # Test: No escalation when under threshold
    # -------------------------------------------------------------------------

    def test_no_escalation_when_under_threshold(self) -> None:
        """Returns None when usage is under threshold."""
        usage_result = self._create_usage_result(
            user_id="user-001",
            exceeded=False,
            current=50,
            limit=100,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-001",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        self.assertIsNone(result)

    def test_no_escalation_when_at_threshold(self) -> None:
        """Returns None when usage equals threshold (not exceeded)."""
        usage_result = self._create_usage_result(
            user_id="user-002",
            exceeded=False,
            current=100,
            limit=100,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-002",
            usage_result=usage_result,
            tier=AccessTier.PROFESSIONAL,
        )
        self.assertIsNone(result)

    # -------------------------------------------------------------------------
    # Test: Escalation evaluation when threshold exceeded
    # -------------------------------------------------------------------------

    def test_escalation_when_threshold_exceeded(self) -> None:
        """Returns EscalationEvent when threshold is exceeded."""
        usage_result = self._create_usage_result(
            user_id="user-003",
            exceeded=True,
            current=150,
            limit=100,
            violation_kind=ThresholdViolationKind.QUOTA_EXCEEDED,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-003",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        self.assertIsNotNone(result)
        self.assertIsInstance(result, EscalationEvent)
        self.assertEqual(result.user_id, "user-003")
        self.assertTrue(result.billing_triggered)

    def test_escalation_event_has_valid_event_id(self) -> None:
        """EscalationEvent has a valid UUID event_id."""
        usage_result = self._create_usage_result(
            user_id="user-004",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-004",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        # Should be a valid UUID string
        import uuid
        uuid.UUID(result.event_id)  # Should not raise

    def test_escalation_event_has_iso8601_timestamp(self) -> None:
        """escalated_at is a valid ISO8601 UTC timestamp."""
        usage_result = self._create_usage_result(
            user_id="user-005",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-005",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        # Should be parseable as ISO8601
        datetime.fromisoformat(result.escalated_at)

    def test_escalation_reason_is_descriptive(self) -> None:
        """Escalation reason contains relevant details."""
        usage_result = self._create_usage_result(
            user_id="user-006",
            exceeded=True,
            current=200,
            limit=100,
            violation_kind=ThresholdViolationKind.RATE_LIMIT_EXCEEDED,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-006",
            usage_result=usage_result,
            tier=AccessTier.PROFESSIONAL,
        )
        self.assertIn("user-006", result.reason)
        self.assertIn("api_calls_daily", result.reason)
        self.assertIn("200", result.reason)
        self.assertIn("100", result.reason)
        self.assertIn("rate_limit_exceeded", result.reason)

    # -------------------------------------------------------------------------
    # Test: Billing trigger logic by tier
    # -------------------------------------------------------------------------

    def test_free_tier_no_billing_trigger(self) -> None:
        """FREE tier: escalation without billing trigger."""
        usage_result = self._create_usage_result(
            user_id="user-free",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-free",
            usage_result=usage_result,
            tier=AccessTier.FREE,
        )
        self.assertIsNotNone(result)
        self.assertFalse(result.billing_triggered)

    def test_standard_tier_billing_trigger(self) -> None:
        """STANDARD tier: billing triggered on exceedance."""
        usage_result = self._create_usage_result(
            user_id="user-standard",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-standard",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        self.assertIsNotNone(result)
        self.assertTrue(result.billing_triggered)

    def test_professional_tier_billing_trigger(self) -> None:
        """PROFESSIONAL tier: billing triggered on exceedance."""
        usage_result = self._create_usage_result(
            user_id="user-pro",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-pro",
            usage_result=usage_result,
            tier=AccessTier.PROFESSIONAL,
        )
        self.assertIsNotNone(result)
        self.assertTrue(result.billing_triggered)

    def test_enterprise_tier_billing_trigger(self) -> None:
        """ENTERPRISE tier: billing triggered on exceedance."""
        usage_result = self._create_usage_result(
            user_id="user-enterprise",
            exceeded=True,
        )
        result = self.engine.evaluate_escalation(
            user_id="user-enterprise",
            usage_result=usage_result,
            tier=AccessTier.ENTERPRISE,
        )
        self.assertIsNotNone(result)
        self.assertTrue(result.billing_triggered)

    # -------------------------------------------------------------------------
    # Test: User ID consistency check
    # -------------------------------------------------------------------------

    def test_user_id_mismatch_raises(self) -> None:
        """Raises ValueError if user_id doesn't match UsageThresholdResult."""
        usage_result = self._create_usage_result(
            user_id="user-original",
            exceeded=True,
        )
        with self.assertRaises(ValueError) as ctx:
            self.engine.evaluate_escalation(
                user_id="user-different",
                usage_result=usage_result,
                tier=AccessTier.STANDARD,
            )
        self.assertIn("user_id mismatch", str(ctx.exception))

    # -------------------------------------------------------------------------
    # Test: Escalation retrieval
    # -------------------------------------------------------------------------

    def test_get_escalations_empty(self) -> None:
        """Returns empty list for user with no escalations."""
        result = self.engine.get_escalations("user-nonexistent")
        self.assertEqual(result, [])

    def test_get_escalations_single(self) -> None:
        """Returns single escalation for user."""
        usage_result = self._create_usage_result(
            user_id="user-single",
            exceeded=True,
        )
        self.engine.evaluate_escalation(
            user_id="user-single",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        escalations = self.engine.get_escalations("user-single")
        self.assertEqual(len(escalations), 1)
        self.assertEqual(escalations[0].user_id, "user-single")

    def test_get_escalations_multiple(self) -> None:
        """Returns all escalations for user in order."""
        for i in range(3):
            usage_result = self._create_usage_result(
                user_id="user-multi",
                exceeded=True,
                current=100 + i * 50,
                limit=100,
            )
            self.engine.evaluate_escalation(
                user_id="user-multi",
                usage_result=usage_result,
                tier=AccessTier.PROFESSIONAL,
            )
        escalations = self.engine.get_escalations("user-multi")
        self.assertEqual(len(escalations), 3)

    def test_get_all_escalations(self) -> None:
        """Returns all escalations for all users."""
        # Create escalations for multiple users
        for user_id in ["user-a", "user-b", "user-c"]:
            usage_result = self._create_usage_result(
                user_id=user_id,
                exceeded=True,
            )
            self.engine.evaluate_escalation(
                user_id=user_id,
                usage_result=usage_result,
                tier=AccessTier.STANDARD,
            )
        all_escalations = self.engine.get_all_escalations()
        self.assertEqual(len(all_escalations), 3)
        self.assertIn("user-a", all_escalations)
        self.assertIn("user-b", all_escalations)
        self.assertIn("user-c", all_escalations)

    # -------------------------------------------------------------------------
    # Test: Clear escalations
    # -------------------------------------------------------------------------

    def test_clear_escalations_single_user(self) -> None:
        """Clear escalations for a specific user."""
        usage_result = self._create_usage_result(
            user_id="user-clear",
            exceeded=True,
        )
        self.engine.evaluate_escalation(
            user_id="user-clear",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        self.engine.clear_escalations("user-clear")
        escalations = self.engine.get_escalations("user-clear")
        self.assertEqual(escalations, [])

    def test_clear_escalations_all_users(self) -> None:
        """Clear all escalations when no user_id provided."""
        for user_id in ["user-a", "user-b"]:
            usage_result = self._create_usage_result(
                user_id=user_id,
                exceeded=True,
            )
            self.engine.evaluate_escalation(
                user_id=user_id,
                usage_result=usage_result,
                tier=AccessTier.STANDARD,
            )
        self.engine.clear_escalations()
        self.assertEqual(self.engine.get_all_escalations(), {})

    # -------------------------------------------------------------------------
    # Test: Escalation count
    # -------------------------------------------------------------------------

    def test_get_escalation_count(self) -> None:
        """Returns correct count of escalations for user."""
        for i in range(5):
            usage_result = self._create_usage_result(
                user_id="user-count",
                exceeded=True,
            )
            self.engine.evaluate_escalation(
                user_id="user-count",
                usage_result=usage_result,
                tier=AccessTier.STANDARD,
            )
        count = self.engine.get_escalation_count("user-count")
        self.assertEqual(count, 5)

    # -------------------------------------------------------------------------
    # Test: Billing triggered check
    # -------------------------------------------------------------------------

    def test_has_billing_triggered_true(self) -> None:
        """Returns True when any escalation has billing_triggered."""
        usage_result = self._create_usage_result(
            user_id="user-billing",
            exceeded=True,
        )
        self.engine.evaluate_escalation(
            user_id="user-billing",
            usage_result=usage_result,
            tier=AccessTier.STANDARD,
        )
        self.assertTrue(self.engine.has_billing_triggered("user-billing"))

    def test_has_billing_triggered_false(self) -> None:
        """Returns False when no escalation has billing_triggered."""
        usage_result = self._create_usage_result(
            user_id="user-free-billing",
            exceeded=True,
        )
        self.engine.evaluate_escalation(
            user_id="user-free-billing",
            usage_result=usage_result,
            tier=AccessTier.FREE,
        )
        self.assertFalse(self.engine.has_billing_triggered("user-free-billing"))

    def test_get_billing_triggered_escalations(self) -> None:
        """Returns only escalations with billing_triggered=True."""
        # Create FREE tier escalation (no billing)
        usage_result_free = self._create_usage_result(
            user_id="user-mixed",
            exceeded=True,
            current=150,
        )
        self.engine.evaluate_escalation(
            user_id="user-mixed",
            usage_result=usage_result_free,
            tier=AccessTier.FREE,
        )
        # Create STANDARD tier escalation (billing triggered)
        usage_result_std = self._create_usage_result(
            user_id="user-mixed",
            exceeded=True,
            current=200,
        )
        self.engine.evaluate_escalation(
            user_id="user-mixed",
            usage_result=usage_result_std,
            tier=AccessTier.STANDARD,
        )
        billing_escalations = self.engine.get_billing_triggered_escalations(
            "user-mixed"
        )
        self.assertEqual(len(billing_escalations), 1)
        self.assertTrue(billing_escalations[0].billing_triggered)


class TestTierBasedEscalation(unittest.TestCase):
    """Integration tests for tier-based escalation behavior."""

    def setUp(self) -> None:
        self.engine = SupportEscalationEngine()

    def test_all_tiers_escalate_on_exceedance(self) -> None:
        """All tiers produce escalations when threshold exceeded."""
        tiers = [
            AccessTier.FREE,
            AccessTier.STANDARD,
            AccessTier.PROFESSIONAL,
            AccessTier.ENTERPRISE,
        ]
        for tier in tiers:
            usage_result = UsageThresholdResult(
                evaluation_id="eval-tier",
                user_id=f"user-{tier.value}",
                threshold_name="test_threshold",
                current_usage=150,
                threshold_limit=100,
                exceeded=True,
                violation_kind=ThresholdViolationKind.QUOTA_EXCEEDED,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )
            result = self.engine.evaluate_escalation(
                user_id=f"user-{tier.value}",
                usage_result=usage_result,
                tier=tier,
            )
            self.assertIsNotNone(
                result,
                f"Expected escalation for {tier.value} tier",
            )

    def test_billing_trigger_matrix(self) -> None:
        """Verify billing trigger matrix for all tiers."""
        expected_billing = {
            AccessTier.FREE: False,
            AccessTier.STANDARD: True,
            AccessTier.PROFESSIONAL: True,
            AccessTier.ENTERPRISE: True,
        }
        for tier, expect_billing in expected_billing.items():
            usage_result = UsageThresholdResult(
                evaluation_id="eval-billing",
                user_id=f"user-billing-{tier.value}",
                threshold_name="test_threshold",
                current_usage=150,
                threshold_limit=100,
                exceeded=True,
                violation_kind=ThresholdViolationKind.QUOTA_EXCEEDED,
                evaluated_at=datetime.now(timezone.utc).isoformat(),
            )
            result = self.engine.evaluate_escalation(
                user_id=f"user-billing-{tier.value}",
                usage_result=usage_result,
                tier=tier,
            )
            self.assertEqual(
                result.billing_triggered,
                expect_billing,
                f"Billing trigger mismatch for {tier.value} tier",
            )


if __name__ == "__main__":
    unittest.main()

