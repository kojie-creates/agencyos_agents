"""
WQ-UNI-153 — Access Tier Enumeration for Support Usage Tracking.

Defines the AccessTier enum and tier entitlement system used across
support usage tracking and threshold enforcement.

Tiers:
  FREE        -- Free tier; 10 requests/day limit
  STANDARD    -- Standard tier; 100 requests/day limit
  PROFESSIONAL -- Professional tier; 1000 requests/day limit
  ENTERPRISE  -- Enterprise tier; 10000 requests/day limit
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional


class AccessTier(str, Enum):
    """
    Access tier enumeration for support usage tracking.

    Each tier corresponds to a daily request threshold per (user_id, request_type) pair.
    Values are lowercase strings for JSON serialization compatibility.
    """
    FREE = "free"
    STANDARD = "standard"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


@dataclass(frozen=True)
class TierEntitlement:
    """
    Immutable entitlement configuration for an access tier.

    Fields:
        tier:       The AccessTier this entitlement corresponds to.
        features:   List of feature flags enabled for this tier.
        limits:     Dict of limit names to their values for this tier.
    """
    tier: AccessTier
    features: List[str]
    limits: Dict[str, int]

    def to_dict(self) -> dict:
        return {
            "tier": self.tier.value,
            "features": list(self.features),
            "limits": dict(self.limits),
        }


class TierAccessEngine:
    """
    Engine for evaluating tier-based entitlements and feature access.

    Responsibilities:
      - get_entitlement(): Retrieve the entitlement configuration for a tier.
      - check_feature(): Verify if a feature is enabled for a tier.
      - check_limit(): Check a specific limit value for a tier.

    Built-in entitlements are defined for all 4 tiers with appropriate
    features and limits for support access control.
    """

    # Built-in entitlement configurations for each tier
    ENTITLEMENTS: Dict[AccessTier, TierEntitlement] = {
        AccessTier.FREE: TierEntitlement(
            tier=AccessTier.FREE,
            features=["basic_dashboard", "single_workflow", "email_support"],
            limits={
                "requests_per_day": 10,
                "workflows_max": 1,
                "users_max": 1,
                "storage_mb": 100,
                "api_calls_per_minute": 5,
                "concurrent_sessions": 1,
            },
        ),
        AccessTier.STANDARD: TierEntitlement(
            tier=AccessTier.STANDARD,
            features=["basic_dashboard", "single_workflow", "email_support",
                      "api_access", "basic_analytics", "multi_workflow"],
            limits={
                "requests_per_day": 100,
                "workflows_max": 10,
                "users_max": 5,
                "storage_mb": 1000,
                "api_calls_per_minute": 30,
                "concurrent_sessions": 3,
            },
        ),
        AccessTier.PROFESSIONAL: TierEntitlement(
            tier=AccessTier.PROFESSIONAL,
            features=["basic_dashboard", "single_workflow", "email_support",
                      "api_access", "basic_analytics", "multi_workflow",
                      "advanced_analytics", "priority_support",
                      "webhook_support", "custom_integrations"],
            limits={
                "requests_per_day": 1000,
                "workflows_max": 100,
                "users_max": 25,
                "storage_mb": 10000,
                "api_calls_per_minute": 100,
                "concurrent_sessions": 10,
            },
        ),
        AccessTier.ENTERPRISE: TierEntitlement(
            tier=AccessTier.ENTERPRISE,
            features=[
                "basic_dashboard", "single_workflow", "email_support",
                "api_access", "basic_analytics", "multi_workflow",
                "advanced_analytics", "priority_support", "webhook_support",
                "custom_integrations", "dedicated_support", "sso_integration",
                "audit_logs", "sla_guarantee",
            ],
            limits={
                "requests_per_day": -1,
                "workflows_max": -1,
                "users_max": -1,
                "storage_mb": -1,
                "api_calls_per_minute": -1,
                "concurrent_sessions": -1,
            },
        ),
    }

    def get_entitlement(self, tier: AccessTier) -> TierEntitlement:
        """
        Retrieve the entitlement configuration for a given tier.

        Args:
            tier: The AccessTier to get entitlements for.

        Returns:
            TierEntitlement with features and limits for the tier.

        Raises:
            KeyError: If the tier is not recognized.
        """
        if tier not in self.ENTITLEMENTS:
            raise ValueError(f"Invalid tier: {tier}")
        return self.ENTITLEMENTS[tier]

    def check_feature(self, tier: AccessTier, feature: str) -> bool:
        """
        Check if a specific feature is enabled for a tier.

        Args:
            tier:    The AccessTier to check.
            feature: The feature name to check for.

        Returns:
            True if the feature is enabled, False otherwise.
        """
        entitlement = self.get_entitlement(tier)
        return feature in entitlement.features

    def check_limit(self, tier: AccessTier, limit_name: str) -> int:
        """
        Get a specific limit value for a tier.

        Args:
            tier:       The AccessTier to check.
            limit_name: The name of the limit to retrieve.

        Returns:
            The limit value if it exists, 0 otherwise (safe default per test contract).
        """
        entitlement = self.get_entitlement(tier)
        return entitlement.limits.get(limit_name, 0)

    def has_feature(self, tier: AccessTier, feature: str) -> bool:
        """Alias for check_feature — returns True if tier has the feature."""
        return self.check_feature(tier, feature)

    def get_limit(self, tier: AccessTier, limit_name: str) -> int:
        """Alias for check_limit — returns the limit value or 0 for unknown."""
        return self.check_limit(tier, limit_name)

    def list_features(self, tier: AccessTier) -> List[str]:
        """
        List all features enabled for a tier.

        Args:
            tier: The AccessTier to get features for.

        Returns:
            List of feature names enabled for the tier.
        """
        entitlement = self.get_entitlement(tier)
        return list(entitlement.features)

    def list_limits(self, tier: AccessTier) -> Dict[str, int]:
        """
        List all limits for a tier as a dict copy (does not expose the internal dict).

        Args:
            tier: The AccessTier to get limits for.

        Returns:
            A copy of the limits dict for the tier.
        """
        entitlement = self.get_entitlement(tier)
        return dict(entitlement.limits)
