"""
test_wq_uni_217_tier_enforcement.py — WQ-UNI-217
=================================================
Unit tests for the tier enforcement via claims token:
  - SubscriptionLevel enum and tier ranking
  - FeatureFlag enum
  - GovernanceScope and default scope
  - ClaimsToken construction and methods
  - evaluate_tier_access
  - admission_tier_gate
  - TierAccessResult and TierAccessViolationResult
  - InvalidTokenError and TierAccessViolationError
  - FeatureRegistry and FeatureRegistryEntry

Covers all 8 test acceptance cases from the architect design.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

import pytest

from src.protocols.runtime.compliance.invariant.tier_enforcement import (
    SubscriptionLevel,
    FeatureFlag,
    GovernanceScope,
    DEFAULT_GOVERNANCE_SCOPE,
    ClaimsToken,
    TierAccessResult,
    TierAccessViolationResult,
    InvalidTokenError,
    TierAccessViolationError,
    TIER_ACCESS_VIOLATION,
    evaluate_tier_access,
    admission_tier_gate,
)
from src.protocols.runtime.compliance.invariant.feature_registry import (
    FeatureRegistry,
    FeatureRegistryEntry,
    get_default_registry,
)


class TestSubscriptionLevelEnum:
    """Tests for SubscriptionLevel enum and tier ranking."""

    def test_tier_ranking_free_lowest(self):
        """FREE has rank 0 (lowest)."""
        assert SubscriptionLevel.FREE.tier_rank() == 0

    def test_tier_ranking_starter_rank_1(self):
        """STARTER has rank 1."""
        assert SubscriptionLevel.STARTER.tier_rank() == 1

    def test_tier_ranking_professional_rank_2(self):
        """PROFESSIONAL has rank 2."""
        assert SubscriptionLevel.PROFESSIONAL.tier_rank() == 2

    def test_tier_ranking_enterprise_highest(self):
        """ENTERPRISE has rank 3 (highest)."""
        assert SubscriptionLevel.ENTERPRISE.tier_rank() == 3

    def test_tier_comparison_ge(self):
        """Tier >= comparison works correctly."""
        assert SubscriptionLevel.PROFESSIONAL >= SubscriptionLevel.STARTER
        assert SubscriptionLevel.ENTERPRISE >= SubscriptionLevel.FREE
        assert SubscriptionLevel.FREE >= SubscriptionLevel.FREE  # equal

    def test_tier_comparison_gt(self):
        """Tier > comparison works correctly."""
        assert SubscriptionLevel.PROFESSIONAL > SubscriptionLevel.FREE
        assert not SubscriptionLevel.FREE > SubscriptionLevel.FREE

    def test_tier_comparison_le(self):
        """Tier <= comparison works correctly."""
        assert SubscriptionLevel.FREE <= SubscriptionLevel.PROFESSIONAL
        assert SubscriptionLevel.ENTERPRISE <= SubscriptionLevel.ENTERPRISE  # equal

    def test_tier_comparison_lt(self):
        """Tier < comparison works correctly."""
        assert SubscriptionLevel.FREE < SubscriptionLevel.ENTERPRISE
        assert not SubscriptionLevel.ENTERPRISE < SubscriptionLevel.ENTERPRISE


class TestFeatureFlagEnum:
    """Tests for FeatureFlag enum values."""

    def test_all_feature_flags_exist(self):
        """All FeatureFlag values from the architect design exist."""
        assert FeatureFlag.ADVANCED_ANALYTICS.value == "advanced_analytics"
        assert FeatureFlag.CUSTOM_BRANDING.value == "custom_branding"
        assert FeatureFlag.API_ACCESS.value == "api_access"
        assert FeatureFlag.PRIORITY_SUPPORT.value == "priority_support"
        assert FeatureFlag.UNLIMITED_PROJECTS.value == "unlimited_projects"
        assert FeatureFlag.TEAM_MANAGEMENT.value == "team_management"
        assert FeatureFlag.AUDIT_EXPORT.value == "audit_export"
        assert FeatureFlag.LGPD_TOOLKIT.value == "lgpd_toolkit"
        assert FeatureFlag.EU_AI_ACT_COMPLIANCE.value == "eu_ai_act_compliance"
        assert FeatureFlag.MULTI_TENANT_ISOLATION.value == "multi_tenant_isolation"


class TestGovernanceScope:
    """Tests for GovernanceScope and DEFAULT_GOVERNANCE_SCOPE."""

    def test_default_governance_scope_values(self):
        """DEFAULT_GOVERNANCE_SCOPE has correct default values."""
        assert DEFAULT_GOVERNANCE_SCOPE.max_agents == 1
        assert DEFAULT_GOVERNANCE_SCOPE.max_rules == 10
        assert DEFAULT_GOVERNANCE_SCOPE.max_violations_per_month == 100
        assert DEFAULT_GOVERNANCE_SCOPE.allowed_regions == ("US",)
        assert DEFAULT_GOVERNANCE_SCOPE.data_retention_days == 30
        assert DEFAULT_GOVERNANCE_SCOPE.export_formats == ("json",)

    def test_is_within_limits_all_within(self):
        """is_within_limits returns True when all params are within limits."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(
            max_agents=1,
            max_rules=10,
            allowed_regions=("US",),
        )
        assert within is True
        assert limit == ""

    def test_is_within_limits_max_agents_exceeded(self):
        """is_within_limits returns False when max_agents exceeded."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(max_agents=100)
        assert within is False
        assert limit == "max_agents"

    def test_is_within_limits_max_rules_exceeded(self):
        """is_within_limits returns False when max_rules exceeded."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(max_rules=999)
        assert within is False
        assert limit == "max_rules"

    def test_is_within_limits_region_not_allowed(self):
        """is_within_limits returns False when region not in allowed_regions."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(allowed_regions=("EU",))
        assert within is False
        assert limit == "allowed_regions"

    def test_is_within_limits_data_retention_exceeded(self):
        """is_within_limits returns False when data_retention_days exceeded."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(data_retention_days=999)
        assert within is False
        assert limit == "data_retention_days"

    def test_is_within_limits_export_format_not_allowed(self):
        """is_within_limits returns False when export format not allowed."""
        scope = DEFAULT_GOVERNANCE_SCOPE
        within, limit = scope.is_within_limits(export_formats=("xml",))
        assert within is False
        assert limit == "export_formats"


class TestClaimsToken:
    """Tests for ClaimsToken construction and methods."""

    def test_construction_minimal(self):
        """ClaimsToken constructs with minimal required fields."""
        token = ClaimsToken(subscriber_id="sub-123")
        assert token.subscriber_id == "sub-123"
        assert token.subscription_level == SubscriptionLevel.FREE
        assert token.feature_flags == tuple()
        assert token.issuer == ""

    def test_construction_full(self):
        """ClaimsToken constructs with all fields."""
        token = ClaimsToken(
            subscriber_id="sub-456",
            subscription_level=SubscriptionLevel.PROFESSIONAL,
            feature_flags=(FeatureFlag.API_ACCESS, FeatureFlag.ADVANCED_ANALYTICS),
            governance_scope=GovernanceScope(max_agents=5, max_rules=100),
            issued_at="2026-04-01T00:00:00Z",
            expires_at="2026-05-01T00:00:00Z",
            issuer="idp.example.com",
        )
        assert token.subscription_level == SubscriptionLevel.PROFESSIONAL
        assert len(token.feature_flags) == 2
        assert token.governance_scope.max_agents == 5
        assert token.expires_at == "2026-05-01T00:00:00Z"

    def test_feature_flags_always_tuple(self):
        """feature_flags is always converted to tuple."""
        token = ClaimsToken(
            subscriber_id="sub-list",
            feature_flags=[FeatureFlag.API_ACCESS, FeatureFlag.CUSTOM_BRANDING],
        )
        assert isinstance(token.feature_flags, tuple)
        assert token.feature_flags == (FeatureFlag.API_ACCESS, FeatureFlag.CUSTOM_BRANDING)

    def test_has_feature_flag_true(self):
        """has_feature_flag returns True when flag is present."""
        token = ClaimsToken(
            subscriber_id="sub-flag",
            feature_flags=(FeatureFlag.API_ACCESS,),
        )
        assert token.has_feature_flag(FeatureFlag.API_ACCESS) is True

    def test_has_feature_flag_false(self):
        """has_feature_flag returns False when flag is absent."""
        token = ClaimsToken(
            subscriber_id="sub-no-flag",
            feature_flags=(FeatureFlag.API_ACCESS,),
        )
        assert token.has_feature_flag(FeatureFlag.AUDIT_EXPORT) is False

    def test_is_expired_no_expiry(self):
        """is_expired returns False when expires_at is None (no expiry)."""
        token = ClaimsToken(subscriber_id="sub-no-expiry", expires_at=None)
        assert token.is_expired() is False

    def test_is_expired_future_expiry(self):
        """is_expired returns False when expiry is in the future."""
        future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        token = ClaimsToken(subscriber_id="sub-future", expires_at=future)
        assert token.is_expired() is False

    def test_is_expired_past_expiry(self):
        """is_expired returns True when expiry is in the past."""
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        token = ClaimsToken(subscriber_id="sub-past", expires_at=past)
        assert token.is_expired() is True

    def test_is_expired_with_now_fn(self):
        """is_expired uses injected now_fn for deterministic testing."""
        past = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
        future = datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)

        token = ClaimsToken(
            subscriber_id="sub-test-now",
            expires_at=past.isoformat(),  # Expires: March 1 noon UTC
        )
        # Token expired at March 1 noon UTC. Checking at a future date (May) -> expired.
        assert token.is_expired(now_fn=lambda: future) is True
        # Checking at the exact expiry instant -> NOT expired (expires AT this moment; strict >)
        assert token.is_expired(now_fn=lambda: past) is False
        # Checking at a date after expiry -> expired
        after_exp = datetime(2026, 3, 1, 12, 0, 1, tzinfo=timezone.utc)  # 1 second later
        assert token.is_expired(now_fn=lambda: after_exp) is True


class TestEvaluateTierAccess:
    """Tests for evaluate_tier_access()."""

    def _make_registry(self) -> dict[str, FeatureRegistryEntry]:
        """Create a test feature registry."""
        return {
            "advanced_analytics": FeatureRegistryEntry(
                feature_id="advanced_analytics",
                required_level=SubscriptionLevel.PROFESSIONAL,
                required_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
            ),
            "audit_export": FeatureRegistryEntry(
                feature_id="audit_export",
                required_level=SubscriptionLevel.ENTERPRISE,
                required_flags=(FeatureFlag.AUDIT_EXPORT,),
            ),
            "basic_feature": FeatureRegistryEntry(
                feature_id="basic_feature",
                required_level=SubscriptionLevel.FREE,
                required_flags=(),
            ),
        }

    def test_access_allowed_sufficient_tier_and_flags(self):
        """Token with sufficient tier and flags -> allowed=True."""
        token = ClaimsToken(
            subscriber_id="sub-pro",
            subscription_level=SubscriptionLevel.PROFESSIONAL,
            feature_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
        )
        registry = self._make_registry()

        result = evaluate_tier_access(
            token, "advanced_analytics", registry,
            now_fn=lambda: datetime.now(timezone.utc),
        )

        assert result.allowed is True
        assert result.failure_type is None

    def test_access_denied_insufficient_subscription_level(self):
        """Token with insufficient tier -> TIER_ACCESS_VIOLATION."""
        token = ClaimsToken(
            subscriber_id="sub-free",
            subscription_level=SubscriptionLevel.FREE,
        )
        registry = self._make_registry()

        result = evaluate_tier_access(
            token, "advanced_analytics", registry,
            now_fn=lambda: datetime.now(timezone.utc),
        )

        assert result.allowed is False
        assert result.failure_type == TIER_ACCESS_VIOLATION
        assert result.required_level == SubscriptionLevel.PROFESSIONAL
        assert result.subscriber_level == SubscriptionLevel.FREE

    def test_access_denied_missing_required_feature_flag(self):
        """Token missing required feature flag -> TIER_ACCESS_VIOLATION."""
        token = ClaimsToken(
            subscriber_id="sub-pro-no-flag",
            subscription_level=SubscriptionLevel.PROFESSIONAL,
            # ADVANCED_ANALYTICS flag NOT present
        )
        registry = self._make_registry()

        result = evaluate_tier_access(
            token, "advanced_analytics", registry,
            now_fn=lambda: datetime.now(timezone.utc),
        )

        assert result.allowed is False
        assert result.failure_type == TIER_ACCESS_VIOLATION
        assert FeatureFlag.ADVANCED_ANALYTICS in result.missing_flags

    def test_access_denied_unknown_feature(self):
        """Unknown feature -> TIER_ACCESS_VIOLATION (fail-closed)."""
        token = ClaimsToken(
            subscriber_id="sub-unk",
            subscription_level=SubscriptionLevel.ENTERPRISE,
        )
        registry = self._make_registry()

        result = evaluate_tier_access(
            token, "unknown_feature", registry,
            now_fn=lambda: datetime.now(timezone.utc),
        )

        assert result.allowed is False
        assert result.failure_type == TIER_ACCESS_VIOLATION

    def test_tier_access_result_to_violation_result(self):
        """TierAccessResult.to_violation_result() produces correct payload."""
        token = ClaimsToken(
            subscriber_id="sub-vio",
            subscription_level=SubscriptionLevel.FREE,
        )
        registry = self._make_registry()

        result = evaluate_tier_access(
            token, "advanced_analytics", registry,
            now_fn=lambda: datetime.now(timezone.utc),
        )

        violation = result.to_violation_result()

        assert violation.failure_type == TIER_ACCESS_VIOLATION
        assert violation.subscriber_id == "sub-vio"
        assert violation.feature_id == "advanced_analytics"
        assert violation.required_level == SubscriptionLevel.PROFESSIONAL
        assert violation.subscriber_level == SubscriptionLevel.FREE


class TestAdmissionTierGate:
    """Tests for admission_tier_gate()."""

    def _make_registry(self) -> dict[str, FeatureRegistryEntry]:
        """Create a test feature registry."""
        return {
            "advanced_analytics": FeatureRegistryEntry(
                feature_id="advanced_analytics",
                required_level=SubscriptionLevel.PROFESSIONAL,
                required_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
            ),
        }

    def test_admission_tier_gate_passes_for_sufficient_tier(self):
        """admission_tier_gate() passes silently when tier is sufficient."""
        token = ClaimsToken(
            subscriber_id="sub-admit-pro",
            subscription_level=SubscriptionLevel.PROFESSIONAL,
            feature_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
        )
        registry = self._make_registry()

        # Should not raise
        admission_tier_gate(
            token=token,
            feature_id="advanced_analytics",
            feature_registry=registry,
        )

    def test_admission_tier_gate_raises_on_insufficient_tier(self):
        """admission_tier_gate() raises TierAccessViolationError on insufficient tier."""
        token = ClaimsToken(
            subscriber_id="sub-admit-free",
            subscription_level=SubscriptionLevel.FREE,
        )
        registry = self._make_registry()

        with pytest.raises(TierAccessViolationError) as exc_info:
            admission_tier_gate(
                token=token,
                feature_id="advanced_analytics",
                feature_registry=registry,
            )

        assert exc_info.value.subscriber_id == "sub-admit-free"
        assert exc_info.value.feature_id == "advanced_analytics"
        assert exc_info.value.required_level == SubscriptionLevel.PROFESSIONAL
        assert exc_info.value.subscriber_level == SubscriptionLevel.FREE

    def test_admission_tier_gate_raises_on_missing_feature_flag(self):
        """admission_tier_gate() raises TierAccessViolationError on missing flag."""
        token = ClaimsToken(
            subscriber_id="sub-admit-pro-no-flag",
            subscription_level=SubscriptionLevel.PROFESSIONAL,
            # ADVANCED_ANALYTICS flag NOT present
        )
        registry = self._make_registry()

        with pytest.raises(TierAccessViolationError) as exc_info:
            admission_tier_gate(
                token=token,
                feature_id="advanced_analytics",
                feature_registry=registry,
            )

        assert FeatureFlag.ADVANCED_ANALYTICS in exc_info.value.missing_flags


class TestInvalidTokenError:
    """Tests for InvalidTokenError."""

    def test_construction(self):
        """InvalidTokenError carries all required attributes."""
        error = InvalidTokenError(
            "token validation failed",
            reason="expired",
            token_id="eyJhbGc...",
            stage="expiry_check",
            detail="token expired at 2026-04-01",
        )
        assert error.reason == "expired"
        assert error.token_id == "eyJhbGc..."
        assert error.stage == "expiry_check"
        assert error.detail == "token expired at 2026-04-01"

    def test_token_id_truncated_to_16_chars(self):
        """token_id is truncated to first 16 characters."""
        error = InvalidTokenError(
            "test",
            reason="invalid",
            token_id="this_is_a_very_long_token_id_string",
        )
        assert len(error.token_id) == 16

    def test_token_id_empty_string(self):
        """Empty token_id handled gracefully."""
        error = InvalidTokenError(
            "test",
            reason="invalid",
            token_id="",
        )
        assert error.token_id == ""


class TestTierAccessViolationError:
    """Tests for TierAccessViolationError exception."""

    def test_construction(self):
        """TierAccessViolationError carries all required attributes."""
        error = TierAccessViolationError(
            "TIER_ACCESS_VIOLATION",
            subscriber_id="sub-tier",
            feature_id="advanced_analytics",
            required_level=SubscriptionLevel.PROFESSIONAL,
            subscriber_level=SubscriptionLevel.FREE,
            missing_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
            governance_violation=False,
            scope_limit_violated="",
            temporal_context="2026-04-17T00:00:00Z",
            trace_id="trace-tier",
            turn_number=1,
            sequence=5,
        )
        assert error.subscriber_id == "sub-tier"
        assert error.feature_id == "advanced_analytics"
        assert error.required_level == SubscriptionLevel.PROFESSIONAL
        assert error.subscriber_level == SubscriptionLevel.FREE
        assert FeatureFlag.ADVANCED_ANALYTICS in error.missing_flags


class TestFeatureRegistry:
    """Tests for FeatureRegistry and FeatureRegistryEntry."""

    def test_register_and_get(self):
        """FeatureRegistry.register() and get() work correctly."""
        registry = FeatureRegistry()
        entry = FeatureRegistryEntry(
            feature_id="test_feature",
            required_level=SubscriptionLevel.STARTER,
        )
        registry.register(entry)

        retrieved = registry.get("test_feature")
        assert retrieved is not None
        assert retrieved.required_level == SubscriptionLevel.STARTER

    def test_get_unknown_feature_returns_none(self):
        """FeatureRegistry.get() returns None for unknown feature."""
        registry = FeatureRegistry()
        assert registry.get("unknown") is None

    def test_get_required_level_unknown_feature(self):
        """get_required_level() returns ENTERPRISE for unknown feature (fail-closed)."""
        registry = FeatureRegistry()
        assert registry.get_required_level("unknown") == SubscriptionLevel.ENTERPRISE

    def test_is_registered(self):
        """is_registered() returns True for registered features."""
        registry = FeatureRegistry()
        registry.register(FeatureRegistryEntry(
            feature_id="reg_feature",
            required_level=SubscriptionLevel.FREE,
        ))
        assert registry.is_registered("reg_feature") is True
        assert registry.is_registered("not_registered") is False

    def test_all_features(self):
        """all_features() returns list of all registered feature IDs."""
        registry = FeatureRegistry()
        registry.register(FeatureRegistryEntry(feature_id="f1", required_level=SubscriptionLevel.FREE))
        registry.register(FeatureRegistryEntry(feature_id="f2", required_level=SubscriptionLevel.FREE))

        features = registry.all_features()
        assert "f1" in features
        assert "f2" in features

    def test_as_dict(self):
        """as_dict() returns the registry as a plain dict."""
        registry = FeatureRegistry()
        entry = FeatureRegistryEntry(feature_id="dict_feature", required_level=SubscriptionLevel.ENTERPRISE)
        registry.register(entry)

        d = registry.as_dict()
        assert "dict_feature" in d
        assert d["dict_feature"].required_level == SubscriptionLevel.ENTERPRISE


class TestDefaultRegistry:
    """Tests for the default feature registry."""

    def test_default_registry_has_entries(self):
        """Default registry has pre-registered feature entries."""
        registry = get_default_registry()
        assert registry.is_registered("advanced_analytics")
        assert registry.is_registered("audit_export")
        assert registry.is_registered("custom_branding")
        assert registry.is_registered("api_access")

    def test_advanced_analytics_requires_professional(self):
        """advanced_analytics requires PROFESSIONAL tier."""
        registry = get_default_registry()
        level = registry.get_required_level("advanced_analytics")
        assert level == SubscriptionLevel.PROFESSIONAL

    def test_audit_export_requires_enterprise(self):
        """audit_export requires ENTERPRISE tier."""
        registry = get_default_registry()
        level = registry.get_required_level("audit_export")
        assert level == SubscriptionLevel.ENTERPRISE


class TestReplayDeterminism:
    """Replay determinism: same inputs -> same outputs across N>=5 runs."""

    def test_evaluate_tier_access_deterministic(self):
        """evaluate_tier_access() is deterministic across 5 runs."""
        registry = {
            "test_feature": FeatureRegistryEntry(
                feature_id="test_feature",
                required_level=SubscriptionLevel.PROFESSIONAL,
                required_flags=(),
            ),
        }
        token = ClaimsToken(
            subscriber_id="sub-det",
            subscription_level=SubscriptionLevel.FREE,
        )
        fixed_now = datetime(2026, 4, 1, 12, 0, 0, tzinfo=timezone.utc)

        results = []
        for _ in range(5):
            result = evaluate_tier_access(
                token, "test_feature", registry, now_fn=lambda: fixed_now
            )
            results.append((result.allowed, result.required_level, result.subscriber_level))

        # All 5 runs produce identical results
        assert len(set(results)) == 1
        assert results[0] == (False, SubscriptionLevel.PROFESSIONAL, SubscriptionLevel.FREE)

    def test_admission_tier_gate_deterministic(self):
        """admission_tier_gate() is deterministic across 5 runs."""
        registry = {
            "det_feature": FeatureRegistryEntry(
                feature_id="det_feature",
                required_level=SubscriptionLevel.ENTERPRISE,
                required_flags=(),
            ),
        }
        token = ClaimsToken(
            subscriber_id="sub-gate-det",
            subscription_level=SubscriptionLevel.FREE,
        )
        fixed_now = datetime(2026, 4, 1, 12, 0, 0, tzinfo=timezone.utc)

        outcomes = []
        for _ in range(5):
            try:
                admission_tier_gate(
                    token=token,
                    feature_id="det_feature",
                    feature_registry=registry,
                    now_fn=lambda: fixed_now,
                    trace_id_fn=lambda: "trace-fixed",
                )
                outcomes.append("allowed")
            except TierAccessViolationError:
                outcomes.append("denied")

        # All 5 runs produce the same outcome
        assert len(set(outcomes)) == 1
        assert outcomes[0] == "denied"
