"""
WQ-UNI-217 — Tier Enforcement Tests
====================================
Test suite for claims token contract, tier enforcement gate, and feature registry.

Test acceptance shape per WQ-UNI-217 architect design note §10:
  1. Token with sufficient tier for feature → admission_tier_gate passes silently.
  2. Token with insufficient subscription_level → TIER_ACCESS_VIOLATION raised,
     tier_access_denied event emitted.
  3. Token missing required feature_flag → TIER_ACCESS_VIOLATION raised,
     tier_feature_flag_missing event emitted.
  4. Token governance_scope exceeded → TIER_ACCESS_VIOLATION raised,
     tier_governance_scope_exceeded event emitted.
  5. Replay determinism: admission_tier_gate with same inputs produces same output
     across N>=5 runs (with injected now_fn and decision_id_fn seams).
"""

from __future__ import annotations

import json
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock

import pytest

from src.protocols.runtime.compliance.invariant.feature_registry import (
    FeatureRegistry,
    FeatureRegistryEntry,
    get_default_registry,
)
from src.protocols.runtime.compliance.invariant.tier_enforcement import (
    ClaimsToken,
    evaluate_tier_access,
    admission_tier_gate,
    FeatureFlag,
    GovernanceScope,
    InvalidTokenError,
    SubscriptionLevel,
    TierAccessResult,
    TierAccessViolationError,
    TIER_ACCESS_VIOLATION,
    DEFAULT_GOVERNANCE_SCOPE,
)


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def free_token() -> ClaimsToken:
    """Token with FREE subscription level."""
    return ClaimsToken(
        subscriber_id="sub-001",
        subscription_level=SubscriptionLevel.FREE,
        feature_flags=tuple(),
        governance_scope=DEFAULT_GOVERNANCE_SCOPE,
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )


@pytest.fixture
def starter_token() -> ClaimsToken:
    """Token with STARTER subscription level."""
    return ClaimsToken(
        subscriber_id="sub-002",
        subscription_level=SubscriptionLevel.STARTER,
        feature_flags=(FeatureFlag.API_ACCESS,),
        governance_scope=GovernanceScope(
            max_agents=2,
            max_rules=50,
            max_violations_per_month=500,
            allowed_regions=("US", "EU"),
            data_retention_days=60,
            export_formats=("json", "csv"),
        ),
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )


@pytest.fixture
def professional_token() -> ClaimsToken:
    """Token with PROFESSIONAL subscription level."""
    return ClaimsToken(
        subscriber_id="sub-003",
        subscription_level=SubscriptionLevel.PROFESSIONAL,
        feature_flags=(FeatureFlag.ADVANCED_ANALYTICS, FeatureFlag.API_ACCESS),
        governance_scope=GovernanceScope(
            max_agents=5,
            max_rules=200,
            max_violations_per_month=2000,
            allowed_regions=("US", "EU", "APAC"),
            data_retention_days=180,
            export_formats=("json", "csv", "xlsx"),
        ),
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )


@pytest.fixture
def enterprise_token() -> ClaimsToken:
    """Token with ENTERPRISE subscription level."""
    return ClaimsToken(
        subscriber_id="sub-004",
        subscription_level=SubscriptionLevel.ENTERPRISE,
        feature_flags=(
            FeatureFlag.ADVANCED_ANALYTICS,
            FeatureFlag.AUDIT_EXPORT,
            FeatureFlag.API_ACCESS,
            FeatureFlag.UNLIMITED_PROJECTS,
        ),
        governance_scope=GovernanceScope(
            max_agents=50,
            max_rules=10000,
            max_violations_per_month=100000,
            allowed_regions=("US", "EU", "APAC", "LATAM"),
            data_retention_days=365,
            export_formats=("json", "csv", "xlsx", "pdf"),
        ),
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )


@pytest.fixture
def feature_registry() -> dict[str, FeatureRegistryEntry]:
    """Default feature registry as dict."""
    return get_default_registry().as_dict()


@pytest.fixture
def mock_event_log():
    """Mock ImmutableEventLog that records emitted events."""
    events = []

    class MockEventLog:
        def append_event(self, **kwargs):
            events.append(kwargs.copy())

        def get_events(self):
            return events

    return MockEventLog(), events


@pytest.fixture
def condition_context():
    """Mock ConditionContext with trace context."""
    @dataclass(frozen=True)
    class MockConditionContext:
        trace_id: str = "trace-001"
        turn_number: int = 1
        sequence: int = 1
        region: str = "US"
        jurisdiction: str = "US"

    return MockConditionContext()


# ---------------------------------------------------------------------------
# Test 1: Token with sufficient tier → passes silently
# ---------------------------------------------------------------------------

def test_tier_access_sufficient_professional_for_analytics(
    professional_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """PROFESSIONAL token with ADVANCED_ANALYTICS flag can access advanced_analytics feature."""
    result = evaluate_tier_access(
        token=professional_token,
        feature_id="advanced_analytics",
        feature_registry=feature_registry,
    )
    assert result.allowed is True
    assert result.failure_type is None


def test_tier_access_sufficient_starter_for_api(
    starter_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """STARTER token with API_ACCESS flag can access api_access feature."""
    result = evaluate_tier_access(
        token=starter_token,
        feature_id="api_access",
        feature_registry=feature_registry,
    )
    assert result.allowed is True


def test_tier_access_sufficient_enterprise_for_audit_export(
    enterprise_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """ENTERPRISE token can access audit_export feature."""
    result = evaluate_tier_access(
        token=enterprise_token,
        feature_id="audit_export",
        feature_registry=feature_registry,
    )
    assert result.allowed is True


# ---------------------------------------------------------------------------
# Test 2: Token with insufficient subscription_level → TIER_ACCESS_VIOLATION
# ---------------------------------------------------------------------------

def test_tier_access_insufficient_level_free_to_analytics(
    free_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """FREE token cannot access advanced_analytics (requires PROFESSIONAL)."""
    result = evaluate_tier_access(
        token=free_token,
        feature_id="advanced_analytics",
        feature_registry=feature_registry,
    )
    assert result.allowed is False
    assert result.failure_type == TIER_ACCESS_VIOLATION
    assert result.required_level == SubscriptionLevel.PROFESSIONAL
    assert result.subscriber_level == SubscriptionLevel.FREE


def test_tier_access_insufficient_level_starter_to_audit_export(
    starter_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """STARTER token cannot access audit_export (requires ENTERPRISE)."""
    result = evaluate_tier_access(
        token=starter_token,
        feature_id="audit_export",
        feature_registry=feature_registry,
    )
    assert result.allowed is False
    assert result.failure_type == TIER_ACCESS_VIOLATION
    assert result.required_level == SubscriptionLevel.ENTERPRISE


def test_admission_tier_gate_insufficient_level_raises(
    free_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
    mock_event_log,
    condition_context,
):
    """admission_tier_gate raises TierAccessViolationError for insufficient tier."""
    event_log, events = mock_event_log

    with pytest.raises(TierAccessViolationError) as exc_info:
        admission_tier_gate(
            token=free_token,
            feature_id="advanced_analytics",
            feature_registry=feature_registry,
            event_log=event_log,
            condition_context=condition_context,
            now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
        )

    assert exc_info.value.subscriber_id == free_token.subscriber_id
    assert exc_info.value.feature_id == "advanced_analytics"
    assert exc_info.value.required_level == SubscriptionLevel.PROFESSIONAL
    assert exc_info.value.subscriber_level == SubscriptionLevel.FREE

    # Verify tier_access_denied event was emitted
    assert len(events) == 1
    assert events[0]["event_type"] == "tier_access_denied"


# ---------------------------------------------------------------------------
# Test 3: Token missing required feature_flag → TIER_ACCESS_VIOLATION
# ---------------------------------------------------------------------------

def test_tier_access_missing_feature_flag_professional_without_analytics_flag(
    professional_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """PROFESSIONAL token without ADVANCED_ANALYTICS flag cannot access advanced_analytics."""
    # Remove the flag from the token
    token_without_flag = ClaimsToken(
        subscriber_id=professional_token.subscriber_id,
        subscription_level=professional_token.subscription_level,
        feature_flags=tuple(),  # No ADVANCED_ANALYTICS flag
        governance_scope=professional_token.governance_scope,
        issued_at=professional_token.issued_at,
        issuer=professional_token.issuer,
    )

    result = evaluate_tier_access(
        token=token_without_flag,
        feature_id="advanced_analytics",
        feature_registry=feature_registry,
    )
    assert result.allowed is False
    assert result.failure_type == TIER_ACCESS_VIOLATION
    assert FeatureFlag.ADVANCED_ANALYTICS in result.missing_flags


def test_admission_tier_gate_missing_flag_raises(
    professional_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
    mock_event_log,
    condition_context,
):
    """admission_tier_gate raises TierAccessViolationError for missing feature flag."""
    event_log, events = mock_event_log

    # Create a PROFESSIONAL token WITHOUT the ADVANCED_ANALYTICS flag
    token_without_flag = ClaimsToken(
        subscriber_id=professional_token.subscriber_id,
        subscription_level=professional_token.subscription_level,
        feature_flags=tuple(),  # No ADVANCED_ANALYTICS flag
        governance_scope=professional_token.governance_scope,
        issued_at=professional_token.issued_at,
        issuer=professional_token.issuer,
    )

    with pytest.raises(TierAccessViolationError) as exc_info:
        admission_tier_gate(
            token=token_without_flag,
            feature_id="advanced_analytics",  # Requires ADVANCED_ANALYTICS flag
            feature_registry=feature_registry,
            event_log=event_log,
            condition_context=condition_context,
            now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
        )

    assert exc_info.value.feature_id == "advanced_analytics"
    assert FeatureFlag.ADVANCED_ANALYTICS in exc_info.value.missing_flags

    # Verify tier_feature_flag_missing event was emitted
    assert len(events) == 1
    assert events[0]["event_type"] == "tier_feature_flag_missing"


# ---------------------------------------------------------------------------
# Test 4: Token governance_scope exceeded → TIER_ACCESS_VIOLATION
# ---------------------------------------------------------------------------

def test_governance_scope_within_limits(
    enterprise_token: ClaimsToken,
):
    """Token within governance scope limits passes scope check."""
    within_limits, violated = enterprise_token.governance_scope.is_within_limits(
        max_agents=50,
        max_rules=10000,
    )
    assert within_limits is True
    assert violated == ""


def test_governance_scope_exceeded_agents(
    enterprise_token: ClaimsToken,
):
    """Request exceeding max_agents triggers scope violation."""
    within_limits, violated = enterprise_token.governance_scope.is_within_limits(
        max_agents=100,  # Exceeds enterprise_token's 50
    )
    assert within_limits is False
    assert violated == "max_agents"


def test_governance_scope_exceeded_rules(
    enterprise_token: ClaimsToken,
):
    """Request exceeding max_rules triggers scope violation."""
    within_limits, violated = enterprise_token.governance_scope.is_within_limits(
        max_rules=20000,  # Exceeds enterprise_token's 10000
    )
    assert within_limits is False
    assert violated == "max_rules"


def test_governance_scope_exceeded_regions(
    enterprise_token: ClaimsToken,
):
    """Request for disallowed region triggers scope violation."""
    within_limits, violated = enterprise_token.governance_scope.is_within_limits(
        allowed_regions=("US", "EU", "INVALID"),
    )
    assert within_limits is False
    assert violated == "allowed_regions"


# ---------------------------------------------------------------------------
# Test 5: Invalid JWT → InvalidTokenError (not tier enforcement)
# ---------------------------------------------------------------------------

def test_invalid_token_error_fields():
    """InvalidTokenError carries correct diagnostic fields."""
    error = InvalidTokenError(
        message="Token validation failed",
        reason="expired",
        token_id="abc123def456",
        stage="expiry_check",
        detail="Token expired at 2026-04-01T00:00:00Z",
    )
    assert error.reason == "expired"
    # token_id is truncated to max 16 chars; "abc123def456" is only 12 chars, so unchanged
    assert error.token_id == "abc123def456"
    assert error.stage == "expiry_check"
    assert error.detail == "Token expired at 2026-04-01T00:00:00Z"


# ---------------------------------------------------------------------------
# Test 6: Expired token → InvalidTokenError (handled by external validation)
# ---------------------------------------------------------------------------

def test_token_is_expired_with_expiry(
    free_token: ClaimsToken,
):
    """Token with expired expires_at is considered expired."""
    expired_token = ClaimsToken(
        subscriber_id=free_token.subscriber_id,
        subscription_level=free_token.subscription_level,
        feature_flags=free_token.feature_flags,
        governance_scope=free_token.governance_scope,
        issued_at="2026-04-01T00:00:00Z",
        expires_at="2026-04-02T00:00:00Z",  # Expired
        issuer=free_token.issuer,
    )

    is_expired = expired_token.is_expired(
        now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert is_expired is True


def test_token_not_expired_without_expiry(
    free_token: ClaimsToken,
):
    """Token with no expires_at (None) is never expired."""
    assert free_token.expires_at is None
    is_expired = free_token.is_expired(
        now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert is_expired is False


# ---------------------------------------------------------------------------
# Test 7: Tier token issued event emitted on success
# ---------------------------------------------------------------------------

def test_admission_tier_gate_success_emits_token_issued(
    enterprise_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
    mock_event_log,
    condition_context,
):
    """admission_tier_gate emits tier_token_issued on successful validation."""
    event_log, events = mock_event_log

    admission_tier_gate(
        token=enterprise_token,
        feature_id="audit_export",
        feature_registry=feature_registry,
        event_log=event_log,
        condition_context=condition_context,
        now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
    )

    # Verify tier_token_issued event was emitted
    assert len(events) == 1
    assert events[0]["event_type"] == "tier_token_issued"
    assert events[0]["payload"]["subscriber_id"] == enterprise_token.subscriber_id
    assert events[0]["payload"]["subscription_level"] == "enterprise"


# ---------------------------------------------------------------------------
# Test 8: Replay determinism with injected seams
# ---------------------------------------------------------------------------

def test_replay_determinism_free_token_to_analytics(
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """Same inputs produce same TierAccessResult across multiple runs."""
    from datetime import datetime as dt
    from datetime import timezone as tz

    fixed_time = lambda: dt(2026, 4, 17, 12, 0, 0, tzinfo=tz.utc)
    token = ClaimsToken(
        subscriber_id="det-001",
        subscription_level=SubscriptionLevel.FREE,
        feature_flags=tuple(),
        governance_scope=DEFAULT_GOVERNANCE_SCOPE,
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )

    results = []
    for _ in range(5):
        result = evaluate_tier_access(
            token=token,
            feature_id="advanced_analytics",
            feature_registry=feature_registry,
            now_fn=fixed_time,
        )
        results.append(result)

    # All runs should produce identical results
    for r in results:
        assert r.allowed is False
        assert r.failure_type == TIER_ACCESS_VIOLATION
        assert r.required_level == SubscriptionLevel.PROFESSIONAL
        assert r.subscriber_level == SubscriptionLevel.FREE
        assert r.temporal_context == "2026-04-17T12:00:00+00:00"


def test_replay_determinism_professional_token_to_analytics(
    feature_registry: dict[str, FeatureRegistryEntry],
):
    """Same inputs produce same TierAccessResult for permitted access."""
    from datetime import datetime as dt
    from datetime import timezone as tz

    fixed_time = lambda: dt(2026, 4, 17, 12, 0, 0, tzinfo=tz.utc)
    token = ClaimsToken(
        subscriber_id="det-002",
        subscription_level=SubscriptionLevel.PROFESSIONAL,
        feature_flags=(FeatureFlag.ADVANCED_ANALYTICS,),
        governance_scope=DEFAULT_GOVERNANCE_SCOPE,
        issued_at="2026-04-01T00:00:00Z",
        issuer="test-issuer",
    )

    results = []
    for _ in range(5):
        result = evaluate_tier_access(
            token=token,
            feature_id="advanced_analytics",
            feature_registry=feature_registry,
            now_fn=fixed_time,
        )
        results.append(result)

    # All runs should produce identical allowed results
    for r in results:
        assert r.allowed is True
        assert r.failure_type is None


# ---------------------------------------------------------------------------
# SubscriptionLevel comparison tests
# ---------------------------------------------------------------------------

def test_subscription_level_ordering():
    """SubscriptionLevel enum values are ordered correctly."""
    assert SubscriptionLevel.FREE < SubscriptionLevel.STARTER
    assert SubscriptionLevel.STARTER < SubscriptionLevel.PROFESSIONAL
    assert SubscriptionLevel.PROFESSIONAL < SubscriptionLevel.ENTERPRISE
    assert SubscriptionLevel.FREE <= SubscriptionLevel.STARTER
    assert SubscriptionLevel.ENTERPRISE > SubscriptionLevel.FREE
    assert SubscriptionLevel.ENTERPRISE >= SubscriptionLevel.ENTERPRISE


def test_subscription_level_rank():
    """SubscriptionLevel tier_rank returns correct ordering."""
    assert SubscriptionLevel.FREE.tier_rank() == 0
    assert SubscriptionLevel.STARTER.tier_rank() == 1
    assert SubscriptionLevel.PROFESSIONAL.tier_rank() == 2
    assert SubscriptionLevel.ENTERPRISE.tier_rank() == 3


# ---------------------------------------------------------------------------
# ClaimsToken tests
# ---------------------------------------------------------------------------

def test_claims_token_has_feature_flag():
    """ClaimsToken.has_feature_flag returns correct boolean."""
    token = ClaimsToken(
        subscriber_id="test-001",
        subscription_level=SubscriptionLevel.PROFESSIONAL,
        feature_flags=(FeatureFlag.API_ACCESS, FeatureFlag.ADVANCED_ANALYTICS),
    )

    assert token.has_feature_flag(FeatureFlag.API_ACCESS) is True
    assert token.has_feature_flag(FeatureFlag.ADVANCED_ANALYTICS) is True
    assert token.has_feature_flag(FeatureFlag.AUDIT_EXPORT) is False


def test_claims_token_feature_flags_as_tuple():
    """ClaimsToken converts feature_flags to tuple if not already."""
    token = ClaimsToken(
        subscriber_id="test-001",
        subscription_level=SubscriptionLevel.FREE,
        feature_flags=[FeatureFlag.API_ACCESS],  # list, not tuple
    )
    assert isinstance(token.feature_flags, tuple)
    assert token.feature_flags == (FeatureFlag.API_ACCESS,)


# ---------------------------------------------------------------------------
# GovernanceScope tests
# ---------------------------------------------------------------------------

def test_governance_scope_defaults():
    """DEFAULT_GOVERNANCE_SCOPE has expected defaults."""
    assert DEFAULT_GOVERNANCE_SCOPE.max_agents == 1
    assert DEFAULT_GOVERNANCE_SCOPE.max_rules == 10
    assert DEFAULT_GOVERNANCE_SCOPE.max_violations_per_month == 100
    assert DEFAULT_GOVERNANCE_SCOPE.data_retention_days == 30


def test_governance_scope_equality():
    """Two GovernanceScope with same values are equal (frozen dataclass)."""
    scope1 = GovernanceScope(max_agents=5, max_rules=100)
    scope2 = GovernanceScope(max_agents=5, max_rules=100)
    assert scope1 == scope2


# ---------------------------------------------------------------------------
# FeatureRegistry tests
# ---------------------------------------------------------------------------

def test_feature_registry_get_default():
    """get_default_registry returns singleton with expected features."""
    registry = get_default_registry()
    assert registry.is_registered("advanced_analytics")
    assert registry.is_registered("audit_export")
    assert registry.is_registered("api_access")
    assert registry.is_registered("lgpd_toolkit")


def test_feature_registry_unknown_feature_conservative_default():
    """Unknown feature defaults to ENTERPRISE required level (fail-closed)."""
    registry = get_default_registry()
    assert registry.get_required_level("unknown-feature") == SubscriptionLevel.ENTERPRISE
    assert registry.get_required_flags("unknown-feature") == tuple()


def test_feature_registry_custom_entry():
    """Custom FeatureRegistryEntry can be registered."""
    registry = FeatureRegistry()
    entry = FeatureRegistryEntry(
        feature_id="custom_feature",
        required_level=SubscriptionLevel.STARTER,
        required_flags=(FeatureFlag.API_ACCESS,),
        description="A custom feature",
    )
    registry.register(entry)

    assert registry.is_registered("custom_feature")
    assert registry.get("custom_feature") == entry
    assert registry.get_required_level("custom_feature") == SubscriptionLevel.STARTER
    assert FeatureFlag.API_ACCESS in registry.get_required_flags("custom_feature")


# ---------------------------------------------------------------------------
# TierAccessResult tests
# ---------------------------------------------------------------------------

def test_tier_access_result_to_violation_result():
    """TierAccessResult.to_violation_result converts correctly."""
    result = TierAccessResult(
        allowed=False,
        failure_type=TIER_ACCESS_VIOLATION,
        subscriber_id="sub-001",
        feature_id="advanced_analytics",
        required_level=SubscriptionLevel.PROFESSIONAL,
        subscriber_level=SubscriptionLevel.FREE,
        missing_flags=tuple(),
        governance_violation=False,
        scope_limit_violated="",
        temporal_context="2026-04-17T12:00:00+00:00",
    )

    violation = result.to_violation_result()
    assert violation.failure_type == TIER_ACCESS_VIOLATION
    assert violation.subscriber_id == "sub-001"
    assert violation.feature_id == "advanced_analytics"
    assert violation.required_level == SubscriptionLevel.PROFESSIONAL
    assert violation.subscriber_level == SubscriptionLevel.FREE


# ---------------------------------------------------------------------------
# FeatureFlag enum values
# ---------------------------------------------------------------------------

def test_feature_flag_values():
    """FeatureFlag enum has expected values."""
    assert FeatureFlag.ADVANCED_ANALYTICS.value == "advanced_analytics"
    assert FeatureFlag.AUDIT_EXPORT.value == "audit_export"
    assert FeatureFlag.API_ACCESS.value == "api_access"
    assert FeatureFlag.LGPD_TOOLKIT.value == "lgpd_toolkit"
    assert FeatureFlag.EU_AI_ACT_COMPLIANCE.value == "eu_ai_act_compliance"
    assert FeatureFlag.MULTI_TENANT_ISOLATION.value == "multi_tenant_isolation"


# ---------------------------------------------------------------------------
# TierAccessViolationError fields
# ---------------------------------------------------------------------------

def test_tier_access_violation_error_fields():
    """TierAccessViolationError carries all required fields."""
    error = TierAccessViolationError(
        message="TIER_ACCESS_VIOLATION: subscriber=sub-001 feature=advanced_analytics",
        subscriber_id="sub-001",
        feature_id="advanced_analytics",
        required_level=SubscriptionLevel.PROFESSIONAL,
        subscriber_level=SubscriptionLevel.FREE,
        missing_flags=tuple(),
        governance_violation=False,
        scope_limit_violated="",
        temporal_context="2026-04-17T12:00:00+00:00",
        trace_id="trace-001",
        turn_number=1,
        sequence=1,
    )

    assert error.subscriber_id == "sub-001"
    assert error.feature_id == "advanced_analytics"
    assert error.required_level == SubscriptionLevel.PROFESSIONAL
    assert error.subscriber_level == SubscriptionLevel.FREE
    assert error.missing_flags == tuple()
    assert error.governance_violation is False
    assert error.trace_id == "trace-001"
    assert error.turn_number == 1
    assert error.sequence == 1


# ---------------------------------------------------------------------------
# Null-absent claim rule tests
# ---------------------------------------------------------------------------

def test_token_missing_subscription_level_defaults_to_free():
    """Token without subscription_level defaults to FREE (null-absent rule)."""
    # This tests the null-absent rule from §3.5
    # A token parsed without a subscription_level should be treated as FREE
    token = ClaimsToken(
        subscriber_id="sub-001",
        # subscription_level not provided — should default to FREE
        feature_flags=tuple(),
        governance_scope=DEFAULT_GOVERNANCE_SCOPE,
        issuer="test-issuer",
    )
    assert token.subscription_level == SubscriptionLevel.FREE


def test_token_missing_feature_flags_defaults_to_empty():
    """Token without feature_flags defaults to empty tuple (null-absent rule)."""
    token = ClaimsToken(
        subscriber_id="sub-001",
        subscription_level=SubscriptionLevel.FREE,
        # feature_flags not provided — should default to empty tuple
        governance_scope=DEFAULT_GOVERNANCE_SCOPE,
        issuer="test-issuer",
    )
    assert token.feature_flags == tuple()
    assert not token.has_feature_flag(FeatureFlag.API_ACCESS)


# ---------------------------------------------------------------------------
# WQ-UNI-2960: tier_token_issued event must be written on pass path
# ---------------------------------------------------------------------------

def test_admission_tier_gate_emits_tier_token_issued_on_pass(
    professional_token: ClaimsToken,
    feature_registry: dict[str, FeatureRegistryEntry],
    mock_event_log,
    condition_context,
):
    """admission_tier_gate emits tier_token_issued to event_log when access is allowed."""
    event_log, events = mock_event_log

    # PROFESSIONAL token with ADVANCED_ANALYTICS flag — passes the gate
    admission_tier_gate(
        token=professional_token,
        feature_id="advanced_analytics",
        feature_registry=feature_registry,
        event_log=event_log,
        condition_context=condition_context,
        now_fn=lambda: datetime(2026, 4, 17, 12, 0, 0, tzinfo=timezone.utc),
    )

    # Verify tier_token_issued event is present in the log
    tier_token_issued_events = [
        e for e in events if e.get("event_type") == "tier_token_issued"
    ]
    assert len(tier_token_issued_events) == 1, (
        f"expected exactly one tier_token_issued event, got {len(tier_token_issued_events)}: {events}"
    )
    evt = tier_token_issued_events[0]
    assert evt["ai_system_id"] == "obexgate"
    assert evt["payload"]["subscriber_id"] == professional_token.subscriber_id
    assert evt["payload"]["subscription_level"] == professional_token.subscription_level.value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])