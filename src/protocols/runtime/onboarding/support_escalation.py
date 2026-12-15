"""
WQ-UNI-154 — Support Escalation & Billing Trigger Engine.

Implements escalation evaluation and billing trigger logic for support
usage threshold violations. Provides escalation event generation and
tier-based escalation rules.

Reference Pattern: runtime/compliance/hipaa_npp.py

Dependencies:
  - AccessTier from tier_access.py
  - UsageThresholdResult from support_usage.py

Admissibility rules enforced:
  1. All dataclasses frozen — immutability guarantees determinism.
  2. escalated_at is ISO8601 UTC timestamp.
  3. billing_triggered = True when threshold exceeded for STANDARD+ tiers.
  4. Returns None when no escalation needed (under threshold).
  5. All outputs deterministic and reproducible under identical conditions.

Tier-based Escalation Rules:
  - FREE: No billing trigger (usage denied or capped)
  - STANDARD: Billing triggered on threshold exceeded
  - PROFESSIONAL: Billing triggered on threshold exceeded
  - ENTERPRISE: Billing triggered on threshold exceeded (custom billing)
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.protocols.runtime.onboarding.tier_access import AccessTier
from src.protocols.runtime.onboarding.support_usage import UsageThresholdResult


# ---------------------------------------------------------------------------
# Escalation Event
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EscalationEvent:
    """
    Immutable record of a support escalation event.

    Generated when a usage threshold is exceeded and escalation is warranted.
    Contains all information needed for billing and support response.

    Fields:
        event_id:           Unique identifier for this escalation (uuid4).
        user_id:            Identifier of the user being escalated.
        reason:             Human-readable reason for the escalation.
        tier:               AccessTier of the user at escalation time.
        billing_triggered:  True if billing system should be notified.
        escalated_at:       ISO8601 UTC timestamp of escalation.

    Admissibility:
        - Frozen: True (immutable after construction)
        - escalated_at: ISO8601 UTC timestamp
        - billing_triggered: True only for STANDARD+ tiers when exceeded
        - reason: Must be non-empty string
    """
    event_id: str
    user_id: str
    reason: str
    tier: AccessTier
    billing_triggered: bool
    escalated_at: str

    def __post_init__(self) -> None:
        """Validate escalation event."""
        if not self.reason or not self.reason.strip():
            raise ValueError("EscalationEvent reason must be non-empty")

    def to_dict(self) -> Dict:
        """Convert to dictionary representation."""
        return {
            "event_id": self.event_id,
            "user_id": self.user_id,
            "reason": self.reason,
            "tier": self.tier.value,
            "billing_triggered": self.billing_triggered,
            "escalated_at": self.escalated_at,
        }


# ---------------------------------------------------------------------------
# Support Escalation Engine
# ---------------------------------------------------------------------------

class SupportEscalationEngine:
    """
    Engine for evaluating support escalations and triggering billing.

    Responsibilities:
      - evaluate_escalation(): Evaluate usage result and generate escalation.
      - get_escalations(): Retrieve escalation history for a user.
      - get_all_escalations(): Retrieve all escalations.

    Escalation Logic:
      - FREE tier: No escalation (usage simply capped/denied)
      - STANDARD+ tiers: Escalation with billing_triggered=True

    All operations are deterministic and thread-safe.
    """

    def __init__(self) -> None:
        """Initialize the Support Escalation Engine."""
        self._lock = threading.Lock()
        self._escalations: Dict[str, List[EscalationEvent]] = {}

    def _should_trigger_billing(self, tier: AccessTier) -> bool:
        """
        Determine if billing should be triggered for the given tier.

        Args:
            tier: The AccessTier to check.

        Returns:
            True if billing should be triggered for this tier.

        Billing Rules:
            - FREE: False (usage capped, no billing)
            - STANDARD: True (overage billing)
            - PROFESSIONAL: True (overage billing)
            - ENTERPRISE: True (custom billing arrangements)
        """
        return tier != AccessTier.FREE

    def _build_escalation_reason(
        self,
        usage_result: UsageThresholdResult,
        tier: AccessTier,
    ) -> str:
        """
        Build a human-readable reason for the escalation.

        Args:
            usage_result: The UsageThresholdResult that triggered escalation.
            tier: The AccessTier of the user.

        Returns:
            Human-readable reason string.
        """
        violation_info = ""
        if usage_result.violation_kind:
            violation_info = f" ({usage_result.violation_kind.value})"

        return (
            f"User {usage_result.user_id} exceeded {usage_result.threshold_name} "
            f"threshold{violation_info}: {usage_result.current_usage} > "
            f"{usage_result.threshold_limit} [{tier.value} tier]"
        )

    def evaluate_escalation(
        self,
        user_id: str,
        usage_result: UsageThresholdResult,
        tier: AccessTier,
    ) -> Optional[EscalationEvent]:
        """
        Evaluate a usage threshold result and generate an escalation if needed.

        Args:
            user_id:       Identifier of the user being evaluated.
            usage_result:  The UsageThresholdResult from usage evaluation.
            tier:          The AccessTier of the user.

        Returns:
            EscalationEvent if escalation is warranted, None otherwise.

        Escalation Conditions:
            - usage_result.exceeded must be True
            - Returns None when under threshold (no escalation needed)

        Billing Trigger Conditions:
            - billing_triggered = True for STANDARD+ tiers
            - billing_triggered = False for FREE tier
        """
        # No escalation if threshold not exceeded
        if not usage_result.exceeded:
            return None

        # Verify user_id consistency
        if usage_result.user_id != user_id:
            raise ValueError(
                f"user_id mismatch: evaluate_escalation received '{user_id}' "
                f"but UsageThresholdResult has '{usage_result.user_id}'"
            )

        # Determine if billing should be triggered
        billing_triggered = self._should_trigger_billing(tier)

        # Build escalation reason
        reason = self._build_escalation_reason(usage_result, tier)

        # Create escalation event
        event = EscalationEvent(
            event_id=str(uuid.uuid4()),
            user_id=user_id,
            reason=reason,
            tier=tier,
            billing_triggered=billing_triggered,
            escalated_at=datetime.now(timezone.utc).isoformat(),
        )

        # Store the escalation
        with self._lock:
            if user_id not in self._escalations:
                self._escalations[user_id] = []
            self._escalations[user_id].append(event)

        return event

    def get_escalations(self, user_id: str) -> List[EscalationEvent]:
        """
        Retrieve all escalation events for a specific user.

        Args:
            user_id: Identifier of the user.

        Returns:
            List of EscalationEvent for the user.
            Returns empty list if no escalations found.
        """
        with self._lock:
            return list(self._escalations.get(user_id, []))

    def get_all_escalations(self) -> Dict[str, List[EscalationEvent]]:
        """
        Retrieve all escalation events for all users.

        Returns:
            Dictionary mapping user_id to list of EscalationEvent.
            Returns a copy to prevent external modification.
        """
        with self._lock:
            return {
                user_id: list(events)
                for user_id, events in self._escalations.items()
            }

    def clear_escalations(self, user_id: Optional[str] = None) -> None:
        """
        Clear escalation events.

        Args:
            user_id: If provided, clear only escalations for this user.
                     If None, clear all escalations.
        """
        with self._lock:
            if user_id is not None:
                self._escalations.pop(user_id, None)
            else:
                self._escalations.clear()

    def get_escalation_count(self, user_id: str) -> int:
        """
        Get the count of escalation events for a user.

        Args:
            user_id: Identifier of the user.

        Returns:
            Number of escalation events for the user.
        """
        with self._lock:
            events = self._escalations.get(user_id, [])
            return len(events)

    def has_billing_triggered(self, user_id: str) -> bool:
        """
        Check if any escalation for a user has triggered billing.

        Args:
            user_id: Identifier of the user.

        Returns:
            True if at least one escalation has billing_triggered=True.
        """
        with self._lock:
            events = self._escalations.get(user_id, [])
            return any(event.billing_triggered for event in events)

    def get_billing_triggered_escalations(
        self, user_id: str
    ) -> List[EscalationEvent]:
        """
        Get only escalations that have triggered billing.

        Args:
            user_id: Identifier of the user.

        Returns:
            List of EscalationEvent with billing_triggered=True.
        """
        with self._lock:
            events = self._escalations.get(user_id, [])
            return [e for e in events if e.billing_triggered]
