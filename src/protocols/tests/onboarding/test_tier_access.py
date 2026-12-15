"""
Tests for WQ-UNI-150: Tier-Based Access & Experience Engine.

Tests all tier entitlements, feature checks, limit checks,
and unknown feature/resource handling.
"""
from __future__ import annotations

import pytest

from src.protocols.runtime.onboarding.tier_access import (
    AccessTier,
    TierEntitlement,
    TierAccessEngine,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> TierAccessEngine:
    """Create a fresh TierAccessEngine instance."""
    return TierAccessEngine()


# ---------------------------------------------------------------------------
# AccessTier Enum Tests
# ---------------------------------------------------------------------------

class TestAccessTierEnum:
    """Tests for the AccessTier enumeration."""

    def test_tier_values(self):
        """Test that all four tiers exist with correct values."""
        assert AccessTier.FREE.value == "free"
        assert AccessTier.STANDARD.value == "standard"
        assert AccessTier.PROFESSIONAL.value == "professional"
        assert AccessTier.ENTERPRISE.value == "enterprise"

    def test_tier_count(self):
        """Test that exactly four tiers exist."""
        assert len(list(AccessTier)) == 4

    def test_tier_is_string_enum(self):
        """Test that AccessTier is a string enum."""
        assert isinstance(AccessTier.FREE, str)
        assert AccessTier.FREE == "free"  # Can compare directly to string


# ---------------------------------------------------------------------------
# TierEntitlement Dataclass Tests
# ---------------------------------------------------------------------------

class TestTierEntitlement:
    """Tests for the TierEntitlement dataclass."""

    def test_entitlement_is_frozen(self):
        """Test that TierEntitlement is immutable (frozen)."""
        entitlement = TierEntitlement(
            tier=AccessTier.FREE,
            features=["feature1"],
            limits={"resource": 10},
        )
        with pytest.raises(AttributeError):
            entitlement.features = ["feature2"]  # type: ignore[misc]

    def test_entitlement_fields(self):
        """Test that TierEntitlement has correct fields."""
        entitlement = TierEntitlement(
            tier=AccessTier.STANDARD,
            features=["api_access", "dashboard"],
            limits={"requests_per_day": 100},
        )
        assert entitlement.tier == AccessTier.STANDARD
        assert entitlement.features == ["api_access", "dashboard"]
        assert entitlement.limits == {"requests_per_day": 100}

    def test_entitlement_deterministic(self):
        """Test that identical inputs produce identical entitlements."""
        e1 = TierEntitlement(
            tier=AccessTier.PROFESSIONAL,
            features=["a", "b"],
            limits={"x": 1},
        )
        e2 = TierEntitlement(
            tier=AccessTier.PROFESSIONAL,
            features=["a", "b"],
            limits={"x": 1},
        )
        assert e1 == e2

    def test_entitlement_to_dict(self):
        """Test that TierEntitlement.to_dict() returns a plain dict."""
        entitlement = TierEntitlement(
            tier=AccessTier.STANDARD,
            features=["api_access", "dashboard"],
            limits={"requests_per_day": 100},
        )
        d = entitlement.to_dict()
        assert d == {
            "tier": "standard",
            "features": ["api_access", "dashboard"],
            "limits": {"requests_per_day": 100},
        }


# ---------------------------------------------------------------------------
# TierAccessEngine: get_entitlement Tests
# ---------------------------------------------------------------------------

class TestGetEntitlement:
    """Tests for the get_entitlement method."""

    def test_free_entitlement(self, engine: TierAccessEngine):
        """Test FREE tier entitlement structure."""
        entitlement = engine.get_entitlement(AccessTier.FREE)
        assert entitlement.tier == AccessTier.FREE
        assert isinstance(entitlement.features, list)
        assert isinstance(entitlement.limits, dict)
        assert "basic_dashboard" in entitlement.features
        assert entitlement.limits["requests_per_day"] == 10

    def test_standard_entitlement(self, engine: TierAccessEngine):
        """Test STANDARD tier entitlement structure."""
        entitlement = engine.get_entitlement(AccessTier.STANDARD)
        assert entitlement.tier == AccessTier.STANDARD
        assert "api_access" in entitlement.features
        assert entitlement.limits["requests_per_day"] == 100

    def test_professional_entitlement(self, engine: TierAccessEngine):
        """Test PROFESSIONAL tier entitlement structure."""
        entitlement = engine.get_entitlement(AccessTier.PROFESSIONAL)
        assert entitlement.tier == AccessTier.PROFESSIONAL
        assert "advanced_analytics" in entitlement.features
        assert entitlement.limits["requests_per_day"] == 1000

    def test_enterprise_entitlement(self, engine: TierAccessEngine):
        """Test ENTERPRISE tier entitlement structure."""
        entitlement = engine.get_entitlement(AccessTier.ENTERPRISE)
        assert entitlement.tier == AccessTier.ENTERPRISE
        assert "sso_integration" in entitlement.features
        assert entitlement.limits["requests_per_day"] == -1  # unlimited

    def test_invalid_tier_raises(self, engine: TierAccessEngine):
        """Test that invalid tier raises ValueError."""
        with pytest.raises(ValueError, match="Invalid tier"):
            engine.get_entitlement("invalid")  # type: ignore[arg-type]

    def test_entitlement_returns_copy(self, engine: TierAccessEngine):
        """Test that get_entitlement returns the same frozen instance."""
        e1 = engine.get_entitlement(AccessTier.FREE)
        e2 = engine.get_entitlement(AccessTier.FREE)
        assert e1 is e2  # Same cached instance


# ---------------------------------------------------------------------------
# TierAccessEngine: check_feature Tests
# ---------------------------------------------------------------------------

class TestCheckFeature:
    """Tests for the check_feature method."""

    def test_free_basic_features(self, engine: TierAccessEngine):
        """Test FREE tier has basic features."""
        assert engine.check_feature(AccessTier.FREE, "basic_dashboard") is True
        assert engine.check_feature(AccessTier.FREE, "single_workflow") is True
        assert engine.check_feature(AccessTier.FREE, "email_support") is True

    def test_free_missing_features(self, engine: TierAccessEngine):
        """Test FREE tier lacks advanced features."""
        assert engine.check_feature(AccessTier.FREE, "api_access") is False
        assert engine.check_feature(AccessTier.FREE, "advanced_analytics") is False
        assert engine.check_feature(AccessTier.FREE, "sso_integration") is False

    def test_standard_features(self, engine: TierAccessEngine):
        """Test STANDARD tier features."""
        assert engine.check_feature(AccessTier.STANDARD, "api_access") is True
        assert engine.check_feature(AccessTier.STANDARD, "basic_analytics") is True
        assert engine.check_feature(AccessTier.STANDARD, "multi_workflow") is True

    def test_professional_features(self, engine: TierAccessEngine):
        """Test PROFESSIONAL tier features."""
        assert engine.check_feature(AccessTier.PROFESSIONAL, "priority_support") is True
        assert engine.check_feature(AccessTier.PROFESSIONAL, "webhook_support") is True
        assert engine.check_feature(AccessTier.PROFESSIONAL, "custom_integrations") is True

    def test_enterprise_features(self, engine: TierAccessEngine):
        """Test ENTERPRISE tier has all features."""
        assert engine.check_feature(AccessTier.ENTERPRISE, "dedicated_support") is True
        assert engine.check_feature(AccessTier.ENTERPRISE, "sso_integration") is True
        assert engine.check_feature(AccessTier.ENTERPRISE, "audit_logs") is True
        assert engine.check_feature(AccessTier.ENTERPRISE, "sla_guarantee") is True

    def test_unknown_feature_returns_false(self, engine: TierAccessEngine):
        """Test that unknown features return False (safe default)."""
        assert engine.check_feature(AccessTier.ENTERPRISE, "unknown_feature") is False
        assert engine.check_feature(AccessTier.FREE, "nonexistent") is False
        assert engine.check_feature(AccessTier.PROFESSIONAL, "") is False

    def test_invalid_tier_raises(self, engine: TierAccessEngine):
        """Test that invalid tier raises ValueError."""
        with pytest.raises(ValueError, match="Invalid tier"):
            engine.check_feature("invalid", "api_access")  # type: ignore[arg-type]

    def test_feature_progression(self, engine: TierAccessEngine):
        """Test that features accumulate across tiers."""
        # api_access should be in STANDARD and above
        assert engine.check_feature(AccessTier.FREE, "api_access") is False
        assert engine.check_feature(AccessTier.STANDARD, "api_access") is True
        assert engine.check_feature(AccessTier.PROFESSIONAL, "api_access") is True
        assert engine.check_feature(AccessTier.ENTERPRISE, "api_access") is True


# ---------------------------------------------------------------------------
# TierAccessEngine: check_limit Tests
# ---------------------------------------------------------------------------

class TestCheckLimit:
    """Tests for the check_limit method."""

    def test_free_limits(self, engine: TierAccessEngine):
        """Test FREE tier limits."""
        assert engine.check_limit(AccessTier.FREE, "requests_per_day") == 10
        assert engine.check_limit(AccessTier.FREE, "workflows_max") == 1
        assert engine.check_limit(AccessTier.FREE, "users_max") == 1
        assert engine.check_limit(AccessTier.FREE, "storage_mb") == 100

    def test_standard_limits(self, engine: TierAccessEngine):
        """Test STANDARD tier limits."""
        assert engine.check_limit(AccessTier.STANDARD, "requests_per_day") == 100
        assert engine.check_limit(AccessTier.STANDARD, "workflows_max") == 10
        assert engine.check_limit(AccessTier.STANDARD, "users_max") == 5
        assert engine.check_limit(AccessTier.STANDARD, "storage_mb") == 1000

    def test_professional_limits(self, engine: TierAccessEngine):
        """Test PROFESSIONAL tier limits."""
        assert engine.check_limit(AccessTier.PROFESSIONAL, "requests_per_day") == 1000
        assert engine.check_limit(AccessTier.PROFESSIONAL, "workflows_max") == 100
        assert engine.check_limit(AccessTier.PROFESSIONAL, "users_max") == 25
        assert engine.check_limit(AccessTier.PROFESSIONAL, "storage_mb") == 10000

    def test_enterprise_limits_unlimited(self, engine: TierAccessEngine):
        """Test ENTERPRISE tier has unlimited (-1) limits."""
        assert engine.check_limit(AccessTier.ENTERPRISE, "requests_per_day") == -1
        assert engine.check_limit(AccessTier.ENTERPRISE, "workflows_max") == -1
        assert engine.check_limit(AccessTier.ENTERPRISE, "users_max") == -1
        assert engine.check_limit(AccessTier.ENTERPRISE, "storage_mb") == -1
        assert engine.check_limit(AccessTier.ENTERPRISE, "api_calls_per_minute") == -1

    def test_unknown_resource_returns_zero(self, engine: TierAccessEngine):
        """Test that unknown resources return 0 (safe default)."""
        assert engine.check_limit(AccessTier.ENTERPRISE, "unknown_resource") == 0
        assert engine.check_limit(AccessTier.FREE, "nonexistent") == 0
        assert engine.check_limit(AccessTier.PROFESSIONAL, "") == 0

    def test_invalid_tier_raises(self, engine: TierAccessEngine):
        """Test that invalid tier raises ValueError."""
        with pytest.raises(ValueError, match="Invalid tier"):
            engine.check_limit("invalid", "requests_per_day")  # type: ignore[arg-type]

    def test_limit_progression(self, engine: TierAccessEngine):
        """Test that limits increase across tiers."""
        for resource in ["requests_per_day", "workflows_max", "users_max", "storage_mb"]:
            free = engine.check_limit(AccessTier.FREE, resource)
            standard = engine.check_limit(AccessTier.STANDARD, resource)
            professional = engine.check_limit(AccessTier.PROFESSIONAL, resource)
            enterprise = engine.check_limit(AccessTier.ENTERPRISE, resource)

            assert free < standard < professional
            assert professional < enterprise or enterprise == -1  # -1 means unlimited


# ---------------------------------------------------------------------------
# TierAccessEngine: Helper Methods Tests
# ---------------------------------------------------------------------------

class TestHelperMethods:
    """Tests for has_feature, get_limit, list_features, list_limits."""

    def test_has_feature_alias(self, engine: TierAccessEngine):
        """Test has_feature works as check_feature alias."""
        assert engine.has_feature(AccessTier.STANDARD, "api_access") is True
        assert engine.has_feature(AccessTier.FREE, "api_access") is False

    def test_get_limit_alias(self, engine: TierAccessEngine):
        """Test get_limit works as check_limit alias."""
        assert engine.get_limit(AccessTier.STANDARD, "requests_per_day") == 100
        assert engine.get_limit(AccessTier.FREE, "requests_per_day") == 10

    def test_list_features_returns_copy(self, engine: TierAccessEngine):
        """Test list_features returns a copy (not the original list)."""
        features1 = engine.list_features(AccessTier.STANDARD)
        features2 = engine.list_features(AccessTier.STANDARD)
        assert features1 == features2
        assert features1 is not features2  # Different list objects

    def test_list_limits_returns_copy(self, engine: TierAccessEngine):
        """Test list_limits returns a copy (not the original dict)."""
        limits1 = engine.list_limits(AccessTier.PROFESSIONAL)
        limits2 = engine.list_limits(AccessTier.PROFESSIONAL)
        assert limits1 == limits2
        assert limits1 is not limits2  # Different dict objects

    def test_list_features_contains_expected(self, engine: TierAccessEngine):
        """Test list_features contains expected features."""
        features = engine.list_features(AccessTier.ENTERPRISE)
        assert "sso_integration" in features
        assert "audit_logs" in features
        assert len(features) >= 10  # Enterprise has many features

    def test_list_limits_contains_expected(self, engine: TierAccessEngine):
        """Test list_limits contains expected resources."""
        limits = engine.list_limits(AccessTier.STANDARD)
        assert "requests_per_day" in limits
        assert "workflows_max" in limits
        assert "storage_mb" in limits


# ---------------------------------------------------------------------------
# Entitlement Matrix Tests
# ---------------------------------------------------------------------------

class TestEntitlementMatrix:
    """Comprehensive tests for the tier entitlement matrix."""

    def test_all_tiers_have_features(self, engine: TierAccessEngine):
        """Test that all tiers have at least one feature."""
        for tier in AccessTier:
            entitlement = engine.get_entitlement(tier)
            assert len(entitlement.features) > 0, f"{tier} has no features"

    def test_all_tiers_have_limits(self, engine: TierAccessEngine):
        """Test that all tiers have at least one limit defined."""
        for tier in AccessTier:
            entitlement = engine.get_entitlement(tier)
            assert len(entitlement.limits) > 0, f"{tier} has no limits"

    def test_enterprise_has_all_features(self, engine: TierAccessEngine):
        """Test that ENTERPRISE tier has all features from lower tiers."""
        enterprise_features = set(engine.list_features(AccessTier.ENTERPRISE))
        for tier in [AccessTier.FREE, AccessTier.STANDARD, AccessTier.PROFESSIONAL]:
            tier_features = set(engine.list_features(tier))
            assert tier_features.issubset(enterprise_features), \
                f"ENTERPRISE missing features from {tier}"

    def test_feature_counts_increase_by_tier(self, engine: TierAccessEngine):
        """Test that feature count increases with each tier."""
        free_count = len(engine.list_features(AccessTier.FREE))
        standard_count = len(engine.list_features(AccessTier.STANDARD))
        professional_count = len(engine.list_features(AccessTier.PROFESSIONAL))
        enterprise_count = len(engine.list_features(AccessTier.ENTERPRISE))

        assert free_count < standard_count
        assert standard_count < professional_count
        assert professional_count < enterprise_count

    def test_deterministic_entitlements(self, engine: TierAccessEngine):
        """Test that entitlements are deterministic across calls."""
        for tier in AccessTier:
            e1 = engine.get_entitlement(tier)
            e2 = engine.get_entitlement(tier)
            assert e1 == e2
            assert e1.features == e2.features
            assert e1.limits == e2.limits
