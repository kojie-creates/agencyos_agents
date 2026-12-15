"""
WQ-UNI-217 — Tier Enforcement via Claims Token
================================================
OBEXGATE enforces tier (subscription level, feature flags, and governance scope
limits) exclusively through the claims token. The claims token is the single,
authoritative resolver for tier entitlement.

Claims token contract per WQ-UNI-217 architect design note §3.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Typed failure constants
# ---------------------------------------------------------------------------

#: Raised when a feature access is denied because subscriber tier is insufficient.
TIER_ACCESS_VIOLATION = "TIER_ACCESS_VIOLATION"


# ---------------------------------------------------------------------------
# SubscriptionLevel enum — §3.2 of architect design
# ---------------------------------------------------------------------------

class SubscriptionLevel(str, Enum):
    """
    Subscriber tier classification.

    Ordering: FREE < STARTER < PROFESSIONAL < ENTERPRISE
    Each level is a superset of the previous level's allowed operations.
    """
    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"

    def tier_rank(self) -> int:
        """Return integer rank for tier comparison."""
        ranking = {
            SubscriptionLevel.FREE: 0,
            SubscriptionLevel.STARTER: 1,
            SubscriptionLevel.PROFESSIONAL: 2,
            SubscriptionLevel.ENTERPRISE: 3,
        }
        return ranking[self]

    def __ge__(self, other: "SubscriptionLevel") -> bool:
        return self.tier_rank() >= other.tier_rank()

    def __gt__(self, other: "SubscriptionLevel") -> bool:
        return self.tier_rank() > other.tier_rank()

    def __le__(self, other: "SubscriptionLevel") -> bool:
        return self.tier_rank() <= other.tier_rank()

    def __lt__(self, other: "SubscriptionLevel") -> bool:
        return self.tier_rank() < other.tier_rank()


# ---------------------------------------------------------------------------
# FeatureFlag enum — §3.3 of architect design
# ---------------------------------------------------------------------------

class FeatureFlag(str, Enum):
    """
    Granular feature toggles that complement subscription level.

    A feature flag may be independently enabled regardless of subscription level
    (e.g., a FREE subscriber may have feature_flag=ADVANCED_ANALYTICS enabled
    as a promotional add-on).
    """
    ADVANCED_ANALYTICS = "advanced_analytics"
    CUSTOM_BRANDING = "custom_branding"
    API_ACCESS = "api_access"
    PRIORITY_SUPPORT = "priority_support"
    UNLIMITED_PROJECTS = "unlimited_projects"
    TEAM_MANAGEMENT = "team_management"
    AUDIT_EXPORT = "audit_export"
    LGPD_TOOLKIT = "lgpd_toolkit"
    EU_AI_ACT_COMPLIANCE = "eu_ai_act_compliance"
    MULTI_TENANT_ISOLATION = "multi_tenant_isolation"


# ---------------------------------------------------------------------------
# GovernanceScope — §3.4 of architect design
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GovernanceScope:
    """
    Operational governance limits for a subscriber.

    These define the boundaries of what the subscriber's OBEXGATE deployment
    can govern — they are NOT feature flags but hard operational ceilings.
    """
    max_agents: int = 1
    max_rules: int = 10
    max_violations_per_month: int = 100
    allowed_regions: tuple[str, ...] = field(default_factory=lambda: ("US",))
    data_retention_days: int = 30
    export_formats: tuple[str, ...] = field(default_factory=lambda: ("json",))

    def is_within_limits(
        self,
        *,
        max_agents: Optional[int] = None,
        max_rules: Optional[int] = None,
        max_violations_per_month: Optional[int] = None,
        allowed_regions: Optional[tuple[str, ...]] = None,
        data_retention_days: Optional[int] = None,
        export_formats: Optional[tuple[str, ...]] = None,
    ) -> tuple[bool, str]:
        """
        Check if requested parameters are within governance scope limits.

        Returns (True, "") if within limits.
        Returns (False, limit_name) if a limit is exceeded.
        """
        if max_agents is not None and max_agents > self.max_agents:
            return False, "max_agents"
        if max_rules is not None and max_rules > self.max_rules:
            return False, "max_rules"
        if max_violations_per_month is not None and max_violations_per_month > self.max_violations_per_month:
            return False, "max_violations_per_month"
        if allowed_regions is not None:
            for region in allowed_regions:
                if region not in self.allowed_regions:
                    return False, "allowed_regions"
        if data_retention_days is not None and data_retention_days > self.data_retention_days:
            return False, "data_retention_days"
        if export_formats is not None:
            for fmt in export_formats:
                if fmt not in self.export_formats:
                    return False, "export_formats"
        return True, ""


# ---------------------------------------------------------------------------
# Default minimum governance scope — §3.5 null-absent rule
# ---------------------------------------------------------------------------

DEFAULT_GOVERNANCE_SCOPE = GovernanceScope(
    max_agents=1,
    max_rules=10,
    max_violations_per_month=100,
    allowed_regions=("US",),
    data_retention_days=30,
    export_formats=("json",),
)


# ---------------------------------------------------------------------------
# ClaimsToken — §3.1 of architect design
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ClaimsToken:
    """
    Claims token carrying tier-relevant claims per WQ-UNI-217 §3.1.

    Fields:
        subscriber_id:       immutable subscriber identifier
        subscription_level: tier/subscription level enum value
        feature_flags:      enabled feature flags (empty = none)
        governance_scope:  governance operational limits
        issued_at:          ISO8601 token issue time
        expires_at:         ISO8601 token expiration (None = no expiry)
        issuer:             issuing authority identifier
    """
    subscriber_id: str
    subscription_level: SubscriptionLevel = SubscriptionLevel.FREE
    feature_flags: tuple[FeatureFlag, ...] = field(default_factory=tuple)
    governance_scope: GovernanceScope = field(default_factory=lambda: DEFAULT_GOVERNANCE_SCOPE)
    issued_at: str = ""
    expires_at: Optional[str] = None
    issuer: str = ""

    def __post_init__(self) -> None:
        # Ensure feature_flags is always a tuple
        if not isinstance(self.feature_flags, tuple):
            object.__setattr__(self, 'feature_flags', tuple(self.feature_flags))

    def has_feature_flag(self, flag: FeatureFlag) -> bool:
        """Check if this token has the specified feature flag enabled."""
        return flag in self.feature_flags

    def is_expired(self, *, now_fn: Optional[Callable[[], datetime]] = None) -> bool:
        """Check if the token is expired. Returns False if expires_at is None (no expiry)."""
        if self.expires_at is None:
            return False
        if now_fn is None:
            now_fn = lambda: datetime.now(tz=timezone.utc)
        try:
            from datetime import datetime as dt
            exp_time = dt.fromisoformat(self.expires_at.replace("Z", "+00:00"))
            return now_fn() > exp_time
        except (ValueError, TypeError):
            # Invalid expiry format — treat as expired for safety
            return True


# ---------------------------------------------------------------------------
# TierAccessResult — §5.3 of architect design
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierAccessResult:
    """
    Result of evaluating tier access for a feature.

    Returned by evaluate_tier_access() so the caller can construct and emit
    the appropriate failure event.
    """
    allowed: bool
    failure_type: Optional[str] = None  # TIER_ACCESS_VIOLATION or None
    subscriber_id: Optional[str] = None
    feature_id: Optional[str] = None
    required_level: Optional[SubscriptionLevel] = None
    subscriber_level: Optional[SubscriptionLevel] = None
    missing_flags: tuple[FeatureFlag, ...] = field(default_factory=tuple)
    governance_violation: bool = False
    scope_limit_violated: str = ""
    temporal_context: str = ""

    def to_violation_result(self) -> "TierAccessViolationResult":
        """Convert to TierAccessViolationResult for event emission."""
        return TierAccessViolationResult(
            failure_type=TIER_ACCESS_VIOLATION,
            subscriber_id=self.subscriber_id or "",
            feature_id=self.feature_id or "",
            required_level=self.required_level or SubscriptionLevel.FREE,
            subscriber_level=self.subscriber_level or SubscriptionLevel.FREE,
            missing_flags=self.missing_flags,
            governance_violation=self.governance_violation,
            scope_limit_violated=self.scope_limit_violated,
            temporal_context=self.temporal_context,
        )


# ---------------------------------------------------------------------------
# TierAccessViolationResult — §6.3 of architect design
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TierAccessViolationResult:
    """
    Carried data for TIER_ACCESS_VIOLATION failure per WQ-UNI-217 §6.3.
    """
    failure_type: str  # "TIER_ACCESS_VIOLATION"
    subscriber_id: str
    feature_id: str
    required_level: SubscriptionLevel
    subscriber_level: SubscriptionLevel
    missing_flags: tuple[FeatureFlag, ...]
    governance_violation: bool
    scope_limit_violated: str
    temporal_context: str
    trace_id: str = ""
    turn_number: int = 0
    sequence: int = 0


# ---------------------------------------------------------------------------
# InvalidTokenError — §4.3 of architect design
# ---------------------------------------------------------------------------

class InvalidTokenError(ValueError):
    """
    Raised when token parsing or validation fails.

    Carried data:
        reason:     specific validation failure reason
        token_id:   truncated token identifier (first 16 chars, for audit)
        stage:      validation stage at which failure occurred
        detail:     additional context (empty if none)
    """

    def __init__(
        self,
        message: str,
        reason: str,
        token_id: str = "",
        stage: str = "",
        detail: str = "",
    ):
        super().__init__(message)
        self.reason = reason
        self.token_id = token_id[:16] if token_id else ""
        self.stage = stage
        self.detail = detail


# ---------------------------------------------------------------------------
# evaluate_tier_access — §5.3 of architect design
# ---------------------------------------------------------------------------

def evaluate_tier_access(
    token: ClaimsToken,
    feature_id: str,
    feature_registry: dict[str, "FeatureRegistryEntry"],
    *,
    now_fn: Optional[Callable[[], datetime]] = None,
) -> TierAccessResult:
    """
    Evaluate whether the subscriber's token grants access to a feature.

    Returns TierAccessResult(allowed=True) if access is permitted.
    Returns TierAccessResult(allowed=False, failure=TIER_ACCESS_VIOLATION, ...)
    if the feature requires a higher tier or additional flags.

    Does not raise TIER_ACCESS_VIOLATION directly — returns the result so the
    caller can construct and emit the failure event.
    """
    if now_fn is None:
        now_fn = lambda: datetime.now(tz=timezone.utc)

    temporal_context = now_fn().isoformat()

    # Check if feature exists in registry
    if feature_id not in feature_registry:
        # Unknown feature — deny by default (fail-closed)
        return TierAccessResult(
            allowed=False,
            failure_type=TIER_ACCESS_VIOLATION,
            subscriber_id=token.subscriber_id,
            feature_id=feature_id,
            required_level=SubscriptionLevel.ENTERPRISE,  # conservative default
            subscriber_level=token.subscription_level,
            missing_flags=tuple(),
            governance_violation=False,
            scope_limit_violated="",
            temporal_context=temporal_context,
        )

    entry = feature_registry[feature_id]

    # Check subscription level
    if token.subscription_level < entry.required_level:
        return TierAccessResult(
            allowed=False,
            failure_type=TIER_ACCESS_VIOLATION,
            subscriber_id=token.subscriber_id,
            feature_id=feature_id,
            required_level=entry.required_level,
            subscriber_level=token.subscription_level,
            missing_flags=tuple(),
            governance_violation=False,
            scope_limit_violated="",
            temporal_context=temporal_context,
        )

    # Check required feature flags
    missing_flags = tuple(
        flag for flag in entry.required_flags
        if not token.has_feature_flag(flag)
    )
    if missing_flags:
        return TierAccessResult(
            allowed=False,
            failure_type=TIER_ACCESS_VIOLATION,
            subscriber_id=token.subscriber_id,
            feature_id=feature_id,
            required_level=entry.required_level,
            subscriber_level=token.subscription_level,
            missing_flags=missing_flags,
            governance_violation=False,
            scope_limit_violated="",
            temporal_context=temporal_context,
        )

    # All checks passed
    return TierAccessResult(
        allowed=True,
        subscriber_id=token.subscriber_id,
        feature_id=feature_id,
        subscriber_level=token.subscription_level,
        temporal_context=temporal_context,
    )


# ---------------------------------------------------------------------------
# admission_tier_gate — §5.4 of architect design
# ---------------------------------------------------------------------------

def admission_tier_gate(
    token: ClaimsToken,
    feature_id: str,
    feature_registry: dict[str, "FeatureRegistryEntry"],
    event_log: Optional["ImmutableEventLog"] = None,
    condition_context: Optional["ConditionContext"] = None,
    *,
    now_fn: Optional[Callable[[], datetime]] = None,
    trace_id_fn: Optional[Callable[[], str]] = None,
) -> None:
    """
    Enforce tier access at the admission gate.

    Raises TIER_ACCESS_VIOLATION (a subclass of RuntimeError) if:
        - token.subscription_level < required_level for the feature
        - any required feature flag is absent from token.feature_flags

    Emits tier_access_denied to ImmutableEventLog on failure (if event_log provided).

    Parameters
    ----------
    token:
        The claims token to evaluate.
    feature_id:
        The feature being accessed.
    feature_registry:
        Dict mapping feature_id to FeatureRegistryEntry with tier requirements.
    event_log:
        Optional ImmutableEventLog for recording tier events.
    condition_context:
        Optional ConditionContext for trace_id, turn_number, sequence.
    now_fn:
        Optional time provider for testing.
    trace_id_fn:
        Optional trace_id provider for testing.
    """
    # Default time function
    if now_fn is None:
        now_fn = lambda: datetime.now(tz=timezone.utc)

    # Extract trace context from condition_context if available
    if condition_context is not None:
        trace_id = getattr(condition_context, 'trace_id', None) or f"tier-{uuid.uuid4().hex[:8]}"
        turn_number = getattr(condition_context, 'turn_number', None) or 0
        sequence = getattr(condition_context, 'sequence', None) or 0
        region = getattr(condition_context, 'region', None) or ""
        jurisdiction = getattr(condition_context, 'jurisdiction', None) or ""
    else:
        trace_id = trace_id_fn() if trace_id_fn else f"tier-{uuid.uuid4().hex[:8]}"
        turn_number = 0
        sequence = 0
        region = ""
        jurisdiction = ""

    # Evaluate tier access
    result = evaluate_tier_access(
        token=token,
        feature_id=feature_id,
        feature_registry=feature_registry,
        now_fn=now_fn,
    )

    if result.allowed:
        # Emit tier_token_issued event on success path
        if event_log is not None and region and jurisdiction:
            _emit_tier_token_issued(
                event_log=event_log,
                token=token,
                trace_id=trace_id,
                turn_number=turn_number,
                sequence=sequence,
                region=region,
                jurisdiction=jurisdiction,
                now_fn=now_fn,
            )
        return

    # Access denied — determine the specific violation type
    if result.missing_flags:
        violation_type = "tier_feature_flag_missing"
    elif result.governance_violation:
        violation_type = "tier_governance_scope_exceeded"
    else:
        violation_type = "tier_access_denied"

    # Raise TIER_ACCESS_VIOLATION
    violation_result = result.to_violation_result()
    violation_result_with_trace = TierAccessViolationResult(
        failure_type=violation_result.failure_type,
        subscriber_id=violation_result.subscriber_id,
        feature_id=violation_result.feature_id,
        required_level=violation_result.required_level,
        subscriber_level=violation_result.subscriber_level,
        missing_flags=violation_result.missing_flags,
        governance_violation=violation_result.governance_violation,
        scope_limit_violated=violation_result.scope_limit_violated,
        temporal_context=violation_result.temporal_context,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
    )

    # Emit the appropriate violation event
    if event_log is not None and region and jurisdiction:
        _emit_tier_violation_event(
            event_log=event_log,
            violation_type=violation_type,
            result=violation_result_with_trace,
            region=region,
            jurisdiction=jurisdiction,
        )

    # Raise the typed failure
    raise TierAccessViolationError(
        f"TIER_ACCESS_VIOLATION: subscriber={token.subscriber_id} "
        f"feature={feature_id} required_level={result.required_level} "
        f"subscriber_level={result.subscriber_level}",
        subscriber_id=token.subscriber_id,
        feature_id=feature_id,
        required_level=result.required_level,
        subscriber_level=result.subscriber_level,
        missing_flags=result.missing_flags,
        governance_violation=result.governance_violation,
        scope_limit_violated=result.scope_limit_violated,
        temporal_context=result.temporal_context,
        trace_id=trace_id,
        turn_number=turn_number,
        sequence=sequence,
    )


# ---------------------------------------------------------------------------
# TierAccessViolationError — raised exception
# ---------------------------------------------------------------------------

class TierAccessViolationError(RuntimeError):
    """
    Raised when a subscriber's token does not satisfy a feature's tier requirement.

    Carried data per WQ-UNI-217 §6.3.
    """

    def __init__(
        self,
        message: str,
        subscriber_id: str,
        feature_id: str,
        required_level: SubscriptionLevel,
        subscriber_level: SubscriptionLevel,
        missing_flags: tuple[FeatureFlag, ...],
        governance_violation: bool,
        scope_limit_violated: str,
        temporal_context: str,
        trace_id: str = "",
        turn_number: int = 0,
        sequence: int = 0,
    ):
        super().__init__(message)
        self.subscriber_id = subscriber_id
        self.feature_id = feature_id
        self.required_level = required_level
        self.subscriber_level = subscriber_level
        self.missing_flags = missing_flags
        self.governance_violation = governance_violation
        self.scope_limit_violated = scope_limit_violated
        self.temporal_context = temporal_context
        self.trace_id = trace_id
        self.turn_number = turn_number
        self.sequence = sequence


# ---------------------------------------------------------------------------
# Internal event emission helpers
# ---------------------------------------------------------------------------

def _emit_tier_token_issued(
    event_log: "ImmutableEventLog",
    token: ClaimsToken,
    trace_id: str,
    turn_number: int,
    sequence: int,
    region: str,
    jurisdiction: str,
    now_fn: Callable[[], datetime],
) -> None:
    """Emit tier_token_issued event to ImmutableEventLog."""
    try:
        event_log.append_event(
            trace_id=trace_id,
            turn_number=turn_number,
            sequence=sequence,
            event_type="tier_token_issued",
            region=region,
            jurisdiction=jurisdiction,
            ai_system_id="obexgate",
            payload={
                "event_type": "tier_token_issued",
                "subscriber_id": token.subscriber_id,
                "subscription_level": token.subscription_level.value,
                "feature_flags": [f.value for f in token.feature_flags],
                "governance_scope": {
                    "max_agents": token.governance_scope.max_agents,
                    "max_rules": token.governance_scope.max_rules,
                    "max_violations_per_month": token.governance_scope.max_violations_per_month,
                    "allowed_regions": list(token.governance_scope.allowed_regions),
                    "data_retention_days": token.governance_scope.data_retention_days,
                    "export_formats": list(token.governance_scope.export_formats),
                },
                "issuer": token.issuer,
                "token_expires_at": token.expires_at,
                "temporal_context": now_fn().isoformat(),
            },
        )
    except Exception:
        # Non-blocking — event emission failure must not break tier enforcement
        logger.warning(
            "tier_token_issued event emission failed; event dropped silently",
            exc_info=True,
        )


def _emit_tier_violation_event(
    event_log: "ImmutableEventLog",
    violation_type: str,
    result: TierAccessViolationResult,
    region: str,
    jurisdiction: str,
) -> None:
    """Emit the appropriate tier violation event to ImmutableEventLog."""
    try:
        if violation_type == "tier_feature_flag_missing":
            payload = {
                "event_type": "tier_feature_flag_missing",
                "subscriber_id": result.subscriber_id,
                "feature_id": result.feature_id,
                "required_flags": [f.value for f in result.missing_flags],
                "subscriber_level": result.subscriber_level.value,
                "temporal_context": result.temporal_context,
                "trace_id": result.trace_id,
                "turn_number": result.turn_number,
                "sequence": result.sequence,
            }
        elif violation_type == "tier_governance_scope_exceeded":
            payload = {
                "event_type": "tier_governance_scope_exceeded",
                "subscriber_id": result.subscriber_id,
                "scope_limit": result.scope_limit_violated,
                "current_value": 0,  # Would be set by caller with actual value
                "allowed_value": 0,
                "subscription_level": result.subscriber_level.value,
                "temporal_context": result.temporal_context,
                "trace_id": result.trace_id,
                "turn_number": result.turn_number,
                "sequence": result.sequence,
            }
        else:
            payload = {
                "event_type": "tier_access_denied",
                "subscriber_id": result.subscriber_id,
                "feature_id": result.feature_id,
                "required_level": result.required_level.value,
                "subscriber_level": result.subscriber_level.value,
                "missing_flags": [f.value for f in result.missing_flags],
                "governance_violation": result.governance_violation,
                "scope_limit_violated": result.scope_limit_violated,
                "temporal_context": result.temporal_context,
                "trace_id": result.trace_id,
                "turn_number": result.turn_number,
                "sequence": result.sequence,
            }

        event_log.append_event(
            trace_id=result.trace_id,
            turn_number=result.turn_number,
            sequence=result.sequence,
            event_type=violation_type,
            region=region,
            jurisdiction=jurisdiction,
            payload=payload,
            ai_system_id="obexgate",
        )
    except Exception:
        # Non-blocking — event emission failure must not break tier enforcement
        pass


# ---------------------------------------------------------------------------
# ConditionContext forward declaration (used in admission_tier_gate)
# ---------------------------------------------------------------------------

ConditionContext: "Optional[type]" = None
ImmutableEventLog: "Optional[type]" = None
FeatureRegistryEntry: "Optional[type]" = None


def _lazy_imports() -> None:
    """Lazily import to avoid circular imports."""
    global ConditionContext, ImmutableEventLog, FeatureRegistryEntry
    if ConditionContext is None:
        try:
            from ..state.immutable_event_log import ImmutableEventLog
            from ..compliance.invariant.condition_evaluator import ConditionContext
            from .feature_registry import FeatureRegistryEntry
        except ImportError:
            pass