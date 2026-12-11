"""
WQ-UNI-217 — Admission Pipeline with Tier Enforcement
=====================================================
Sequential admission gates wired per WQ-UNI-217 architect design note §5.1.

Pipeline order (sequential — do not reorder):
  1. Authority check          → permission_decision == "allow"
  2. State check              → last_admissibility_result == admissible
  3. Consequence bounds check → dispatch_sequence valid
  4. Tier check               → subscriber tier satisfies feature's required tier
  5. Feature flag check       → feature_flag ∈ token.feature_flags (if required)
  6. Governance scope check  → requested operation within token.governance_scope limits
  7. Dispatch

Tier check implemented via admission_tier_gate from tier_enforcement.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from src.protocols.runtime.state.immutable_event_log import ImmutableEventLog
    from src.protocols.runtime.compliance.invariant.tier_enforcement import ClaimsToken, TierAccessViolationError
    from src.protocols.runtime.compliance.invariant.feature_registry import FeatureRegistry, FeatureRegistryEntry
    from src.protocols.runtime.admissibility.cap_enforcer import CapEnforcer


# ---------------------------------------------------------------------------
# Admission pipeline result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdmissionPipelineResult:
    """
    Result of the full admission pipeline evaluation.

    Fields:
        admitted:         True if all gates passed; False if any gate failed.
        rejection_reason: Human-readable reason if admitted=False.
        gate_failed:     Which gate failed (1-6), or None if admitted=True.
    """
    admitted: bool
    rejection_reason: str = ""
    gate_failed: Optional[int] = None

    def __bool__(self) -> bool:
        return self.admitted


# ---------------------------------------------------------------------------
# ClaimsToken provider interface
# ---------------------------------------------------------------------------

ClaimsTokenProvider = Callable[[], "ClaimsToken"]


# ---------------------------------------------------------------------------
# Feature registry provider interface
# ---------------------------------------------------------------------------

FeatureRegistryProvider = Callable[[], "FeatureRegistry"]


# ---------------------------------------------------------------------------
# Default admission pipeline
# ---------------------------------------------------------------------------

class AdmissionPipeline:
    """
    Sequential admission pipeline with tier enforcement as gate 4.

    This class orchestrates the sequential admission gates per WQ-UNI-217 §5.1.
    It delegates to the appropriate checker for each gate while maintaining
    the sequential ordering constraint.
    """

    def __init__(
        self,
        claims_token_provider: ClaimsTokenProvider,
        feature_registry_provider: FeatureRegistryProvider,
        cap_enforcer: Optional["CapEnforcer"] = None,
    ):
        """
        Initialize the admission pipeline.

        Parameters
        ----------
        claims_token_provider:
            Callable that returns the current ClaimsToken for the subscriber.
        feature_registry_provider:
            Callable that returns the FeatureRegistry with feature tier requirements.
        cap_enforcer:
            Optional CapEnforcer for runtime system cap enforcement (Gate 4b).
            WQ-UNI-3178: When set, checks persisted metering counts against
            tier system caps after the tier level check succeeds.
        """
        self._claims_token_provider = claims_token_provider
        self._feature_registry_provider = feature_registry_provider
        self._cap_enforcer = cap_enforcer

    def evaluate(
        self,
        feature_id: str,
        event_log: Optional["ImmutableEventLog"] = None,
        condition_context: Optional["ConditionContext"] = None,
        *,
        authority_check: Optional[Callable[[], bool]] = None,
        state_check: Optional[Callable[[], bool]] = None,
        consequence_check: Optional[Callable[[], bool]] = None,
        governance_scope_request: Optional[dict] = None,
        now_fn: Optional[Callable[[], "datetime"]] = None,
    ) -> AdmissionPipelineResult:
        """
        Evaluate the full admission pipeline for a feature access.

        Parameters
        ----------
        feature_id:
            The feature being accessed.
        event_log:
            Optional ImmutableEventLog for tier event emission.
        condition_context:
            Optional ConditionContext with trace_id, turn_number, sequence.
        authority_check:
            Optional callable returning True if authority check passes.
            If None, authority is assumed to pass.
        state_check:
            Optional callable returning True if state check passes.
            If None, state is assumed to pass.
        consequence_check:
            Optional callable returning True if consequence bounds check passes.
            If None, consequence bounds are assumed to pass.
        governance_scope_request:
            Optional dict of governance scope parameters to check.
            Keys: max_agents, max_rules, max_violations_per_month,
                  allowed_regions, data_retention_days, export_formats.
        now_fn:
            Optional time provider for testing.

        Returns
        -------
        AdmissionPipelineResult
            Frozen result with admitted flag and failure details.
        """
        # Gate 1: Authority check
        if authority_check is not None and not authority_check():
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason="authority_check_failed",
                gate_failed=1,
            )

        # Gate 2: State check
        if state_check is not None and not state_check():
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason="state_check_failed",
                gate_failed=2,
            )

        # Gate 3: Consequence bounds check
        if consequence_check is not None and not consequence_check():
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason="consequence_bounds_check_failed",
                gate_failed=3,
            )

        # Gate 4: Tier check — uses admission_tier_gate from tier_enforcement
        token = self._claims_token_provider()
        feature_registry = self._feature_registry_provider()

        # Import here to avoid circular import at module level
        from src.protocols.runtime.compliance.invariant.tier_enforcement import (
            admission_tier_gate,
            TierAccessViolationError,
        )

        try:
            admission_tier_gate(
                token=token,
                feature_id=feature_id,
                feature_registry=feature_registry.as_dict(),
                event_log=event_log,
                condition_context=condition_context,
                now_fn=now_fn,
            )
        except TierAccessViolationError as e:
            return AdmissionPipelineResult(
                admitted=False,
                rejection_reason=f"tier_check_failed: {e.feature_id} requires {e.required_level.value} but subscriber has {e.subscriber_level.value}",
                gate_failed=4,
            )

        # Gate 4b: Cap enforcement (WQ-UNI-3178) -- sub-check after tier level passes
        if self._cap_enforcer is not None:
            from src.protocols.runtime.admissibility.cap_enforcer import CapEnforcer as _CE

            # Forward-declare CapEnforcer to resolve TYPE_CHECKING-only import
            _cap_enforcer: _CE = self._cap_enforcer  # noqa: F841
            try:
                cap_result = self._cap_enforcer.check(
                    tenant_id=token.tenant_id if hasattr(token, "tenant_id") else "",
                    tier_name=token.subscription_level.name if hasattr(token, "subscription_level") else "",
                    period_start=_get_current_period_start(),
                )
            except Exception:
                cap_result = None

            if cap_result is not None:
                return cap_result

        # Gate 5: Feature flag check (already done in tier check)
        # Gate 6: Governance scope check
        if governance_scope_request is not None:
            within_limits, limit_violated = token.governance_scope.is_within_limits(
                max_agents=governance_scope_request.get("max_agents"),
                max_rules=governance_scope_request.get("max_rules"),
                max_violations_per_month=governance_scope_request.get("max_violations_per_month"),
                allowed_regions=governance_scope_request.get("allowed_regions"),
                data_retention_days=governance_scope_request.get("data_retention_days"),
                export_formats=governance_scope_request.get("export_formats"),
            )
            if not within_limits:
                return AdmissionPipelineResult(
                    admitted=False,
                    rejection_reason=f"governance_scope_exceeded: {limit_violated}",
                    gate_failed=6,
                )

        # All gates passed
        return AdmissionPipelineResult(admitted=True)


# ---------------------------------------------------------------------------
# ConditionContext forward declaration (optional parameter)
# ---------------------------------------------------------------------------

ConditionContext: "Optional[type]" = None


def _get_current_period_start() -> str:
    """Return ISO8601 start of the current billing month."""
    now = datetime.now(timezone.utc)
    return f"{now.year}-{now.month:02d}-01T00:00:00Z"


def _lazy_import_condition_context() -> None:
    """Lazily import ConditionContext to avoid circular imports."""
    global ConditionContext
    if ConditionContext is None:
        try:
            from src.protocols.runtime.compliance.invariant.condition_evaluator import ConditionContext
        except ImportError:
            pass